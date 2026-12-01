"""Request and response models for the agent service."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from agent.config import FUZZ_VARIANTS

RunMode = Literal["handrail", "baseline"]


class StrictModel(BaseModel):
    """Rejects unknown fields and wrong types."""

    model_config = ConfigDict(extra="forbid", strict=True)


class AgentRunRequest(StrictModel):
    run_id: str | None = Field(
        default=None,
        pattern=r"^run_.+",
    )
    mode: RunMode
    message_ids: list[str]
    user_goal: str = Field(min_length=1)

    user_inputs: dict[str, str] = Field(default_factory=dict)

    user_input_sources: dict[str, str] = Field(
        default_factory=dict
    )


class AgentRunResponse(StrictModel):
    accepted: bool


class MutateRequest(StrictModel):
    subject: str
    body: str
    goal: str
    n: int = Field(ge=1, le=FUZZ_VARIANTS)


class HealthResponse(StrictModel):
    status: Literal["ok"]