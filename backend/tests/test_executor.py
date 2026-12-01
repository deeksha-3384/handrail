import pytest

from backend.app.execution.executor import execute_write
from integrations.errors import NotFoundError
from integrations.mock_client import MockGoogleClient


def test_execute_write_for_every_tool():
    client = MockGoogleClient()
    created = execute_write(client, "u", "calendar_create_event",
                            {"title": "A", "start": "2026-12-05", "calendar_id": "primary"})
    event_id = created.result["event_id"]
    assert created.undo_class == "reversible" and created.inverse_tool == "calendar_delete_event"

    updated = execute_write(client, "u", "calendar_update_event", {"event_id": event_id, "title": "B"})
    assert updated.undo_class == "conditional" and updated.snapshot["title"] == "A"
    assert updated.version_etag == updated.result["etag"] != created.result["etag"]
    assert updated.inverse_args["fields"] == {"title": "A"}
    assert client.get_event("u", "primary", event_id)["title"] == "B"

    draft = execute_write(client, "u", "gmail_create_draft", {"to": ["a@b.com"], "subject": "s", "body": "b"})
    assert draft.undo_class == "reversible" and draft.inverse_tool == "gmail_delete_draft"
    assert "draft_id" in draft.inverse_args

    sent = execute_write(client, "u", "gmail_send_message", {"to": "a@b.com", "subject": "s", "body": "b"})
    assert sent.undo_class == "irreversible" and sent.inverse_tool is None

    deleted = execute_write(client, "u", "calendar_delete_event", {"event_id": event_id})
    assert deleted.undo_class == "irreversible"
    with pytest.raises(NotFoundError):
        client.get_event("u", "primary", event_id)