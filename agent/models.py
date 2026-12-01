"""Agent data objects (team contract Section 8.2)."""

from pydantic import BaseModel, ConfigDict, Field

from contracts.schemas import ObligationKind


class Obligation(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    id: str
    kind: ObligationKind
    # Email text: hidden from repr so printing an object cannot leak it.
    title: str = Field(repr=False)
    date: str | None
    amount: str | None = Field(repr=False)
    sender: str
    # Offsets into the body_text returned by gmail_read_message.
    spans: dict[str, tuple[int, int]]
    confidence: float = Field(ge=0.0, le=1.0)
