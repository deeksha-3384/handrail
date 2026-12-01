"""Resolver: plain code that turns references into values and attaches origins.

No LLM. Every argument has an allowlist of where its value may come from.
Anything else rejects the whole step. Trust is never set here.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from agent.config import DEFAULT_CALENDAR_ID
from agent.models import Obligation
from agent.planner import PlanStep
from contracts.schemas import ArgumentIn, Origin


class ResolveError(Exception):
    """A step cannot be resolved safely. Messages never contain email text."""


@dataclass(frozen=True)
class SourcedObligation:
    obligation: Obligation
    source_id: str  # from gmail_read_message for the email it came from


@dataclass(frozen=True)
class UserInput:
    value: str
    source_id: str  # from POST /v1/runs user_input_sources


@dataclass(frozen=True)
class _Rule:
    ref_fields: tuple[str, ...] = ()
    user_input: str | None = None
    llm_text: bool = False


# llm_text is never allowed for a sink (recipient or target) argument.
_RULES: dict[str, dict[str, _Rule]] = {
    "calendar_create_event": {
        "title": _Rule(ref_fields=("title",)),
        "start": _Rule(ref_fields=("date",)),
        "calendar_id": _Rule(user_input="calendar_id"),
        "description": _Rule(ref_fields=("title", "amount"), llm_text=True),
    },
    "gmail_create_draft": {
        "to": _Rule(ref_fields=("sender",), user_input="to"),
        "subject": _Rule(ref_fields=("title",), llm_text=True),
        "body": _Rule(ref_fields=("title", "date", "amount"), llm_text=True),
    },
}
_REQUIRED = {
    "calendar_create_event": ("title", "start"),
    "gmail_create_draft": ("to",),
}


def _from_ref(
    name: str,
    ref: Any,
    rule: _Rule,
    obligations: Mapping[str, SourcedObligation],
) -> ArgumentIn:
    if not isinstance(ref, str) or ref.count(".") != 1:
        raise ResolveError(f"bad reference for '{name}'")
    ob_id, field = ref.split(".")
    sourced = obligations.get(ob_id)
    if sourced is None or field not in rule.ref_fields:
        raise ResolveError(f"reference not allowed for '{name}'")
    value = getattr(sourced.obligation, field)
    if not value:
        raise ResolveError(f"the obligation has no value for '{name}'")
    span = sourced.obligation.spans.get(field)  # sender has no body span
    return ArgumentIn(
        name=name,
        value=value,
        origin=Origin(type="email_extracted", source_id=sourced.source_id, span=span),
    )


def _from_user(
    name: str, key: Any, rule: _Rule, user_inputs: Mapping[str, UserInput]
) -> ArgumentIn:
    if rule.user_input is None or key != rule.user_input:
        raise ResolveError(f"user input not allowed for '{name}'")
    given = user_inputs.get(key)
    if given is not None:
        return ArgumentIn(
            name=name,
            value=given.value,
            origin=Origin(type="user_input", source_id=given.source_id),
        )
    if name == "calendar_id":
        # Runs created by the backend give the agent no user_input source IDs.
        return ArgumentIn(
            name=name,
            value=DEFAULT_CALENDAR_ID,
            origin=Origin(type="system_default"),
        )
    raise ResolveError(f"the user gave no value for '{name}'")


def _from_llm(
    name: str,
    spec: dict[str, Any],
    rule: _Rule,
    obligations: Mapping[str, SourcedObligation],
) -> ArgumentIn:
    text, parents = spec["llm_text"], spec["derived_from"]
    if not rule.llm_text or not isinstance(text, str) or not text.strip():
        raise ResolveError(f"model-written text not allowed for '{name}'")
    if (
        not isinstance(parents, list)
        or not parents
        or not all(isinstance(p, str) and p in obligations for p in parents)
    ):
        raise ResolveError(f"'{name}' needs known parent obligations")
    source_ids = list(dict.fromkeys(obligations[p].source_id for p in parents))
    return ArgumentIn(
        name=name,
        value=text,
        origin=Origin(type="llm_derived", derived_from=source_ids),
    )


def resolve_step(
    step: PlanStep,
    obligations: Mapping[str, SourcedObligation],
    user_inputs: Mapping[str, UserInput],
) -> list[ArgumentIn]:
    rules = _RULES.get(step.tool)
    if rules is None:
        raise ResolveError("tool is not allowed")
    arguments: list[ArgumentIn] = []
    for name, spec in step.args.items():
        rule = rules.get(name)
        if rule is None:
            raise ResolveError("argument is not allowed for this tool")
        keys = set(spec)
        if keys == {"ref"}:
            arguments.append(_from_ref(name, spec["ref"], rule, obligations))
        elif keys == {"user_input"}:
            arguments.append(_from_user(name, spec["user_input"], rule, user_inputs))
        elif keys == {"llm_text", "derived_from"}:
            arguments.append(_from_llm(name, spec, rule, obligations))
        else:
            # Includes literal values, which could smuggle in any value.
            raise ResolveError(f"'{name}' is not a reference")
    if any(required not in step.args for required in _REQUIRED[step.tool]):
        raise ResolveError("a required argument is missing")
    return arguments
