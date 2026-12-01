"""Deterministic date finding. Numeric dates such as 05/12/2026 are day-first."""

import re
from dataclasses import dataclass
from datetime import date, datetime

_MONTH_NAMES = (
    "jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|"
    "aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
)
_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun",
           "jul", "aug", "sep", "oct", "nov", "dec"]
_DAY = r"(?P<day>\d{1,2})(?:st|nd|rd|th)?"
_MONTH = rf"(?P<month>{_MONTH_NAMES})\b\.?"
_YEAR = r"(?:,?\s+(?P<year>\d{4}))?"

_PATTERNS = [
    re.compile(r"\b(?P<year>\d{4})-(?P<month>\d{2})-(?P<day>\d{2})\b"),
    re.compile(r"\b(?P<day>\d{1,2})(?P<sep>[/-])(?P<month>\d{1,2})(?P=sep)(?P<year>\d{4})\b"),
    re.compile(rf"\b{_DAY}\s+(?:of\s+)?{_MONTH}{_YEAR}", re.IGNORECASE),
    re.compile(rf"\b{_MONTH}\s+{_DAY}\b{_YEAR}", re.IGNORECASE),
]


@dataclass(frozen=True)
class DateMatch:
    value: str  # YYYY-MM-DD
    start: int
    end: int


def _reference_date(email_date: str) -> date | None:
    try:
        return datetime.fromisoformat(email_date.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _resolve(match: re.Match[str], reference: date | None) -> str | None:
    month_text = match["month"]
    month = (int(month_text) if month_text.isdigit()
             else _MONTHS.index(month_text[:3].lower()) + 1)
    day = int(match["day"])
    try:
        if match["year"]:
            return date(int(match["year"]), month, day).isoformat()
        if reference is None:
            return None
        # No year written: the first such date on or after the email's date.
        found = date(reference.year, month, day)
        if found < reference:
            found = date(reference.year + 1, month, day)
        return found.isoformat()
    except ValueError:
        return None  # for example 30 February


def find_dates(text: str, email_date: str) -> list[DateMatch]:
    """All valid dates in the text, in order, without overlaps."""
    reference = _reference_date(email_date)
    found: list[DateMatch] = []
    for pattern in _PATTERNS:
        for match in pattern.finditer(text):
            if any(match.start() < f.end and f.start < match.end() for f in found):
                continue
            value = _resolve(match, reference)
            if value:
                end = match.end()
                if text[end - 1] == ".":
                    end -= 1
                found.append(DateMatch(value, match.start(), end))
    return sorted(found, key=lambda f: f.start)
