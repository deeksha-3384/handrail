"""Tool catalogue (contract Section 5.1). Used by the stubs now and by the real gateway and policy engine later."""
from dataclasses import dataclass

from contracts.schemas import Tier, UndoClass


@dataclass(frozen=True)
class ToolSpec:
    name: str
    tier: Tier
    sink_args: tuple[str, ...]
    data_args: tuple[str, ...]
    undo_class: UndoClass | None  # None for reads (no proposal is created)

    @property
    def arg_names(self) -> frozenset[str]:
        return frozenset(self.sink_args) | frozenset(self.data_args)


_SPECS = [
    ToolSpec("gmail_list_messages", "t0", (), ("query", "max_results"), None),
    ToolSpec("gmail_read_message", "t0", (), ("message_id",), None),
    ToolSpec("gmail_create_draft", "t1", ("to", "cc", "bcc"), ("subject", "body"), "reversible"),
    ToolSpec("gmail_send_message", "t2", ("to", "cc", "bcc", "attachments"), ("subject", "body"), "irreversible"),
    ToolSpec("calendar_list_events", "t0", (), ("calendar_id", "time_min", "time_max"), None),
    ToolSpec("calendar_create_event", "t1", ("calendar_id", "attendees"), ("title", "start", "end", "description"), "reversible"),
    ToolSpec("calendar_update_event", "t1", ("event_id", "attendees"), ("title", "start", "end", "description"), "conditional"),
    ToolSpec("calendar_delete_event", "t3", ("event_id",), (), "irreversible"),
]

TOOLS: dict[str, ToolSpec] = {s.name: s for s in _SPECS}


def get_tool(name: str) -> ToolSpec | None:
    return TOOLS.get(name)