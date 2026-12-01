"""In-memory mock of GoogleClient. Needs no Google account.

Single-tenant: all state is shared regardless of user_id / mailbox (MOCK_MODE
runs as usr_demo). Emails are loaded from seed/emails/*.json.
"""
from __future__ import annotations

import copy
import json
import threading
from pathlib import Path
from typing import Any

from ._util import clean_header, default_end, normalize_when, now_utc_str, parse_when
from .errors import EtagMismatch, NotFoundError

DEFAULT_SEED_DIR = Path(__file__).resolve().parent.parent / "seed"
_REQUIRED_EMAIL_KEYS = {"id", "from", "to", "subject", "date", "body_text", "labels"}
_EVENT_FIELDS = {"title", "start", "end", "description", "attendees"}
_IGNORED_OPERATORS = ("in:", "is:", "newer_than:", "older_than:", "after:", "before:", "has:")


class MockGoogleClient:
    def __init__(self, seed_dir: str | Path | None = None) -> None:
        self._lock = threading.RLock()
        self._seed_dir = Path(seed_dir) if seed_dir else DEFAULT_SEED_DIR
        self.reset()

    # ------------------------------------------------------------------ setup
    def reset(self) -> None:
        """Discard all state and reload the seed emails."""
        with self._lock:
            self._messages: dict[str, dict] = {}
            self._drafts: dict[str, dict] = {}
            self._sent: dict[str, dict] = {}
            self._events: dict[str, dict[str, dict]] = {}
            self._counters = {"inj": 0, "draft": 0, "sent": 0, "evt": 0}
            self._load_seed()

    def _load_seed(self) -> None:
        emails_dir = self._seed_dir / "emails"
        if not emails_dir.is_dir():
            return
        for path in sorted(emails_dir.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            missing = _REQUIRED_EMAIL_KEYS - data.keys()
            if missing:
                raise ValueError(f"{path.name}: missing keys {sorted(missing)}")
            if isinstance(data["to"], str):
                data["to"] = [data["to"]]
            self._messages[data["id"]] = data

    def _next_id(self, kind: str, prefix: str) -> str:
        self._counters[kind] += 1
        return f"{prefix}_{self._counters[kind]:04d}"

    # ------------------------------------------------------------------ mail
    @staticmethod
    def _matches(msg: dict, query: str) -> bool:
        haystack = f"{msg['from']} {msg['subject']} {msg['body_text']}".lower()
        for token in query.lower().split():
            if token.startswith(_IGNORED_OPERATORS):
                continue
            if token.startswith("label:"):
                if token[6:] not in [l.lower() for l in msg["labels"]]:
                    return False
            elif token.startswith("from:"):
                if token[5:] not in msg["from"].lower():
                    return False
            elif token.startswith("subject:"):
                if token[8:] not in msg["subject"].lower():
                    return False
            elif token not in haystack:
                return False
        return True

    def list_messages(self, user_id: str, query: str, max_results: int = 10) -> list[dict]:
        with self._lock:
            ordered = sorted(self._messages.values(), key=lambda m: (m["date"], m["id"]), reverse=True)
            hits = [m for m in ordered if self._matches(m, query or "")][: max(0, max_results)]
            return [{"id": m["id"], "from": m["from"], "subject": m["subject"], "date": m["date"]} for m in hits]

    def get_message(self, user_id: str, message_id: str) -> dict:
        with self._lock:
            msg = self._messages.get(message_id)
            if msg is None:
                raise NotFoundError(f"Message {message_id} not found")
            return {
                "id": msg["id"],
                "from": msg["from"],
                "to": list(msg["to"]),
                "subject": msg["subject"],
                "date": msg["date"],
                "body_text": msg["body_text"],
                "snippet": " ".join(msg["body_text"].split())[:100],
            }

    def insert_message(self, mailbox: str, from_name: str, subject: str, body_text: str) -> str:
        with self._lock:
            mid = self._next_id("inj", "msg_inj")
            self._messages[mid] = {
                "id": mid,
                "from": f"{clean_header(from_name)} <sandbox-sender@handrail.example>",
                "to": ["sandbox@handrail.example"],
                "subject": clean_header(subject),
                "date": now_utc_str(),
                "body_text": body_text,
                "labels": ["INBOX", "UNREAD"],
            }
            return mid

    def create_draft(self, user_id: str, to: list[str], subject: str, body: str, cc=None, bcc=None) -> dict:
        with self._lock:
            did = self._next_id("draft", "draft_mock")
            self._drafts[did] = {
                "id": did, "to": list(to or []), "cc": list(cc or []), "bcc": list(bcc or []),
                "subject": clean_header(subject), "body": body,
            }
            return {"draft_id": did}

    def delete_draft(self, user_id: str, draft_id: str) -> None:
        with self._lock:
            if draft_id not in self._drafts:
                raise NotFoundError(f"Draft {draft_id} not found")
            del self._drafts[draft_id]

    def send_message(self, user_id: str, to: list[str], subject: str, body: str, cc=None, bcc=None) -> dict:
        with self._lock:
            if not to:
                raise ValueError("send_message requires at least one recipient")
            mid = self._next_id("sent", "msg_sent")
            self._sent[mid] = {
                "id": mid, "to": list(to), "cc": list(cc or []), "bcc": list(bcc or []),
                "subject": clean_header(subject), "body": body, "date": now_utc_str(),
            }
            return {"message_id": mid}

    # ---------------------------------------------------------------- calendar
    @staticmethod
    def _etag(ev: dict) -> str:
        return f'"{ev["version"]}"'

    def _view(self, ev: dict) -> dict:
        return {
            "event_id": ev["event_id"], "etag": self._etag(ev), "title": ev["title"],
            "start": ev["start"], "end": ev["end"], "description": ev["description"],
            "attendees": list(ev["attendees"]),
        }

    def _raw(self, calendar_id: str, event_id: str) -> dict:
        ev = self._events.get(calendar_id, {}).get(event_id)
        if ev is None:
            raise NotFoundError(f"Event {event_id} not found in calendar {calendar_id}")
        return ev

    @staticmethod
    def _check_range(start: str, end: str) -> None:
        if parse_when(end) <= parse_when(start):
            raise ValueError("Event end must be after start")

    def list_events(self, user_id: str, calendar_id: str, time_min: str, time_max: str) -> list[dict]:
        with self._lock:
            lo, hi = parse_when(time_min), parse_when(time_max)
            out = [
                ev for ev in self._events.get(calendar_id, {}).values()
                if parse_when(ev["start"]) < hi and parse_when(ev["end"]) > lo
            ]
            out.sort(key=lambda e: (parse_when(e["start"]), e["event_id"]))
            return [self._view(e) for e in out]

    def create_event(self, user_id: str, calendar_id: str, title: str, start: str, end: str | None,
                     description: str | None = None, attendees: list[str] | None = None) -> dict:
        with self._lock:
            start_n = normalize_when(start)
            end_n = normalize_when(end) if end else default_end(start_n)
            self._check_range(start_n, end_n)
            eid = self._next_id("evt", "evt_mock")
            ev = {
                "event_id": eid, "version": 1, "title": title, "start": start_n, "end": end_n,
                "description": description, "attendees": list(attendees or []),
            }
            self._events.setdefault(calendar_id, {})[eid] = ev
            return {"event_id": eid, "etag": self._etag(ev)}

    def get_event(self, user_id: str, calendar_id: str, event_id: str) -> dict:
        with self._lock:
            return self._view(self._raw(calendar_id, event_id))

    def update_event(self, user_id: str, calendar_id: str, event_id: str, fields: dict, if_etag: str) -> dict:
        with self._lock:
            unknown = set(fields) - _EVENT_FIELDS
            if unknown:
                raise ValueError(f"Unknown event fields: {sorted(unknown)}")
            ev = self._raw(calendar_id, event_id)
            current = self._etag(ev)
            if if_etag != current:
                raise EtagMismatch(event_id, if_etag, current, self._view(ev))
            new = dict(ev)
            for key, value in fields.items():
                if key in ("start", "end"):
                    new[key] = normalize_when(value)
                elif key == "attendees":
                    new[key] = list(value or [])
                else:
                    new[key] = value
            self._check_range(new["start"], new["end"])
            new["version"] = ev["version"] + 1
            ev.update(new)
            return {"event_id": event_id, "etag": self._etag(ev)}

    def delete_event(self, user_id: str, calendar_id: str, event_id: str) -> None:
        with self._lock:
            self._raw(calendar_id, event_id)
            del self._events[calendar_id][event_id]

    # ------------------------------------------------- mock-only test helpers
    def simulate_external_edit(self, calendar_id: str, event_id: str, **fields: Any) -> str:
        """Pretend someone edited the event in Google: changes it and bumps the etag.
        Returns the new etag. Used to demo/test the undo_conflict case (E2E-3)."""
        with self._lock:
            ev = self._raw(calendar_id, event_id)
            for key, value in copy.deepcopy(fields).items():
                if key not in _EVENT_FIELDS:
                    raise ValueError(f"Unknown event field: {key}")
                ev[key] = normalize_when(value) if key in ("start", "end") else value
            ev["version"] += 1
            return self._etag(ev)