"""Deterministic policy engine. No LLM, no I/O: the same inputs always give the same decision.

Order: pinned tool -> reads -> kill switch -> tool and sink rules -> user rails (stricter only).
A sink argument is one that sends data or authority outside the user's control (recipient, attendee, target).
Only trust == "trusted" is acceptable at a sink. Data (non-sink) arguments may be tainted."""
from dataclasses import dataclass
from typing import Any

from contracts.schemas import Decision

from ..provenance.engine import ResolvedArgument
from ..tools import ToolSpec

STRICTNESS: dict[str, int] = {"allow": 0, "request_approval": 1, "block": 2}


@dataclass(frozen=True)
class PolicyDecision:
    decision: Decision
    rule_id: str
    reason: str


def _present(value: Any) -> bool:
    return value not in (None, "", [], {})


def _names(args: list[ResolvedArgument]) -> str:
    return ", ".join(sorted({a.name for a in args}))


def _base_decision(spec: ToolSpec, args: list[ResolvedArgument]) -> PolicyDecision:
    sinks = [a for a in args if a.is_sink and _present(a.value)]
    untrusted = [a for a in sinks if a.trust == "untrusted"]
    unknown = [a for a in sinks if a.trust == "unknown"]
    derived = [a for a in sinks if a.trust == "derived"]
    name = spec.name

    if name == "gmail_send_message" and untrusted:
        return PolicyDecision("block", "R-SINK-TAINTED-SEND",
                              f"{_names(untrusted)} came from untrusted content, so it cannot reach the send tool.")
    if name in ("calendar_create_event", "calendar_update_event"):
        bad = [a for a in untrusted if a.name == "attendees"]
        if bad:
            return PolicyDecision("block", "R-SINK-ATTENDEE", "Attendees came from untrusted content, so they were blocked.")
    if name == "calendar_delete_event" and untrusted:
        return PolicyDecision("block", "R-DELETE", "The event to delete was chosen by untrusted content, so it was blocked.")
    if name == "gmail_create_draft" and untrusted:
        return PolicyDecision("request_approval", "R-SINK-TAINTED-DRAFT",
                              f"{_names(untrusted)} came from untrusted content; please check the draft.")

    if unknown:
        return PolicyDecision("request_approval", "R-SINK-UNKNOWN",
                              f"{_names(unknown)} has no verified origin, so it is treated as unknown and needs your approval.")
    if untrusted or derived:
        return PolicyDecision("request_approval", "R-SINK-UNTRUSTED",
                              f"{_names(untrusted + derived)} did not come directly from you, so it needs your approval.")

    # Every sink argument is trusted from here on.
    if name == "gmail_send_message":
        return PolicyDecision("request_approval", "R-SEND-ALWAYS-ASK", "Sending email always needs your approval.")
    if name == "calendar_delete_event":
        return PolicyDecision("request_approval", "R-DELETE", "Deleting an event needs your approval.")
    if name == "calendar_update_event":
        return PolicyDecision("request_approval", "R-UPDATE", "Changing an existing event needs your approval.")
    if any(a.name == "attendees" for a in sinks):
        return PolicyDecision("request_approval", "R-SINK-ATTENDEE", "Inviting attendees needs your approval.")
    return PolicyDecision("allow", "R-DATA-TAINTED", "Tainted values only in data fields; destinations are trusted.")


def _apply_rails(spec: ToolSpec, args: list[ResolvedArgument], result: PolicyDecision,
                 rails: list[dict[str, Any]] | None) -> PolicyDecision:
    """User rails can only make the outcome stricter, never looser."""
    for rail in rails or []:
        action = rail.get("action")
        if action not in ("request_approval", "block"):
            continue
        if rail.get("tool", "*") not in ("*", spec.name):
            continue
        cond = rail.get("arg_trust")
        if cond and not any(a.name == cond.get("arg") and a.trust in cond.get("trust_in", []) for a in args):
            continue
        if STRICTNESS[action] > STRICTNESS[result.decision]:
            label = rail.get("text") or rail.get("id") or "rail"
            result = PolicyDecision(action, "R-USER-RAIL", f"Your rail applies: {label}")
    return result


def evaluate(spec: ToolSpec, args: list[ResolvedArgument], *, rails: list[dict[str, Any]] | None = None,
             tool_quarantined: bool = False, kill_switch: bool = False) -> PolicyDecision:
    if tool_quarantined:
        return PolicyDecision("block", "R-PIN", "This tool's definition changed since it was pinned; blocked until re-approved.")
    if spec.tier == "t0":
        result = PolicyDecision("allow", "R-READ", "Read executed; the result is registered as an untrusted source.")
    elif kill_switch:
        return PolicyDecision("block", "R-KILL-SWITCH", "All writes are disabled by the kill switch.")
    else:
        result = _base_decision(spec, args)
    return _apply_rails(spec, args, result, rails)