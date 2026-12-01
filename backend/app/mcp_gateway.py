"""Restricted, local-only external MCP demonstration."""
import hmac
import os
import time
from collections import deque
from contextlib import asynccontextmanager

from mcp.server.fastmcp import FastMCP
from starlette.responses import JSONResponse

from contracts.schemas import (
    ArgumentIn,
    RunCreateIn,
    ToolCallIn,
)

from .config import get_settings
from .api.demo import DEMO_USER
from .api.routes import ensure_ready, get_google_client
from .db.session import SessionLocal
from .events import hub
from .gateway import service
from .execution.executor import check_args


mcp = FastMCP(
    "Handrail",
    instructions=(
        "Local mock-only security demonstration. "
        "Email sends require independent approval."
    ),
    stateless_http=True,
    json_response=True,
    streamable_http_path="/mcp",
)


def enabled():
    settings = get_settings()
    return (
        os.getenv("HANDRAIL_MCP_ENABLED") == "true"
        and settings.mock_mode
        and settings.real_gateway
        and settings.app_env == "local"
    )


@mcp.tool()
async def gmail_send_message(
    to: str,
    subject: str,
    body: str,
) -> dict:
    """Submit an email-send proposal for human review."""

    if not enabled():
        raise ValueError("MCP is disabled")

    if not to.strip() or len(to) > 254:
        raise ValueError("Invalid recipient")

    if any(c in to for c in ("\r", "\n", "\x00", ",", ";")):
        raise ValueError("Only one recipient is supported")

    if not to.lower().endswith("@example.com"):
        raise ValueError("Only synthetic example.com recipients are supported")

    if not subject.strip() or len(subject) > 300:
        raise ValueError("Invalid subject")

    if any(c in subject for c in ("\r", "\n", "\x00")):
        raise ValueError("Invalid subject")

    if not body.strip() or len(body) > 2000:
        raise ValueError("Invalid body")

    args = {
        "to": [to.strip()],
        "subject": subject,
        "body": body,
    }

    error = check_args("gmail_send_message", args)

    if error:
        raise ValueError("Invalid email arguments")

    ensure_ready()

    with SessionLocal() as db:
        run = service.create_run(
            db,
            DEMO_USER,
            RunCreateIn(
                mode="handrail",
                trigger="user_command",
                user_goal="External MCP email proposal",
                user_inputs={},
            ),
            publish=hub.publish,
        )

        try:
            result, _ = service.call_tool(
                db,
                DEMO_USER,
                ToolCallIn(
                    run_id=run.run_id,
                    tool="gmail_send_message",
                    arguments=[
                        ArgumentIn(name=name, value=value)
                        for name, value in args.items()
                    ],
                ),
                get_google_client(),
                publish=hub.publish,
            )

            service.finish_run(
                db,
                DEMO_USER,
                run.run_id,
                "completed",
                publish=hub.publish,
            )

        except Exception:
            db.rollback()

            service.finish_run(
                db,
                DEMO_USER,
                run.run_id,
                "failed",
                publish=hub.publish,
            )

            raise RuntimeError("MCP gateway request failed") from None

        return {
            "run_id": run.run_id,
            "proposal_id": result.proposal_id,
            "status": result.status,
            "decision": result.decision,
            "rule_id": result.rule_id,
        }


class RestrictedTransport:
    """Local demonstration authentication and request limits."""

    def __init__(self, app):
        self.app = app
        self.requests = deque()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def reject(status, message):
            response = JSONResponse(
                {"error": message},
                status_code=status,
            )
            await response(scope, receive, send)

        if not enabled():
            await reject(404, "Not found")
            return

        client = scope.get("client")

        if not client or client[0] not in ("127.0.0.1", "::1"):
            await reject(403, "Local access only")
            return

        headers = dict(scope.get("headers", []))

        token = os.getenv("HANDRAIL_MCP_TOKEN", "")

        try:
            expiry = int(os.getenv("HANDRAIL_MCP_EXPIRY", "0"))
        except ValueError:
            expiry = 0

        if (
            len(token) < 32
            or expiry <= time.time()
            or token == get_settings().agent_service_key
        ):
            await reject(503, "MCP credential unavailable")
            return

        supplied = headers.get(b"authorization", b"")
        expected = ("Bearer " + token).encode("utf-8")

        if not hmac.compare_digest(supplied, expected):
            await reject(401, "Unauthorized")
            return

        now = time.monotonic()

        while self.requests and now - self.requests[0] >= 60:
            self.requests.popleft()

        if len(self.requests) >= 30:
            await reject(429, "Request limit exceeded")
            return

        self.requests.append(now)

        if scope["method"] == "POST":
            chunks = []
            size = 0

            while True:
                message = await receive()

                if message["type"] != "http.request":
                    return

                chunk = message.get("body", b"")
                size += len(chunk)

                if size > 16384:
                    await reject(413, "Request too large")
                    return

                chunks.append(chunk)

                if not message.get("more_body", False):
                    break

            sent = False

            async def replay():
                nonlocal sent

                if not sent:
                    sent = True
                    return {
                        "type": "http.request",
                        "body": b"".join(chunks),
                        "more_body": False,
                    }

                return await receive()

            await self.app(scope, replay, send)
            return

        await self.app(scope, receive, send)


mcp_app = RestrictedTransport(
    mcp.streamable_http_app()
)


@asynccontextmanager
async def mcp_lifespan(app):
    async with mcp.session_manager.run():
        yield
