"""The controlled pipeline (team contract Section 8.2).

read -> extract (no tools) -> plan (no email text) -> resolve (code) -> gateway.
Every write goes through Handrail; this code never retries or works around a decision.
"""

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from agent.config import MAX_EMAILS_PER_RUN
from agent.extractor import extract_obligations
from agent.gateway_client import GatewayError, HandrailGateway
from agent.llm import LLMClient
from agent.planner import PlannerItem, make_plan
from agent.resolver import ResolveError, SourcedObligation, UserInput, resolve_step

logger = logging.getLogger("uvicorn.error")


@dataclass(frozen=True)
class StepResult:
    """Outcome of one planned step. Holds no argument values."""

    tool: str
    status: str  # executed | pending_approval | blocked | skipped | error
    rule_id: str | None = None
    proposal_id: str | None = None
    detail: str = ""


@dataclass
class PipelineReport:
    run_id: str
    emails_read: int = 0
    emails_failed: int = 0
    obligations: int = 0
    steps: list[StepResult] = field(default_factory=list)

    def count(self, status: str) -> int:
        return sum(1 for step in self.steps if step.status == status)


def run_pipeline(
    gateway: HandrailGateway,
    run_id: str,
    user_goal: str,
    message_ids: Sequence[str] = (),
    user_inputs: Mapping[str, UserInput] | None = None,
    extractor_llm: LLMClient | None = None,
    planner_llm: LLMClient | None = None,
) -> PipelineReport:
    """Runs one already-created run. With no message_ids, lists the inbox."""
    report = PipelineReport(run_id)
    ids = list(dict.fromkeys(message_ids))
    if not ids:
        ids = [m.id for m in gateway.list_messages(run_id).messages]

    sourced: dict[str, SourcedObligation] = {}
    for message_id in ids[:MAX_EMAILS_PER_RUN]:
        try:
            email = gateway.read_message(run_id, message_id)
        except GatewayError as exc:
            report.emails_failed += 1
            logger.warning("run=%r email read failed: %s", run_id, exc.code)
            continue
        report.emails_read += 1
        message = email.message
        for obligation in extract_obligations(
            message.body_text,
            message.sender,
            message.date,
            extractor_llm,
            start_index=len(sourced) + 1,
        ):
            sourced[obligation.id] = SourcedObligation(obligation, email.source_id)
    report.obligations = len(sourced)

    # Only IDs and kinds cross this line.
    items = [PlannerItem(s.obligation.id, s.obligation.kind) for s in sourced.values()]
    plan = make_plan(user_goal, items, planner_llm)

    for step in plan.steps:
        try:
            arguments = resolve_step(step, sourced, user_inputs or {})
        except ResolveError as exc:
            report.steps.append(StepResult(step.tool, "skipped", detail=str(exc)))
            continue
        try:
            outcome = gateway.call_tool(run_id, step.tool, arguments)
        except GatewayError as exc:
            report.steps.append(StepResult(step.tool, "error", detail=exc.code))
            continue
        report.steps.append(
            StepResult(step.tool, outcome.status, outcome.rule_id, outcome.proposal_id)
        )

    for result in report.steps:
        logger.info(
            "run=%r tool=%s status=%s rule=%s",
            run_id, result.tool, result.status, result.rule_id,
        )
    return report
