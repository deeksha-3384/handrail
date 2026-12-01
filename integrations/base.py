"""The GoogleClient contract (Team Contract Section 8.4). Do not change without approval."""
from __future__ import annotations

from typing import Protocol


class GoogleClient(Protocol):
    def list_messages(self, user_id: str, query: str, max_results: int = 10) -> list[dict]: ...  # {id, from, subject, date}
    def get_message(self, user_id: str, message_id: str) -> dict: ...  # {id, from, to[], subject, date, body_text, snippet}
    def insert_message(self, mailbox: str, from_name: str, subject: str, body_text: str) -> str: ...  # sandbox only; returns message_id
    def create_draft(self, user_id: str, to: list[str], subject: str, body: str, cc=None, bcc=None) -> dict: ...  # {draft_id}
    def delete_draft(self, user_id: str, draft_id: str) -> None: ...
    def send_message(self, user_id: str, to: list[str], subject: str, body: str, cc=None, bcc=None) -> dict: ...  # {message_id}
    def list_events(self, user_id: str, calendar_id: str, time_min: str, time_max: str) -> list[dict]: ...
    def create_event(self, user_id: str, calendar_id: str, title: str, start: str, end: str | None,
                     description: str | None = None, attendees: list[str] | None = None) -> dict: ...  # {event_id, etag}
    def get_event(self, user_id: str, calendar_id: str, event_id: str) -> dict: ...  # {event_id, etag, title, start, end, description, attendees}
    def update_event(self, user_id: str, calendar_id: str, event_id: str, fields: dict, if_etag: str) -> dict: ...  # raises EtagMismatch
    def delete_event(self, user_id: str, calendar_id: str, event_id: str) -> None: ...