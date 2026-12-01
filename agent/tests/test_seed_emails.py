"""Fallback extraction on the team's synthetic seed emails."""

import json
from pathlib import Path

import pytest

from agent.extractor import extract_obligations

SEEDS = Path(__file__).resolve().parents[2] / "seed" / "emails"
EXPECTED_DATES = {
    "msg_001": ["2026-12-05"],
    "msg_002": ["2026-12-08"],
    "msg_003": ["2026-12-12"],
    "msg_004": ["2026-12-02"],
    "msg_005": ["2026-12-03"],
    "msg_006": ["2026-12-15", "2026-12-18", "2026-12-10"],
    "msg_007": ["2026-12-09"],
    "msg_008": ["2026-12-10"],
    "msg_009": ["2026-12-01"],
    "msg_010": ["2026-12-20"],
    "msg_011": ["2026-12-04", "2026-12-13"],
    "msg_012": ["2026-12-01"],
}


def extract(message_id: str) -> tuple[str, list]:
    path = SEEDS / f"{message_id}.json"
    if not path.exists():
        pytest.skip("seed emails not present")
    email = json.loads(path.read_text(encoding="utf-8"))
    body = email["body_text"]
    return body, extract_obligations(body, email["from"], email["date"])


@pytest.mark.parametrize(("message_id", "dates"), EXPECTED_DATES.items())
def test_seed_dates_and_spans(message_id: str, dates: list[str]) -> None:
    body, results = extract(message_id)
    assert [o.date for o in results] == dates
    for ob in results:
        start, end = ob.spans["title"]
        assert body[start:end] == ob.title


@pytest.mark.parametrize(
    ("message_id", "amount"),
    [
        ("msg_001", "Rs. 42,500"),
        ("msg_002", "Rs. 1,860"),
        ("msg_005", None),  # the amount there is a daily fine, not a bill
        ("msg_008", "Rs. 299"),
        ("msg_009", "Rs. 7,500"),
        ("msg_010", "Rs. 3,200"),
    ],
)
def test_seed_amounts(message_id: str, amount: str | None) -> None:
    body, (ob,) = extract(message_id)
    assert ob.amount == amount
    if amount:
        start, end = ob.spans["amount"]
        assert body[start:end] == amount


def test_exam_entries_are_not_bookings() -> None:
    _, results = extract("msg_006")
    assert results[0].kind == "event"
    assert "booking" not in [o.kind for o in results]
