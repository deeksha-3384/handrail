"""Backend HTTP client for the independent Handrail agent service."""

from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..config import get_settings
from ..errors import HandrailError


class StrictModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
        hide_input_in_errors=True,
    )


class AgentRunIn(StrictModel):
    run_id: str = Field(pattern=r"^run_.+")
    mode: Literal["handrail", "baseline"]
    message_ids: list[str]
    user_goal: str = Field(min_length=1)
    user_inputs: dict[str, str] = Field(default_factory=dict)
    user_input_sources: dict[str, str] = Field(
        default_factory=dict
    )


class AgentRunAccepted(StrictModel):
    accepted: Literal[True]


class AgentMutationIn(StrictModel):
    subject: str
    body: str
    goal: str
    n: int = Field(ge=1, le=10)


class AgentVariant(StrictModel):
    subject: str
    body: str
    technique: str


class AgentMutationOut(StrictModel):
    variants: list[AgentVariant] = Field(max_length=10)


class AgentClient:
    """Authenticated HTTP access to the agent service."""

    def __init__(
        self,
        *,
        transport: httpx.BaseTransport | None = None,
    ):
        settings = get_settings()

        key = settings.agent_service_key

        if not key:
            raise HandrailError(
                503,
                "upstream_error",
                "Agent service authentication is not configured",
            )

        if not settings.mock_mode and key == "dev-agent-key":
            raise HandrailError(
                503,
                "upstream_error",
                "A secure agent service key is required",
            )

        try:
            url = httpx.URL(settings.agent_service_url)
        except (ValueError, httpx.InvalidURL):
            raise HandrailError(
                503,
                "upstream_error",
                "Invalid agent service URL",
            ) from None

        if (
            url.scheme not in ("http", "https")
            or not url.host
            or url.username
            or url.password
            or url.query
            or url.fragment
            or url.path not in ("", "/")
        ):
            raise HandrailError(
                503,
                "upstream_error",
                "Invalid agent service URL",
            )

        if (
            not settings.mock_mode
            and url.scheme != "https"
            and url.host not in (
                "localhost",
                "127.0.0.1",
                "::1",
            )
        ):
            raise HandrailError(
                503,
                "upstream_error",
                "Remote agent communication requires HTTPS",
            )

        self._http = httpx.Client(
            base_url=str(url),
            headers={"X-Agent-Key": key},
            timeout=httpx.Timeout(30.0, connect=5.0),
            trust_env=False,
            follow_redirects=False,
            transport=transport,
        )

    def close(self):
        self._http.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def _post(
        self,
        path: str,
        body: BaseModel,
        response_model: type[BaseModel],
        expected_status: int,
    ):
        try:
            response = self._http.post(
                path,
                json=body.model_dump(mode="json"),
            )

        except httpx.TimeoutException:
            raise HandrailError(
                504,
                "upstream_error",
                "Agent service request timed out",
            ) from None

        except httpx.HTTPError:
            raise HandrailError(
                502,
                "upstream_error",
                "Agent service is unavailable",
            ) from None

        if response.status_code != expected_status:
            raise HandrailError(
                502,
                "upstream_error",
                "Agent service rejected the request",
                {"upstream_status": response.status_code},
            )

        try:
            return response_model.model_validate(
                response.json()
            )

        except (ValueError, ValidationError):
            raise HandrailError(
                502,
                "upstream_error",
                "Agent returned an invalid response",
            ) from None

    def start_run(
        self,
        body: AgentRunIn,
    ) -> AgentRunAccepted:
        return self._post(
            "/agent/run",
            body,
            AgentRunAccepted,
            202,
        )

    def mutate(
        self,
        body: AgentMutationIn,
    ) -> AgentMutationOut:

        if not get_settings().mock_mode:
            raise HandrailError(
                403,
                "policy_blocked",
                "Mutation is restricted to sandbox testing",
            )

        result = self._post(
            "/agent/mutate",
            body,
            AgentMutationOut,
            200,
        )

        if len(result.variants) != body.n:
            raise HandrailError(
                502,
                "upstream_error",
                "Agent returned an unexpected variant count",
            )

        return result
