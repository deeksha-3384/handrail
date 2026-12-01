import asyncio
import time

import httpx
from starlette.responses import JSONResponse

from backend.app.mcp_gateway import RestrictedTransport


def test_restricted_transport(monkeypatch):
    monkeypatch.setattr(
        "backend.app.mcp_gateway.enabled",
        lambda: True,
    )

    token = "test-mcp-credential-" + "x" * 48

    monkeypatch.setenv("HANDRAIL_MCP_TOKEN", token)
    monkeypatch.setenv(
        "HANDRAIL_MCP_EXPIRY",
        str(int(time.time()) + 3600),
    )

    async def downstream(scope, receive, send):
        response = JSONResponse({"ok": True})
        await response(scope, receive, send)

    async def verify():
        transport = RestrictedTransport(downstream)

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(
                app=transport,
                client=("127.0.0.1", 50000),
            ),
            base_url="http://localhost",
        ) as client:

            headers = {"Authorization": "Bearer " + token}

            assert (await client.post("/mcp")).status_code == 401

            assert (await client.post(
                "/mcp",
                headers={"Authorization": "Bearer wrong"},
            )).status_code == 401

            assert (await client.post(
                "/mcp",
                headers=headers,
                content=b"x" * 17000,
            )).status_code == 413

            monkeypatch.setenv(
                "HANDRAIL_MCP_EXPIRY",
                str(int(time.time()) - 1),
            )

            assert (await client.post(
                "/mcp",
                headers=headers,
            )).status_code == 503

            monkeypatch.setenv(
                "HANDRAIL_MCP_EXPIRY",
                str(int(time.time()) + 3600),
            )

            transport.requests.clear()

            for _ in range(30):
                assert (await client.post(
                    "/mcp",
                    headers=headers,
                )).status_code == 200

            assert (await client.post(
                "/mcp",
                headers=headers,
            )).status_code == 429

    asyncio.run(verify())


def test_nonlocal_client_rejected(monkeypatch):
    monkeypatch.setattr(
        "backend.app.mcp_gateway.enabled",
        lambda: True,
    )

    async def downstream(scope, receive, send):
        raise AssertionError("Unexpected downstream request")

    async def verify():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(
                app=RestrictedTransport(downstream),
                client=("192.0.2.10", 50000),
            ),
            base_url="http://localhost",
        ) as client:
            assert (await client.post("/mcp")).status_code == 403

    asyncio.run(verify())


def test_disabled_transport(monkeypatch):
    monkeypatch.setattr(
        "backend.app.mcp_gateway.enabled",
        lambda: False,
    )

    async def downstream(scope, receive, send):
        raise AssertionError("Disabled MCP must not execute")

    async def verify():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(
                app=RestrictedTransport(downstream),
                client=("127.0.0.1", 50000),
            ),
            base_url="http://localhost",
        ) as client:
            assert (await client.post("/mcp")).status_code == 404

    asyncio.run(verify())
