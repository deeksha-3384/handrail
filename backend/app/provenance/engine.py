"""Provenance and trust engine. Pure logic, no database.

The backend is the only authority on trust. Clients send origin metadata; this module decides trust.
Principle: nothing is trusted unless the backend can verify it. Anything unverifiable becomes "unknown".

  user_input       trusted only if the source is a registered user input AND the value matches what the user gave
  system_default   trusted only for non-sink arguments, or sink values on a server-side allowlist
  email_extracted  always untrusted
  llm_derived      worst trust of its parents (trusted-only parents -> "derived"); no or unregistered parents -> unknown
  missing / unknown  unknown (treated as untrusted by policy)
"""
from dataclasses import dataclass
from typing import Any

from contracts.schemas import ArgumentIn, SourceType, Trust

from ..tools import ToolSpec
from .snippets import BodyCache, make_snippet

TRUST_RANK: dict[str, int] = {"trusted": 0, "derived": 1, "untrusted": 2, "unknown": 3}

# Server-side defaults the agent may claim as system_default on a sink argument.
SYSTEM_DEFAULT_ALLOWLIST: dict[str, set[str]] = {"calendar_id": {"primary"}}


def worst_trust(trusts: list[str]) -> Trust:
    if not trusts:
        return "unknown"
    return max(trusts, key=TRUST_RANK.__getitem__)  # type: ignore[return-value]


@dataclass(frozen=True)
class SourceInfo:
    id: str
    type: SourceType
    trust: Trust  # trusted for user_input and system; untrusted for email and calendar_event
    value: Any = None  # only for user_input sources (small values the user typed or chose)
    label: str = ""


class SourceRegistry:
    def __init__(self) -> None:
        self._items: dict[str, SourceInfo] = {}

    def add(self, info: SourceInfo) -> SourceInfo:
        self._items[info.id] = info
        return info

    def get(self, source_id: str | None) -> SourceInfo | None:
        return self._items.get(source_id) if source_id else None

    def __contains__(self, source_id: str) -> bool:
        return source_id in self._items

    def __len__(self) -> int:
        return len(self._items)


@dataclass
class ResolvedArgument:
    name: str
    value: Any
    origin: dict[str, Any] | None
    trust: Trust
    is_sink: bool
    snippet: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"name": self.name, "value": self.value, "origin": self.origin,
                "trust": self.trust, "is_sink": self.is_sink, "snippet": self.snippet}


def _matches_user_value(arg_value: Any, registered: Any) -> bool:
    return arg_value == registered or (isinstance(arg_value, list) and arg_value == [registered])


def compute_trust(arg: ArgumentIn, is_sink: bool, registry: SourceRegistry) -> Trust:
    origin = arg.origin
    if origin is None:
        return "unknown"
    kind = origin.type

    if kind == "user_input":
        info = registry.get(origin.source_id)
        if info and info.type == "user_input" and info.trust == "trusted" and _matches_user_value(arg.value, info.value):
            return "trusted"
        return "unknown"  # claimed user input that cannot be verified

    if kind == "system_default":
        if not is_sink:
            return "trusted"
        allowed = SYSTEM_DEFAULT_ALLOWLIST.get(arg.name, set())
        return "trusted" if isinstance(arg.value, str) and arg.value in allowed else "unknown"

    if kind == "email_extracted":
        return "untrusted"

    if kind == "llm_derived":
        if not origin.derived_from:
            return "unknown"
        parent_trusts: list[str] = []
        for parent_id in origin.derived_from:
            parent = registry.get(parent_id)
            if parent is None:
                return "unknown"  # cannot verify a parent
            parent_trusts.append(parent.trust)
        result = worst_trust(parent_trusts)
        return "derived" if result == "trusted" else result

    return "unknown"


def resolve_arguments(spec: ToolSpec, args: list[ArgumentIn], registry: SourceRegistry,
                      bodies: BodyCache | None = None) -> list[ResolvedArgument]:
    resolved: list[ResolvedArgument] = []
    for arg in args:
        is_sink = arg.name in spec.sink_args
        trust = compute_trust(arg, is_sink, registry)
        snippet = None
        if arg.origin is not None and arg.origin.type == "email_extracted" and bodies is not None:
            snippet = make_snippet(bodies.get(arg.origin.source_id) or "", arg.origin.span)
        resolved.append(ResolvedArgument(
            name=arg.name, value=arg.value,
            origin=arg.origin.model_dump(mode="json") if arg.origin else None,
            trust=trust, is_sink=is_sink, snippet=snippet))
    return resolved