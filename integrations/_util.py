"""Helpers shared by the real and mock clients."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone


def is_date_only(value: str) -> bool:
    return len(value) == 10 and value[4] == "-" and value[7] == "-"


def parse_when(value: str) -> datetime:
    """Parse 'YYYY-MM-DD' or ISO-8601 into an aware UTC datetime."""
    if is_date_only(value):
        d = date.fromisoformat(value)
        return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def format_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def normalize_when(value: str) -> str:
    """Date-only stays date-only; datetimes become UTC with a Z suffix."""
    if is_date_only(value):
        date.fromisoformat(value)  # validates
        return value
    return format_utc(parse_when(value))


def default_end(start: str) -> str:
    """All-day: next day (Google's end date is exclusive). Timed: +1 hour."""
    if is_date_only(start):
        return (date.fromisoformat(start) + timedelta(days=1)).isoformat()
    return format_utc(parse_when(start) + timedelta(hours=1))


def now_utc_str() -> str:
    return format_utc(datetime.now(timezone.utc))


def clean_header(value: str) -> str:
    """Collapse whitespace/newlines so a value cannot inject mail headers."""
    return " ".join(str(value).replace("\r", " ").replace("\n", " ").split())