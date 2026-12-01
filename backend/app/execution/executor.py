"""Runs tool calls against a GoogleClient and describes how to undo them.
No policy decisions here: the policy engine decides first, this only executes what it allowed or the user approved."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from integrations.errors import EtagMismatch, IntegrationError, NotFoundError

from ..errors import HandrailError

DEFAULT_CALENDAR_ID = "primary"
MAX_EMAILS_PER_RUN = 10

REQUIRED_ARGS: dict[str, tuple[str, ...]] = {
    "gmail_read_message": ("message_id",),
    "gmail_create_draft": ("to",),
    "gmail_send_message": ("to",),
    "calendar_list_events": ("time_min", "time_max"),
    "calendar_create_event": ("title", "start"),
    "calendar_update_event": ("event_id",),
    "calendar_delete_event": ("event_id",),
}


@dataclass
class ReadOutcome:
    payload: dict[str, Any]
    source_type: str  # email | calendar_event
    label: str
    external_id: str | None
    sender: str | None
    content: str  # hashed only, never stored
    body: str | None  # email body, for the short-lived RAM snippet cache only


@dataclass
class ExecOutcome:
    result: dict[str, Any]
    undo_class: str  # reversible | conditional | irreversible
    inverse_tool: str | None = None
    inverse_args: dict[str, Any] = field(default_factory=dict)
    version_etag: str | None = None
    snapshot: dict[str, Any] | None = None


def as_list(value: Any) -> list[str]:
    if value is None or value == "":
        return []
    if isinstance(value, (list, tuple)):
        return [str(v) for v in value if v not in (None, "")]
    return [str(value)]


def _opt(value: Any) -> str | None:
    return None if value in (None, "") else str(value)


def _update_fields(args: dict[str, Any]) -> dict[str, Any]:
    fields: dict[str, Any] = {k: str(args[k]) for k in ("title", "start", "end", "description")
                              if args.get(k) not in (None, "")}
    if args.get("attendees") is not None:
        fields["attendees"] = as_list(args["attendees"])
    return fields


def check_args(tool: str, args: dict[str, Any]) -> str | None:
    """Returns an error message, or None if the call has what it needs to run."""
    for name in REQUIRED_ARGS.get(tool, ()):
        if args.get(name) in (None, "", []):
            return f"Missing required argument '{name}'"
    if tool == "gmail_send_message" and args.get("attachments") not in (None, "", []):
        return "Attachments are not supported yet"
    if tool == "calendar_update_event" and not _update_fields(args):
        return "Nothing to update: give at least one field to change"
    return None


def translate_error(exc: Exception) -> HandrailError:
    if isinstance(exc, HandrailError):
        return exc
    if isinstance(exc, EtagMismatch):
        return HandrailError(409, "conflict", "The event was changed after Handrail read it",
                             {"current_etag": exc.current_etag, "expected_etag": exc.expected_etag})
    if isinstance(exc, NotFoundError):
        return HandrailError(404, "not_found", "The item was not found in the connected app")
    if isinstance(exc, ValueError):
        return HandrailError(400, "invalid_request", str(exc)[:200])
    if isinstance(exc, IntegrationError):
        return HandrailError(502, "upstream_error", "The connected app returned an error")
    return HandrailError(502, "upstream_error", "The connected app returned an error")


def execute_read(client: Any, user_id: str, tool: str, args: dict[str, Any]) -> ReadOutcome:
    if tool == "gmail_read_message":
        msg = client.get_message(user_id, str(args["message_id"]))
        payload = {"message": {
            "id": msg["id"], "from": msg["from"], "to": list(msg.get("to", [])),
            "subject": msg["subject"], "date": msg["date"], "body_text": msg["body_text"],
        }}
        return ReadOutcome(payload, "email", str(msg["subject"]), str(msg["id"]), str(msg["from"]),
                           msg["body_text"], msg["body_text"])
    if tool == "gmail_list_messages":
        limit = min(max(int(args.get("max_results") or MAX_EMAILS_PER_RUN), 1), MAX_EMAILS_PER_RUN)
        messages = client.list_messages(user_id, str(args.get("query") or ""), limit)
        return ReadOutcome({"messages": messages}, "email", "Message list", None, None,
                           json.dumps(messages, sort_keys=True, default=str), None)
    if tool == "calendar_list_events":
        calendar_id = str(args.get("calendar_id") or DEFAULT_CALENDAR_ID)
        events = client.list_events(user_id, calendar_id, str(args["time_min"]), str(args["time_max"]))
        return ReadOutcome({"events": events}, "calendar_event", "Calendar events", None, None,
                           json.dumps(events, sort_keys=True, default=str), None)
    raise ValueError(f"{tool} is not a read tool")


def execute_write(client: Any, user_id: str, tool: str, args: dict[str, Any]) -> ExecOutcome:
    if tool == "calendar_create_event":
        cal = str(args.get("calendar_id") or DEFAULT_CALENDAR_ID)
        res = client.create_event(user_id, cal, str(args["title"]), str(args["start"]), _opt(args.get("end")),
                                  _opt(args.get("description")), as_list(args.get("attendees")) or None)
        return ExecOutcome(
            result={"event_id": res["event_id"], "etag": res["etag"], "calendar_id": cal},
            undo_class="reversible", inverse_tool="calendar_delete_event",
            inverse_args={"calendar_id": cal, "event_id": res["event_id"]}, version_etag=res["etag"])

    if tool == "gmail_create_draft":
        res = client.create_draft(user_id, as_list(args.get("to")), str(args.get("subject") or ""),
                                  str(args.get("body") or ""), as_list(args.get("cc")) or None,
                                  as_list(args.get("bcc")) or None)
        return ExecOutcome(result={"draft_id": res["draft_id"]}, undo_class="reversible",
                           inverse_tool="gmail_delete_draft", inverse_args={"draft_id": res["draft_id"]})

    if tool == "gmail_send_message":
        res = client.send_message(user_id, as_list(args.get("to")), str(args.get("subject") or ""),
                                  str(args.get("body") or ""), as_list(args.get("cc")) or None,
                                  as_list(args.get("bcc")) or None)
        return ExecOutcome(result={"message_id": res["message_id"]}, undo_class="irreversible")

    if tool == "calendar_update_event":
        cal = DEFAULT_CALENDAR_ID
        event_id = str(args["event_id"])
        fields = _update_fields(args)
        before = client.get_event(user_id, cal, event_id)
        res = client.update_event(user_id, cal, event_id, fields, before["etag"])
        return ExecOutcome(
            result={"event_id": event_id, "etag": res["etag"], "calendar_id": cal},
            undo_class="conditional", inverse_tool="calendar_update_event",
            inverse_args={"calendar_id": cal, "event_id": event_id, "fields": {k: before[k] for k in fields}},
            version_etag=res["etag"], snapshot=before)

    if tool == "calendar_delete_event":
        cal = DEFAULT_CALENDAR_ID
        event_id = str(args["event_id"])
        before = client.get_event(user_id, cal, event_id)
        client.delete_event(user_id, cal, event_id)
        return ExecOutcome(result={"event_id": event_id, "deleted": True}, undo_class="irreversible",
                           snapshot=before)

    raise ValueError(f"{tool} is not a write tool")