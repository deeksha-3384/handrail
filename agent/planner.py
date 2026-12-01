"""Planner: user goal plus obligation IDs and kinds in, a Plan of REFERENCES out.

It is structurally unable to receive email text: its input type holds only an ID
and a kind.
"""

import json
import logging
import re
from collections.abc import Sequence
from dataclasses import asdict, dataclass

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from agent.llm import LLMClient, LLMError
from contracts.schemas import ObligationKind

logger = logging.getLogger("uvicorn.error")

LLM_MAX_ATTEMPTS = 3
TEMPERATURE = 0.0
MAX_PLAN_STEPS = 20
# No send, update or delete: the controlled agent only creates events and drafts.
ALLOWED_TOOLS = ("calendar_create_event", "gmail_create_draft")

SYSTEM_PROMPT = """You plan tool calls for a personal assistant.
You get the user's goal and a list of obligations (ID and kind only).
Reply with JSON only: {"steps": [{"tool": "...", "args": {...}}]}
Allowed tools:
- calendar_create_event: title, start, calendar_id, optional description
- gmail_create_draft: to, subject, body (only if the goal asks for a draft or reply)
Each argument must be one of:
- {"ref": "ob_1.title"}  (fields: title, date, amount, sender)
- {"user_input": "calendar_id"}
- {"llm_text": "text you wrote", "derived_from": ["ob_1"]}  (description, subject, body only)
For events use: title={"ref":"ob_N.title"}, start={"ref":"ob_N.date"},
calendar_id={"user_input":"calendar_id"}.
Never invent values. If nothing should be done, reply {"steps": []}."""


@dataclass(frozen=True)
class PlannerItem:
    """Everything the planner may know about an obligation."""

    id: str
    kind: ObligationKind


class PlanStep(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)

    tool: str
    args: dict[str, dict]


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)

    steps: list[PlanStep] = Field(max_length=MAX_PLAN_STEPS)


def fallback_plan(items: Sequence[PlannerItem]) -> Plan:
    """Deterministic plan: one calendar event per obligation."""
    return Plan(
        steps=[
            PlanStep(
                tool="calendar_create_event",
                args={
                    "title": {"ref": f"{item.id}.title"},
                    "start": {"ref": f"{item.id}.date"},
                    "calendar_id": {"user_input": "calendar_id"},
                },
            )
            for item in items[:MAX_PLAN_STEPS]
        ]
    )


def _parse_reply(raw: str) -> Plan:
    cleaned = raw.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", cleaned, re.DOTALL)
    if fenced:
        cleaned = fenced[1]
    plan = Plan.model_validate(json.loads(cleaned))
    if any(step.tool not in ALLOWED_TOOLS for step in plan.steps):
        raise ValueError("plan uses a tool that is not allowed")
    return plan


def make_plan(
    user_goal: str, items: Sequence[PlannerItem], llm: LLMClient | None = None
) -> Plan:
    if not items:
        return Plan(steps=[])
    if llm is not None:
        prompt = json.dumps(
            {"user_goal": user_goal, "obligations": [asdict(i) for i in items]}
        )
        for attempt in range(1, LLM_MAX_ATTEMPTS + 1):
            try:
                raw = llm.complete(
                    system=SYSTEM_PROMPT, user=prompt, temperature=TEMPERATURE
                )
                return _parse_reply(raw)
            except (LLMError, ValueError, ValidationError, RecursionError) as exc:
                logger.warning(
                    "planner attempt %d failed: %s", attempt, type(exc).__name__
                )
        logger.warning("planner using deterministic fallback")
    return fallback_plan(items)
