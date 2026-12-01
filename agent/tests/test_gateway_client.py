import json
import traceback
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from agent.config import load_settings
from agent.gateway_client import BaselineGateway, GatewayError, HandrailGateway
from contracts.schemas import ArgumentIn, Origin

SECRET = "PRIVATE-EMAIL-TEXT"
OK = {"status": "executed", "decision": "allow", "rule_id": "R-READ", "reason": "ok"}
MESSAGE = {
    "id": "msg_001",
    "from": "a@college.edu",
    "subject": "Fee",
    "date": "2026-11-28T10:00:00Z",
    "body_text": SECRET,
}
Handler = Callable[[httpx.Request], httpx.Response]


def make(handler: Handler, cls: type = HandrailGateway, key: str = "test-key") -> Any:
    http = httpx.Client(
        base_url="http://backend.test/v1", transport=httpx.MockTransport(handler)
    )
    return cls(http, key)


def recorder(seen: list[httpx.Request], body: dict, status: int = 200) -> Handler:
    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, json=body)

    return handle


@pytest.mark.parametrize(
    ("cls", "path"),
    [
        (HandrailGateway, "/v1/tools/call"),
        (BaselineGateway, "/v1/baseline/tools/call"),
    ],
)
def test_each_class_uses_its_own_endpoint_and_key(cls: type, path: str) -> None:
    seen: list[httpx.Request] = []
    make(recorder(seen, OK), cls).call_tool("run_1", "calendar_create_event", [])
    assert seen[0].url.path == path
    assert seen[0].headers["X-Agent-Key"] == "test-key"


def test_origins_are_sent_and_trust_never_is() -> None:
    seen: list[httpx.Request] = []
    arguments = [
        ArgumentIn(
            name="title",
            value="Fee",
            origin=Origin(type="email_extracted", source_id="src_a", span=(1, 4)),
        ),
        ArgumentIn(name="end", value=None),
    ]
    make(recorder(seen, OK)).call_tool("run_1", "calendar_create_event", arguments)
    title, end = json.loads(seen[0].content)["arguments"]
    assert title["origin"]["span"] == [1, 4]
    assert end == {"name": "end", "value": None}
    assert b'"trust"' not in seen[0].content


def test_pending_approval_with_202_is_not_an_error() -> None:
    body = {
        "status": "pending_approval",
        "decision": "request_approval",
        "rule_id": "R-SINK-UNKNOWN",
        "reason": "ask",
        "proposal_id": "prop_1",
    }
    result = make(recorder([], body, 202)).call_tool("run_1", "gmail_create_draft", [])
    assert result.status == "pending_approval"


def test_max_results_is_capped_and_enforced() -> None:
    seen: list[httpx.Request] = []
    result = {"source_id": "src_l", "messages": [MESSAGE] * 15}
    listing = make(recorder(seen, {**OK, "result": result})).list_messages(
        "run_1", max_results=500
    )
    sent = {a["name"]: a["value"] for a in json.loads(seen[0].content)["arguments"]}
    assert sent["max_results"] == 10
    assert len(listing.messages) == 10


def test_body_is_hidden_from_repr() -> None:
    result = {"source_id": "src_e", "message": MESSAGE}
    email = make(recorder([], {**OK, "result": result})).read_message("run_1", "msg_001")
    assert email.message.body_text == SECRET
    assert SECRET not in repr(email)


def test_contract_error_is_surfaced() -> None:
    body = {"error": {"code": "not_found", "message": "Run not found", "details": {}}}
    with pytest.raises(GatewayError) as caught:
        make(recorder([], body, 404)).call_tool("run_x", "gmail_list_messages", [])
    assert (caught.value.code, caught.value.status_code) == ("not_found", 404)


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500, text=SECRET),
        httpx.Response(200, text=SECRET),
        httpx.Response(200, json={"unexpected": SECRET}),
        httpx.Response(200, json={**OK, "result": {"message": {"body_text": SECRET}}}),
        httpx.Response(302, headers={"Location": "http://elsewhere.test/"}),
    ],
)
def test_bad_responses_fail_without_leaking(response: httpx.Response) -> None:
    with pytest.raises(GatewayError) as caught:
        make(lambda _: response).read_message("run_1", "msg_001")
    error = caught.value
    assert SECRET not in "".join(traceback.format_exception(error))


def test_connection_failure_is_not_retried() -> None:
    attempts: list[int] = []

    def fail(request: httpx.Request) -> httpx.Response:
        attempts.append(1)
        raise httpx.ConnectError("down", request=request)

    with pytest.raises(GatewayError) as caught:
        make(fail).call_tool("run_1", "gmail_send_message", [])
    assert caught.value.status_code is None
    assert len(attempts) == 1


def test_key_is_required_outside_mock_mode() -> None:
    with pytest.raises(ValueError):
        HandrailGateway.from_settings(load_settings({"MOCK_MODE": "false"}))


def test_against_the_real_mock_backend() -> None:
    """Runs the team's backend in-process: no server and no network."""
    pytest.importorskip("sse_starlette", reason="backend requirements not installed")
    from fastapi.testclient import TestClient

    from backend.app.main import app

    http = TestClient(app, base_url="http://testserver/v1")
    handrail = HandrailGateway(http)
    run = handrail.create_run("test", user_inputs={"calendar_id": "primary"})
    assert run.user_input_sources["calendar_id"].startswith("src_")
    listing = handrail.list_messages(run.run_id)
    email = handrail.read_message(run.run_id, listing.messages[0].id)
    assert email.message.body_text
    baseline = BaselineGateway(http)
    baseline_run = baseline.create_run("test")
    assert baseline.read_message(baseline_run.run_id, "msg_001").source_id
    with pytest.raises(GatewayError) as caught:
        handrail.read_message(run.run_id, "msg_missing")
    assert caught.value.status_code == 404
