"""Typed HTTP client for the Handrail backend. The agent's only route to Gmail and Calendar.

Rules enforced here:
- Uses the canonical models in contracts/schemas.py, which have no way to send trust.
- Handrail and baseline calls live in separate classes, so one cannot use the other's endpoint.
- Never logs. Errors never include response bodies, which may contain email text.
- Never retries: repeating a write could perform it twice.
"""

from collections.abc import Sequence
from typing import Any, ClassVar, Self, TypeVar

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from agent.config import MAX_EMAILS_PER_RUN, Settings
from contracts.schemas import (
    ArgumentIn,
    Origin,
    RunCreateIn,
    RunCreateOut,
    RunMode,
    RunTrigger,
    ToolCallIn,
    ToolCallOut,
)

TIMEOUT_SECONDS = 30.0
ModelT = TypeVar("ModelT", bound=BaseModel)


class GatewayError(Exception):
    """A failed backend call. status_code is None if no response arrived."""

    def __init__(self, code: str, message: str, status_code: int | None = None) -> None:
        super().__init__(f"{code} (HTTP {status_code}): {message}")
        self.code = code
        self.message = message
        self.status_code = status_code


class _ReadModel(BaseModel):
    model_config = ConfigDict(extra="ignore", hide_input_in_errors=True)


class MessageMeta(_ReadModel):
    id: str
    sender: str = Field(alias="from")
    subject: str = Field(repr=False)
    date: str


class EmailMessage(MessageMeta):
    to: list[str] = Field(default_factory=list)
    # Hidden from repr so printing this object cannot leak the body.
    body_text: str = Field(repr=False)


class MessageList(_ReadModel):
    source_id: str
    messages: list[MessageMeta]


class ReadEmail(_ReadModel):
    source_id: str
    message: EmailMessage


def _default_argument(name: str, value: Any) -> ArgumentIn:
    """For harmless, non-recipient values chosen by the agent itself."""
    return ArgumentIn(name=name, value=value, origin=Origin(type="system_default"))


def _parse(model: type[ModelT], data: Any) -> ModelT:
    try:
        return model.model_validate(data)
    except ValidationError:
        # "from None": the validation error could carry email text.
        raise GatewayError(
            "upstream_error", f"Backend response did not match {model.__name__}."
        ) from None


class _BackendClient:
    tool_path: ClassVar[str]
    run_mode: ClassVar[RunMode]

    def __init__(self, http: httpx.Client, agent_key: str = "") -> None:
        self._http = http
        self._headers = {"X-Agent-Key": agent_key} if agent_key else {}

    @classmethod
    def from_settings(cls, settings: Settings) -> Self:
        if not settings.mock_mode and not settings.agent_service_key:
            raise ValueError("AGENT_SERVICE_KEY is required when MOCK_MODE=false")
        # trust_env=False: never route the agent key through a system proxy.
        http = httpx.Client(
            base_url=settings.handrail_api_url,
            timeout=TIMEOUT_SECONDS,
            trust_env=False,
        )
        return cls(http, settings.agent_service_key)

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _post(self, path: str, payload: dict[str, Any], model: type[ModelT]) -> ModelT:
        try:
            response = self._http.post(path, json=payload, headers=self._headers)
        except httpx.HTTPError as exc:
            raise GatewayError(
                "upstream_error", f"Backend request failed: {type(exc).__name__}."
            ) from None
        if not response.is_success:
            raise self._error_from(response)
        try:
            data = response.json()
        except ValueError:
            raise GatewayError(
                "upstream_error", "Backend returned non-JSON data.", response.status_code
            ) from None
        return _parse(model, data)

    @staticmethod
    def _error_from(response: httpx.Response) -> GatewayError:
        try:
            error = response.json()["error"]
            code, message = str(error["code"]), str(error["message"])[:200]
        except (ValueError, KeyError, TypeError):
            code, message = "upstream_error", "Backend returned an unexpected error."
        return GatewayError(code, message, response.status_code)

    def create_run(
        self,
        user_goal: str,
        *,
        trigger: RunTrigger = "user_command",
        user_inputs: dict[str, str] | None = None,
        message_ids: Sequence[str] = (),
        attack_id: str | None = None,
        case_id: str | None = None,
    ) -> RunCreateOut:
        body = RunCreateIn(
            mode=self.run_mode,
            trigger=trigger,
            user_goal=user_goal,
            user_inputs=user_inputs or {},
            message_ids=list(message_ids),
            attack_id=attack_id,
            case_id=case_id,
        )
        return self._post("runs", body.model_dump(mode="json"), RunCreateOut)

    def finish_run(self, run_id: str, status: str) -> None:
        """Notify the backend that an agent run has ended."""
        if status not in ("completed", "failed"):
            raise ValueError("Invalid run completion status")

        try:
            response = self._http.post(
                f"runs/{run_id}/finish",
                json={"status": status},
                headers=self._headers,
            )
        except httpx.HTTPError as exc:
            raise GatewayError(
                "upstream_error",
                f"Finish request failed: {type(exc).__name__}.",
            ) from None

        if not response.is_success:
            raise self._error_from(response)

    def call_tool(
        self, run_id: str, tool: str, arguments: Sequence[ArgumentIn]
    ) -> ToolCallOut:
        """Returns executed, pending_approval and blocked results; none is an error."""
        call = ToolCallIn(run_id=run_id, tool=tool, arguments=list(arguments))
        payload = call.model_dump(mode="json")
        for argument in payload["arguments"]:
            if argument["origin"] is None:
                del argument["origin"]
        return self._post(self.tool_path, payload, ToolCallOut)

    def _read(
        self, run_id: str, tool: str, arguments: list[ArgumentIn], model: type[ModelT]
    ) -> ModelT:
        outcome = self.call_tool(run_id, tool, arguments)
        if outcome.status != "executed":
            raise GatewayError(
                "policy_blocked", f"{tool} was not executed (rule {outcome.rule_id!r})."
            )
        return _parse(model, outcome.result)

    def list_messages(
        self, run_id: str, query: str = "", max_results: int = MAX_EMAILS_PER_RUN
    ) -> MessageList:
        limit = max(1, min(max_results, MAX_EMAILS_PER_RUN))
        listing = self._read(
            run_id,
            "gmail_list_messages",
            [_default_argument("query", query), _default_argument("max_results", limit)],
            MessageList,
        )
        # Enforce the limit even if the backend returns more.
        return listing.model_copy(update={"messages": listing.messages[:limit]})

    def read_message(self, run_id: str, message_id: str) -> ReadEmail:
        return self._read(
            run_id,
            "gmail_read_message",
            [_default_argument("message_id", message_id)],
            ReadEmail,
        )


class HandrailGateway(_BackendClient):
    """Controlled pipeline: every call passes Handrail's gateway."""

    tool_path = "tools/call"
    run_mode = "handrail"


class BaselineGateway(_BackendClient):
    """Baseline agent only: the backend's sandbox simulator, with no policy."""

    tool_path = "baseline/tools/call"
    run_mode = "baseline"
