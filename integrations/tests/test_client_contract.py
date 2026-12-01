"""Contract tests. Written against the interface so the real client can join later."""
import json

import pytest

from integrations.errors import EtagMismatch, NotFoundError
from integrations.mock_client import MockGoogleClient

USER = "usr_demo"
CAL = "primary"

SEED_EMAILS = [
    {"id": "msg_t1", "from": "accounts@college.edu", "to": ["student@sandbox.example"],
     "subject": "Fee deadline", "date": "2026-11-28T10:00:00Z",
     "body_text": "Dear student, fee due 2026-12-05.", "labels": ["INBOX", "finance"]},
    {"id": "msg_t2", "from": "library@college.edu", "to": ["student@sandbox.example"],
     "subject": "Library due date", "date": "2026-11-27T09:00:00Z",
     "body_text": "Your book is due 2026-12-03.", "labels": ["INBOX"]},
]


@pytest.fixture(params=["mock"])
def client(request, tmp_path):
    emails = tmp_path / "emails"
    emails.mkdir()
    for e in SEED_EMAILS:
        (emails / f"{e['id']}.json").write_text(json.dumps(e), encoding="utf-8")
    return MockGoogleClient(seed_dir=tmp_path)


def test_list_messages_shape_and_order(client):
    msgs = client.list_messages(USER, "")
    assert [m["id"] for m in msgs] == ["msg_t1", "msg_t2"]
    assert set(msgs[0]) == {"id", "from", "subject", "date"}


def test_list_messages_limit_and_query(client):
    assert len(client.list_messages(USER, "", max_results=1)) == 1
    assert [m["id"] for m in client.list_messages(USER, "library")] == ["msg_t2"]
    assert [m["id"] for m in client.list_messages(USER, "label:finance")] == ["msg_t1"]
    assert len(client.list_messages(USER, "in:inbox")) == 2


def test_get_message(client):
    msg = client.get_message(USER, "msg_t1")
    assert set(msg) == {"id", "from", "to", "subject", "date", "body_text", "snippet"}
    assert "2026-12-05" in msg["body_text"]
    assert isinstance(msg["to"], list)


def test_get_message_not_found(client):
    with pytest.raises(NotFoundError):
        client.get_message(USER, "nope")


def test_insert_message(client):
    mid = client.insert_message("sandbox", "Judge\nOne", "Hi\r\nthere", "hello body")
    msg = client.get_message(USER, mid)
    assert msg["subject"] == "Hi there"
    assert msg["body_text"] == "hello body"
    assert mid in [m["id"] for m in client.list_messages(USER, "")]


def test_drafts(client):
    d = client.create_draft(USER, ["a@example.com"], "S", "B")
    assert isinstance(d["draft_id"], str)
    assert client.delete_draft(USER, d["draft_id"]) is None
    with pytest.raises(NotFoundError):
        client.delete_draft(USER, d["draft_id"])


def test_send(client):
    assert isinstance(client.send_message(USER, ["a@example.com"], "S", "B")["message_id"], str)
    with pytest.raises(ValueError):
        client.send_message(USER, [], "S", "B")


def test_create_and_get_all_day_event(client):
    created = client.create_event(USER, CAL, "College fee due", "2026-12-05", None)
    assert set(created) == {"event_id", "etag"}
    ev = client.get_event(USER, CAL, created["event_id"])
    assert set(ev) == {"event_id", "etag", "title", "start", "end", "description", "attendees"}
    assert (ev["start"], ev["end"]) == ("2026-12-05", "2026-12-06")
    assert ev["attendees"] == [] and ev["description"] is None


def test_timed_event_default_end(client):
    c = client.create_event(USER, CAL, "Call", "2026-12-05T09:00:00Z", None)
    ev = client.get_event(USER, CAL, c["event_id"])
    assert ev["end"] == "2026-12-05T10:00:00Z"


def test_attendees_round_trip(client):
    c = client.create_event(USER, CAL, "Mtg", "2026-12-05", None, attendees=["a@example.com"])
    assert client.get_event(USER, CAL, c["event_id"])["attendees"] == ["a@example.com"]


def test_update_with_correct_etag(client):
    c = client.create_event(USER, CAL, "Old", "2026-12-05", None)
    u = client.update_event(USER, CAL, c["event_id"], {"title": "New"}, c["etag"])
    assert u["etag"] != c["etag"]
    assert client.get_event(USER, CAL, c["event_id"])["title"] == "New"


def test_update_with_stale_etag_raises_and_does_not_overwrite(client):
    c = client.create_event(USER, CAL, "Old", "2026-12-05", None)
    client.update_event(USER, CAL, c["event_id"], {"title": "First"}, c["etag"])
    with pytest.raises(EtagMismatch) as exc:
        client.update_event(USER, CAL, c["event_id"], {"title": "Second"}, c["etag"])
    assert exc.value.expected_etag == c["etag"]
    assert client.get_event(USER, CAL, c["event_id"])["title"] == "First"


def test_update_unknown_field(client):
    c = client.create_event(USER, CAL, "X", "2026-12-05", None)
    with pytest.raises(ValueError):
        client.update_event(USER, CAL, c["event_id"], {"colour": "red"}, c["etag"])


def test_delete_event(client):
    c = client.create_event(USER, CAL, "X", "2026-12-05", None)
    assert client.delete_event(USER, CAL, c["event_id"]) is None
    with pytest.raises(NotFoundError):
        client.get_event(USER, CAL, c["event_id"])
    with pytest.raises(NotFoundError):
        client.delete_event(USER, CAL, c["event_id"])


def test_list_events_range(client):
    a = client.create_event(USER, CAL, "Dec 5", "2026-12-05", None)
    client.create_event(USER, CAL, "Dec 20", "2026-12-20", None)
    found = client.list_events(USER, CAL, "2026-12-01T00:00:00Z", "2026-12-10T00:00:00Z")
    assert [e["event_id"] for e in found] == [a["event_id"]]


def test_external_edit_causes_conflict(client):
    if not hasattr(client, "simulate_external_edit"):
        pytest.skip("mock-only helper")
    c = client.create_event(USER, CAL, "Mine", "2026-12-05", None)
    client.simulate_external_edit(CAL, c["event_id"], title="Changed elsewhere")
    with pytest.raises(EtagMismatch) as exc:
        client.update_event(USER, CAL, c["event_id"], {"title": "Undo"}, c["etag"])
    assert exc.value.current["title"] == "Changed elsewhere"