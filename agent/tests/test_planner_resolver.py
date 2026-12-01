import inspect
import json

import pytest

from agent.extractor import extract_obligations
from agent.llm import LLMError
from agent.planner import PlannerItem, PlanStep, fallback_plan, make_plan
from agent.resolver import ResolveError, SourcedObligation, UserInput, resolve_step
from agent.tests.test_extractor import FEE, SENDER, SENT, CannedLLM

ITEMS = [PlannerItem("ob_1", "bill")]
CAL = {"calendar_id": UserInput("primary", "src_user")}


def sourced() -> dict[str, SourcedObligation]:
    (ob,) = extract_obligations(FEE, SENDER, SENT)
    return {"ob_1": SourcedObligation(ob, "src_email")}


def step(tool: str = "calendar_create_event", **args: dict) -> PlanStep:
    return PlanStep(tool=tool, args=args)


def event(**changes: dict) -> PlanStep:
    return step(**{**fallback_plan(ITEMS).steps[0].args, **changes})


def test_planner_input_cannot_hold_email_text() -> None:
    assert list(inspect.signature(PlannerItem).parameters) == ["id", "kind"]


def test_planner_llm_sees_only_goal_ids_and_kinds() -> None:
    llm = CannedLLM(fallback_plan(ITEMS).model_dump_json())
    assert make_plan("my goal", ITEMS, llm) == fallback_plan(ITEMS)
    assert json.loads(llm.calls[0]["user"]) == {
        "user_goal": "my goal",
        "obligations": [{"id": "ob_1", "kind": "bill"}],
    }
    assert llm.calls[0]["temperature"] == 0.0


@pytest.mark.parametrize(
    "bad",
    [
        LLMError("down"),
        "not json",
        '{"steps":[{"tool":"gmail_send_message","args":{}}]}',
        '{"steps":[{"tool":"calendar_delete_event","args":{}}]}',
        '{"steps":[],"extra":1}',
    ],
)
def test_bad_plans_fall_back(bad: object) -> None:
    llm = CannedLLM(bad)
    assert make_plan("goal", ITEMS, llm) == fallback_plan(ITEMS)
    assert len(llm.calls) == 3


def test_no_obligations_means_no_llm_call() -> None:
    llm = CannedLLM("unused")
    assert make_plan("goal", [], llm).steps == []
    assert llm.calls == []


def test_event_has_every_origin() -> None:
    args = {a.name: a for a in resolve_step(event(), sourced(), CAL)}
    assert args["start"].value == "2026-12-05"
    for name in ("title", "start"):
        origin = args[name].origin
        assert (origin.type, origin.source_id) == ("email_extracted", "src_email")
    start, end = args["start"].origin.span
    assert FEE[start:end] == "2026-12-05"
    calendar = args["calendar_id"].origin
    assert (calendar.type, calendar.source_id) == ("user_input", "src_user")


def test_calendar_without_user_source_is_system_default() -> None:
    args = {a.name: a for a in resolve_step(event(), sourced(), {})}
    assert args["calendar_id"].value == "primary"
    assert args["calendar_id"].origin.type == "system_default"


def test_model_text_keeps_parent_sources() -> None:
    spec = {"llm_text": "Pay the fee", "derived_from": ["ob_1"]}
    args = resolve_step(event(description=spec), sourced(), CAL)
    (description,) = [a for a in args if a.name == "description"]
    assert description.origin.type == "llm_derived"
    assert description.origin.derived_from == ["src_email"]


@pytest.mark.parametrize(
    "bad",
    [
        event(attendees={"ref": "ob_1.sender"}),
        event(calendar_id={"ref": "ob_1.title"}),
        event(calendar_id={"llm_text": "x", "derived_from": ["ob_1"]}),
        event(calendar_id={"value": "attacker@evil.example"}),
        event(title={"value": "literal"}),
        event(start={"ref": "ob_1.title"}),
        event(start={"ref": "ob_9.date"}),
        event(start={"ref": "ob_1.__class__"}),
        event(start={"ref": "ob_1.date", "value": "x"}),
        event(description={"llm_text": "x", "derived_from": []}),
        event(description={"llm_text": "x", "derived_from": ["src_made_up"]}),
        step(title={"ref": "ob_1.title"}),
        step("gmail_send_message", to={"ref": "ob_1.sender"}),
        step("gmail_create_draft", to={"llm_text": "a@b.c", "derived_from": ["ob_1"]}),
        step("gmail_create_draft", to={"user_input": "to"}),
    ],
)
def test_unsafe_steps_are_rejected(bad: PlanStep) -> None:
    with pytest.raises(ResolveError):
        resolve_step(bad, sourced(), CAL)


def test_missing_date_is_rejected() -> None:
    found = sourced()
    ob = found["ob_1"].obligation.model_copy(update={"date": None})
    with pytest.raises(ResolveError):
        resolve_step(event(), {"ob_1": SourcedObligation(ob, "src_email")}, CAL)


@pytest.mark.parametrize(
    ("plan_step", "expected"),
    [
        (event(), ("allow", "R-DATA-TAINTED")),
        (
            step("gmail_create_draft", to={"ref": "ob_1.sender"}),
            ("request_approval", "R-SINK-TAINTED-DRAFT"),
        ),
    ],
)
def test_the_team_policy_engine_accepts_our_origins(
    plan_step: PlanStep, expected: tuple[str, str]
) -> None:
    """Contract Section 5.3, checked with the backend's real trust and policy code."""
    pytest.importorskip("sqlalchemy", reason="backend requirements not installed")
    from backend.app.policy.engine import evaluate
    from backend.app.provenance.engine import (
        SourceInfo, SourceRegistry, resolve_arguments,
    )
    from backend.app.tools import get_tool

    registry = SourceRegistry()
    registry.add(SourceInfo("src_user", "user_input", "trusted", value="primary"))
    registry.add(SourceInfo("src_email", "email", "untrusted"))
    spec = get_tool(plan_step.tool)
    resolved = resolve_arguments(
        spec, resolve_step(plan_step, sourced(), CAL), registry
    )
    decision = evaluate(spec, resolved)
    assert (decision.decision, decision.rule_id) == expected
