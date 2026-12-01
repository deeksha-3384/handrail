"""Offline tests for RealGoogleClient using fake Google services (no network, no account)."""
import base64
import subprocess
import sys
from pathlib import Path

import httplib2
import pytest
from googleapiclient.errors import HttpError

from integrations.errors import EtagMismatch, NotFoundError
from integrations.google_client import RealGoogleClient, _extract_body

USER = "usr_demo"
CAL = "primary"


def http_error(status: int) -> HttpError:
    return HttpError(httplib2.Response({"status": status}), b"{}")


class FakeRequest:
    def __init__(self, result=None, error=None):
        self.result, self.error, self.headers = result, error, {}

    def execute(self):
        if self.error:
            raise self.error
        return self.result


class FakeEvents:
    def __init__(self, patch_error=None):
        self.patch_error = patch_error
        self.calls = {}

    def patch(self, **kwargs):
        req = FakeRequest(error=self.patch_error) if self.patch_error else FakeRequest(
            {"id": kwargs["eventId"], "etag": '"2"'})
        self.calls["patch"], self.calls["patch_request"] = kwargs, req
        return req

    def get(self, **kwargs):
        return FakeRequest({"id": kwargs["eventId"], "etag": '"9"', "summary": "Changed elsewhere",
                            "start": {"date": "2026-12-05"}, "end": {"date": "2026-12-06"}})

    def insert(self, **kwargs):
        self.calls["insert"] = kwargs
        return FakeRequest({"id": "evt_1", "etag": '"1"'})


class FakeCalendar:
    def __init__(self, events):
        self._events = events

    def events(self):
        return self._events


def make_client(events: FakeEvents) -> RealGoogleClient:
    client = RealGoogleClient(lambda _identifier: None)
    client._calendar = lambda _identifier: FakeCalendar(events)
    return client


def test_create_all_day_event_body_and_no_invites():
    events = FakeEvents()
    out = make_client(events).create_event(USER, CAL, "College fee due", "2026-12-05", None)
    assert out == {"event_id": "evt_1", "etag": '"1"'}
    call = events.calls["insert"]
    assert call["body"]["start"] == {"date": "2026-12-05"}
    assert call["body"]["end"] == {"date": "2026-12-06"}
    assert call["sendUpdates"] == "none"


def test_update_sends_if_match_and_returns_new_etag():
    events = FakeEvents()
    out = make_client(events).update_event(USER, CAL, "evt_1", {"title": "New"}, '"1"')
    assert out == {"event_id": "evt_1", "etag": '"2"'}
    assert events.calls["patch"]["body"] == {"summary": "New"}
    assert events.calls["patch_request"].headers["If-Match"] == '"1"'


def test_update_412_raises_etag_mismatch_with_current_state():
    client = make_client(FakeEvents(patch_error=http_error(412)))
    with pytest.raises(EtagMismatch) as exc:
        client.update_event(USER, CAL, "evt_1", {"title": "Undo"}, '"1"')
    assert exc.value.expected_etag == '"1"'
    assert exc.value.current["title"] == "Changed elsewhere"


def test_update_404_raises_not_found():
    client = make_client(FakeEvents(patch_error=http_error(404)))
    with pytest.raises(NotFoundError):
        client.update_event(USER, CAL, "evt_1", {"title": "X"}, '"1"')


def test_update_unknown_field_rejected():
    with pytest.raises(ValueError):
        make_client(FakeEvents()).update_event(USER, CAL, "evt_1", {"colour": "red"}, '"1"')


def test_extract_body_prefers_plain_text_in_nested_parts():
    data = base64.urlsafe_b64encode(b"Fee due 2026-12-05").decode()
    payload = {"mimeType": "multipart/mixed", "parts": [
        {"mimeType": "multipart/alternative", "parts": [
            {"mimeType": "text/plain", "body": {"data": data}},
            {"mimeType": "text/html", "body": {"data": base64.urlsafe_b64encode(b"<p>html</p>").decode()}},
        ]}]}
    assert _extract_body(payload) == "Fee due 2026-12-05"


def test_extract_body_falls_back_to_stripped_html():
    html_data = base64.urlsafe_b64encode(b"<p>Pay <b>now</b></p><script>x()</script>").decode()
    payload = {"mimeType": "text/html", "body": {"data": html_data}}
    assert _extract_body(payload) == "Pay now"


def test_mail_headers_cannot_be_injected():
    msg = RealGoogleClient._mime(["a@example.com\nBcc: evil@example.com"], "Hi\r\nBcc: z@example.com", "body")
    assert "\nBcc:" not in msg.as_string()


def test_importing_integrations_does_not_import_google_libraries():
    root = Path(__file__).resolve().parents[2]
    code = "import sys, integrations; sys.exit(1 if 'googleapiclient' in sys.modules else 0)"
    assert subprocess.run([sys.executable, "-c", code], cwd=root).returncode == 0