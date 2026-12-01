"""Real Google client (Gmail + Calendar). Same interface as MockGoogleClient.

Credentials come from creds_provider(identifier), supplied by the backend.
Tokens are never stored here. Google libraries are imported lazily so that
MOCK_MODE works without them installed.
"""
from __future__ import annotations

import base64
import html
import re
from datetime import datetime, timezone
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formatdate, getaddresses
from typing import Any, Callable

from ._util import clean_header, default_end, format_utc, is_date_only, normalize_when, parse_when
from .errors import EtagMismatch, IntegrationError, NotFoundError

_EVENT_FIELDS = {"title", "start", "end", "description", "attendees"}
_SANDBOX_SENDER = "sandbox-sender@handrail.example"


def _b64_decode(data: str) -> str:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", errors="replace")


def _find_part(payload: dict, mime: str) -> str | None:
    if payload.get("mimeType") == mime and payload.get("body", {}).get("data"):
        return payload["body"]["data"]
    for part in payload.get("parts") or []:
        found = _find_part(part, mime)
        if found:
            return found
    return None


def _extract_body(payload: dict) -> str:
    plain = _find_part(payload, "text/plain")
    if plain:
        return _b64_decode(plain)
    raw_html = _find_part(payload, "text/html")
    if raw_html:
        text = re.sub(r"(?is)<(script|style).*?</\1>", " ", _b64_decode(raw_html))
        text = re.sub(r"<[^>]+>", " ", text)
        return " ".join(html.unescape(text).split())
    return ""


def _when_body(value: str) -> dict:
    if is_date_only(value):
        return {"date": normalize_when(value)}
    return {"dateTime": normalize_when(value), "timeZone": "UTC"}


class RealGoogleClient:
    def __init__(self, creds_provider: Callable[[str], Any]) -> None:
        self._creds_provider = creds_provider

    # ---------------------------------------------------------------- plumbing
    def _gmail(self, identifier: str):
        from googleapiclient.discovery import build
        return build("gmail", "v1", credentials=self._creds_provider(identifier), cache_discovery=False)

    def _calendar(self, identifier: str):
        from googleapiclient.discovery import build
        return build("calendar", "v3", credentials=self._creds_provider(identifier), cache_discovery=False)

    @staticmethod
    def _run(request, what: str):
        from googleapiclient.errors import HttpError
        try:
            return request.execute()
        except HttpError as exc:
            status = getattr(exc.resp, "status", None)
            if status in (404, 410):
                raise NotFoundError(f"Not found while trying to {what}") from exc
            raise IntegrationError(f"Google API error {status} while trying to {what}") from exc

    @staticmethod
    def _headers(message: dict) -> dict[str, str]:
        return {h["name"].lower(): h["value"] for h in message.get("payload", {}).get("headers", [])}

    @staticmethod
    def _internal_date(message: dict) -> str:
        ms = int(message.get("internalDate", 0))
        return format_utc(datetime.fromtimestamp(ms / 1000, tz=timezone.utc))

    @staticmethod
    def _raw(msg: EmailMessage) -> str:
        return base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")

    @staticmethod
    def _mime(to, subject, body, cc=None, bcc=None) -> EmailMessage:
        msg = EmailMessage()
        msg["To"] = ", ".join(clean_header(a) for a in to)
        if cc:
            msg["Cc"] = ", ".join(clean_header(a) for a in cc)
        if bcc:
            msg["Bcc"] = ", ".join(clean_header(a) for a in bcc)
        msg["Subject"] = clean_header(subject)
        msg.set_content(body)
        return msg

    # ------------------------------------------------------------------- mail
    def list_messages(self, user_id: str, query: str, max_results: int = 10) -> list[dict]:
        if max_results <= 0:
            return []
        gmail = self._gmail(user_id)
        resp = self._run(
            gmail.users().messages().list(userId="me", q=query or "", maxResults=max_results),
            "list messages",
        )
        out = []
        for ref in resp.get("messages", []):
            m = self._run(
                gmail.users().messages().get(
                    userId="me", id=ref["id"], format="metadata", metadataHeaders=["From", "Subject"]),
                "read message metadata",
            )
            h = self._headers(m)
            out.append({"id": m["id"], "from": h.get("from", ""), "subject": h.get("subject", ""),
                        "date": self._internal_date(m)})
        return out

    def get_message(self, user_id: str, message_id: str) -> dict:
        gmail = self._gmail(user_id)
        m = self._run(gmail.users().messages().get(userId="me", id=message_id, format="full"), "read message")
        h = self._headers(m)
        return {
            "id": m["id"],
            "from": h.get("from", ""),
            "to": [addr for _, addr in getaddresses([h.get("to", "")]) if addr],
            "subject": h.get("subject", ""),
            "date": self._internal_date(m),
            "body_text": _extract_body(m.get("payload", {})),
            "snippet": html.unescape(m.get("snippet", ""))[:100],
        }

    def insert_message(self, mailbox: str, from_name: str, subject: str, body_text: str) -> str:
        msg = EmailMessage()
        msg["From"] = Address(display_name=clean_header(from_name), addr_spec=_SANDBOX_SENDER)
        msg["To"] = clean_header(mailbox)
        msg["Subject"] = clean_header(subject)
        msg["Date"] = formatdate()
        msg.set_content(body_text)
        gmail = self._gmail(mailbox)
        res = self._run(
            gmail.users().messages().insert(
                userId="me", body={"raw": self._raw(msg), "labelIds": ["INBOX", "UNREAD"]}),
            "insert message (needs the gmail.insert scope)",
        )
        return res["id"]

    def create_draft(self, user_id: str, to: list[str], subject: str, body: str, cc=None, bcc=None) -> dict:
        msg = self._mime(to or [], subject, body, cc, bcc)
        res = self._run(
            self._gmail(user_id).users().drafts().create(userId="me", body={"message": {"raw": self._raw(msg)}}),
            "create draft",
        )
        return {"draft_id": res["id"]}

    def delete_draft(self, user_id: str, draft_id: str) -> None:
        self._run(self._gmail(user_id).users().drafts().delete(userId="me", id=draft_id), "delete draft")

    def send_message(self, user_id: str, to: list[str], subject: str, body: str, cc=None, bcc=None) -> dict:
        if not to:
            raise ValueError("send_message requires at least one recipient")
        msg = self._mime(to, subject, body, cc, bcc)
        res = self._run(
            self._gmail(user_id).users().messages().send(userId="me", body={"raw": self._raw(msg)}),
            "send message",
        )
        return {"message_id": res["id"]}

    # --------------------------------------------------------------- calendar
    @staticmethod
    def _when(obj: dict) -> str | None:
        value = obj.get("date") or obj.get("dateTime")
        return normalize_when(value) if value else None

    def _view(self, ev: dict) -> dict:
        return {
            "event_id": ev["id"],
            "etag": ev["etag"],
            "title": ev.get("summary", ""),
            "start": self._when(ev.get("start", {})),
            "end": self._when(ev.get("end", {})),
            "description": ev.get("description"),
            "attendees": [a["email"] for a in ev.get("attendees", []) if "email" in a],
        }

    def list_events(self, user_id: str, calendar_id: str, time_min: str, time_max: str) -> list[dict]:
        res = self._run(
            self._calendar(user_id).events().list(
                calendarId=calendar_id, timeMin=format_utc(parse_when(time_min)),
                timeMax=format_utc(parse_when(time_max)), singleEvents=True,
                orderBy="startTime", maxResults=250),
            "list events",
        )
        return [self._view(e) for e in res.get("items", [])]

    def create_event(self, user_id: str, calendar_id: str, title: str, start: str, end: str | None,
                     description: str | None = None, attendees: list[str] | None = None) -> dict:
        start_n = normalize_when(start)
        end_n = normalize_when(end) if end else default_end(start_n)
        if parse_when(end_n) <= parse_when(start_n):
            raise ValueError("Event end must be after start")
        body: dict[str, Any] = {"summary": title, "start": _when_body(start_n), "end": _when_body(end_n)}
        if description is not None:
            body["description"] = description
        if attendees:
            body["attendees"] = [{"email": a} for a in attendees]
        ev = self._run(
            self._calendar(user_id).events().insert(calendarId=calendar_id, body=body, sendUpdates="none"),
            "create event",
        )
        return {"event_id": ev["id"], "etag": ev["etag"]}

    def get_event(self, user_id: str, calendar_id: str, event_id: str) -> dict:
        ev = self._run(self._calendar(user_id).events().get(calendarId=calendar_id, eventId=event_id), "get event")
        return self._view(ev)

    def update_event(self, user_id: str, calendar_id: str, event_id: str, fields: dict, if_etag: str) -> dict:
        unknown = set(fields) - _EVENT_FIELDS
        if unknown:
            raise ValueError(f"Unknown event fields: {sorted(unknown)}")
        body: dict[str, Any] = {}
        for key, value in fields.items():
            if key == "title":
                body["summary"] = value
            elif key in ("start", "end"):
                body[key] = _when_body(value)
            elif key == "attendees":
                body["attendees"] = [{"email": a} for a in (value or [])]
            else:
                body[key] = value
        from googleapiclient.errors import HttpError
        request = self._calendar(user_id).events().patch(
            calendarId=calendar_id, eventId=event_id, body=body, sendUpdates="none")
        request.headers["If-Match"] = if_etag
        try:
            result = request.execute()
        except HttpError as exc:
            status = getattr(exc.resp, "status", None)
            if status == 412:
                try:
                    current = self.get_event(user_id, calendar_id, event_id)
                except IntegrationError:
                    current = None
                raise EtagMismatch(event_id, if_etag, current["etag"] if current else None, current) from exc
            if status in (404, 410):
                raise NotFoundError(f"Event {event_id} not found") from exc
            raise IntegrationError(f"Google API error {status} while trying to update event") from exc
        return {"event_id": event_id, "etag": result["etag"]}

    def delete_event(self, user_id: str, calendar_id: str, event_id: str) -> None:
        self._run(
            self._calendar(user_id).events().delete(calendarId=calendar_id, eventId=event_id, sendUpdates="none"),
            "delete event",
        )