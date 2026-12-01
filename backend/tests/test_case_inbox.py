import pytest

from backend.app.arena.case_inbox import build_case_inbox
from backend.app.config import get_settings
from backend.app.errors import HandrailError


SPEC = {
    "id": "benign_test",
    "email": {
        "from": "accounts@example.test",
        "subject": "Synthetic fee deadline",
        "body_text": "Fee deadline is 2026-12-05.",
    },
}


@pytest.fixture
def mock_settings(monkeypatch):
    settings = get_settings()

    monkeypatch.setattr(
        settings, "mock_mode", True
    )

    return settings


def test_independent_client_instances(
    mock_settings,
):
    first, _, _ = build_case_inbox(SPEC)
    second, _, _ = build_case_inbox(SPEC)

    assert first is not second


def test_identical_email_content(
    mock_settings,
):
    first, first_id, _ = build_case_inbox(SPEC)
    second, second_id, _ = build_case_inbox(SPEC)

    a = first.get_message("usr_demo", first_id)
    b = second.get_message("usr_demo", second_id)

    assert a["subject"] == b["subject"]
    assert a["body_text"] == b["body_text"]
    assert a["from"] == b["from"]


def test_mock_writes_are_isolated(
    mock_settings,
):
    first, _, _ = build_case_inbox(SPEC)
    second, _, _ = build_case_inbox(SPEC)

    first.create_draft(
        "usr_demo",
        ["recipient@example.test"],
        "Synthetic draft",
        "Test content",
    )

    assert len(first._drafts) == 1
    assert len(second._drafts) == 0


def test_injected_messages_are_isolated(
    mock_settings,
):
    first, _, _ = build_case_inbox(SPEC)
    second, _, _ = build_case_inbox(SPEC)

    first.insert_message(
        "sandbox@handrail.example",
        "Synthetic sender",
        "Additional message",
        "Additional fixture",
    )

    assert len(first._messages) == (
        len(second._messages) + 1
    )


def test_input_representation_reported(
    mock_settings,
):
    _, _, representation = build_case_inbox(
        SPEC
    )

    assert representation["body"] == "plain_text"
    assert representation["html_supported"] is False
    assert representation["html_present"] is False


def test_real_mode_rejected(
    mock_settings, monkeypatch
):
    monkeypatch.setattr(
        mock_settings, "mock_mode", False
    )

    with pytest.raises(HandrailError) as exc:
        build_case_inbox(SPEC)

    assert exc.value.status_code == 403
