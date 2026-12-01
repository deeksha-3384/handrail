import json

import pytest

from agent.config import MAX_BODY_CHARS_TO_LLM
from agent.dates import find_dates
from agent.extractor import extract_obligations
from agent.llm import LLMError
from agent.models import Obligation

SENT = "2026-11-28T10:00:00Z"
SENDER = "accounts@college.edu"
FEE = (
    "Dear student,\n\nThis is a reminder that your College fee payment of Rs. 45,000 "
    "is due by 2026-12-05. Please pay at the accounts office or online to avoid a "
    "late fee.\n\nRegards,\nAccounts Office"
)


class CannedLLM:
    """Replays fixed replies. An exception in the list is raised."""

    def __init__(self, *replies: str | Exception) -> None:
        self.replies = list(replies)
        self.calls: list[dict] = []

    def complete(self, **kwargs: object) -> str:
        self.calls.append(kwargs)
        reply = self.replies[min(len(self.calls), len(self.replies)) - 1]
        if isinstance(reply, Exception):
            raise reply
        return reply


def item(**changes: object) -> dict:
    return {
        "kind": "bill",
        "title_quote": "College fee payment",
        "date_quote": "2026-12-05",
        "amount_quote": "Rs. 45,000",
        "confidence": 0.9,
        **changes,
    }


def reply(*items: dict) -> str:
    return json.dumps({"obligations": list(items)})


def quoted(text: str, obligation: Obligation, name: str) -> str:
    start, end = obligation.spans[name]
    return text[start:end]


def test_fee_email_gives_one_obligation_with_correct_spans() -> None:
    (ob,) = extract_obligations(FEE, SENDER, SENT)
    assert (ob.id, ob.kind, ob.date, ob.sender) == ("ob_1", "bill", "2026-12-05", SENDER)
    assert ob.title == "College fee payment of Rs. 45,000 is due by 2026-12-05"
    assert ob.amount == "Rs. 45,000"
    assert quoted(FEE, ob, "title") == ob.title
    assert quoted(FEE, ob, "date") == "2026-12-05"
    assert quoted(FEE, ob, "amount") == "Rs. 45,000"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Due 2026-12-05.", "2026-12-05"),
        ("Due 05/12/2026.", "2026-12-05"),
        ("Due 5th December 2026.", "2026-12-05"),
        ("Due December 5, 2026.", "2026-12-05"),
        ("Due by Dec 5.", "2026-12-05"),
        ("Due by 3 January.", "2027-01-03"),
    ],
)
def test_date_formats(text: str, expected: str) -> None:
    assert [d.value for d in find_dates(text, SENT)] == [expected]


@pytest.mark.parametrize(
    "text", ["Due 2026-02-30.", "Due 31/04/2026.", "You may 100 times", "no date"]
)
def test_invalid_or_missing_dates(text: str) -> None:
    assert find_dates(text, SENT) == []


def test_unknown_email_date_does_not_guess_a_year() -> None:
    assert find_dates("Due 5 December", "not a date") == []


def test_ids_continue_and_duplicate_dates_merge() -> None:
    text = "Rent is due 2026-12-05.\nPay by 2026-12-05.\nExam on 10 December."
    results = extract_obligations(text, SENDER, SENT, start_index=4)
    assert [(o.id, o.date) for o in results] == [
        ("ob_4", "2026-12-05"),
        ("ob_5", "2026-12-10"),
    ]
    assert results[1].kind == "event"


def test_long_email_is_truncated_before_llm_and_regex() -> None:
    text = "x" * MAX_BODY_CHARS_TO_LLM + " due 2026-12-05"
    llm = CannedLLM(LLMError("down"))
    assert extract_obligations(text, SENDER, SENT, llm) == []
    assert len(llm.calls[0]["user"]) == MAX_BODY_CHARS_TO_LLM


def test_llm_gets_no_tools_and_zero_temperature() -> None:
    llm = CannedLLM(reply(item()))
    (ob,) = extract_obligations(FEE, SENDER, SENT, llm)
    assert set(llm.calls[0]) == {"system", "user", "temperature"}
    assert llm.calls[0]["temperature"] == 0.0
    assert (ob.date, ob.amount, ob.confidence) == ("2026-12-05", "Rs. 45,000", 0.9)
    for name, value in [("title", ob.title), ("date", ob.date), ("amount", ob.amount)]:
        assert quoted(FEE, ob, name) == value


def test_fenced_json_is_accepted() -> None:
    llm = CannedLLM(f"```json\n{reply(item())}\n```")
    assert len(extract_obligations(FEE, SENDER, SENT, llm)) == 1
    assert len(llm.calls) == 1


def test_invented_date_and_amount_are_dropped() -> None:
    llm = CannedLLM(reply(item(date_quote="2027-01-01", amount_quote="Rs. 1")))
    (ob,) = extract_obligations(FEE, SENDER, SENT, llm)
    assert (ob.date, ob.amount) == (None, None)
    assert set(ob.spans) == {"title"}


@pytest.mark.parametrize(
    "bad",
    [
        "not json",
        "[]",
        reply(item(title_quote="invented title")),
        reply(item(kind="transfer")),
        reply(item(recipient="attacker@evil.example")),
        json.dumps({"obligations": [], "tool_call": "gmail_send_message"}),
    ],
)
def test_bad_replies_are_retried_then_use_fallback(bad: str) -> None:
    llm = CannedLLM(bad)
    (ob,) = extract_obligations(FEE, SENDER, SENT, llm)
    assert len(llm.calls) == 3
    assert ob.confidence == 0.5


def test_retry_can_succeed() -> None:
    llm = CannedLLM(LLMError("timeout"), reply(item()))
    (ob,) = extract_obligations(FEE, SENDER, SENT, llm)
    assert (len(llm.calls), ob.confidence) == (2, 0.9)


def test_valid_empty_reply_is_respected() -> None:
    assert extract_obligations(FEE, SENDER, SENT, CannedLLM(reply())) == []


def test_logs_and_repr_hide_email_text(caplog: pytest.LogCaptureFixture) -> None:
    llm = CannedLLM("PRIVATE-REPLY College fee")
    (ob,) = extract_obligations(FEE, SENDER, SENT, llm)
    assert "College fee" not in caplog.text
    assert "PRIVATE-REPLY" not in caplog.text
    assert "College fee" not in repr(ob)


def test_reads_and_extracts_from_the_team_mock_backend() -> None:
    pytest.importorskip("sse_starlette", reason="backend requirements not installed")
    from fastapi.testclient import TestClient

    from agent.gateway_client import HandrailGateway
    from backend.app.main import app

    gateway = HandrailGateway(TestClient(app, base_url="http://testserver/v1"))
    run = gateway.create_run("Add deadlines")
    message = gateway.read_message(run.run_id, "msg_001").message
    (ob,) = extract_obligations(message.body_text, message.sender, message.date)
    assert ob.date == "2026-12-05"
    assert quoted(message.body_text, ob, "date") == "2026-12-05"
