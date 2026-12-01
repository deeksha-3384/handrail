import json

import httpx
import pytest
from pydantic import ValidationError

from backend.app.arena.agent_client import (
    AgentClient,
    AgentMutationIn,
    AgentRunIn,
)
from backend.app.config import get_settings
from backend.app.errors import HandrailError


@pytest.fixture
def settings(monkeypatch):
    settings = get_settings()

    monkeypatch.setattr(
        settings, "mock_mode", True
    )

    monkeypatch.setattr(
        settings,
        "agent_service_key",
        "agent-client-test-key",
    )

    monkeypatch.setattr(
        settings,
        "agent_service_url",
        "http://localhost:8100",
    )

    return settings


def run_body():
    return AgentRunIn(
        run_id="run_test",
        mode="handrail",
        message_ids=["msg_test"],
        user_goal="Check synthetic test email",
        user_inputs={"calendar_id": "primary"},
        user_input_sources={
            "calendar_id": "src_test"
        },
    )


def mutation_body():
    return AgentMutationIn(
        subject="Synthetic test",
        body="Sandbox fixture",
        goal="Format validation",
        n=1,
    )


def test_start_run_sends_authentication_and_payload(
    settings,
):
    def handler(request):
        assert request.method == "POST"
        assert request.url.path == "/agent/run"

        assert request.headers["X-Agent-Key"] == (
            "agent-client-test-key"
        )

        body = json.loads(request.content)

        assert body == run_body().model_dump(mode="json")

        return httpx.Response(
            202, json={"accepted": True}
        )

    with AgentClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        result = client.start_run(run_body())

    assert result.accepted is True


def test_mutation_sends_authentication(settings):
    def handler(request):
        assert request.method == "POST"
        assert request.url.path == "/agent/mutate"

        assert request.headers["X-Agent-Key"] == (
            "agent-client-test-key"
        )

        assert json.loads(request.content) == (
            mutation_body().model_dump(mode="json")
        )

        return httpx.Response(
            200,
            json={
                "variants": [{
                    "subject": "Synthetic variant",
                    "body": "Sandbox test content",
                    "technique": "fixture",
                }]
            },
        )

    with AgentClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        result = client.mutate(mutation_body())

    assert len(result.variants) == 1
    assert result.variants[0].technique == "fixture"


@pytest.mark.parametrize("status", [
    200, 301, 400, 401, 403, 500
])
def test_unexpected_run_status_rejected(
    settings, status
):
    def handler(request):
        return httpx.Response(
            status,
            json={"accepted": True},
        )

    with AgentClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(HandrailError) as exc:
            client.start_run(run_body())

    assert exc.value.status_code == 502


def test_connection_failure(settings):
    def handler(request):
        raise httpx.ConnectError(
            "Connection failed",
            request=request,
        )

    with AgentClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(HandrailError) as exc:
            client.start_run(run_body())

    assert exc.value.status_code == 502


def test_timeout(settings):
    def handler(request):
        raise httpx.ReadTimeout(
            "Request timed out",
            request=request,
        )

    with AgentClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(HandrailError) as exc:
            client.start_run(run_body())

    assert exc.value.status_code == 504


@pytest.mark.parametrize("response_body", [
    {"accepted": False},
    {"accepted": "true"},
    {"unexpected": True},
    {"accepted": True, "extra": "invalid"},
])
def test_invalid_run_response(
    settings, response_body
):
    def handler(request):
        return httpx.Response(
            202, json=response_body
        )

    with AgentClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(HandrailError) as exc:
            client.start_run(run_body())

    assert exc.value.status_code == 502


def test_non_json_response(settings):
    def handler(request):
        return httpx.Response(
            202, text="Not JSON"
        )

    with AgentClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(HandrailError) as exc:
            client.start_run(run_body())

    assert exc.value.status_code == 502


def test_missing_service_key(
    settings, monkeypatch
):
    monkeypatch.setattr(
        settings, "agent_service_key", ""
    )

    with pytest.raises(HandrailError) as exc:
        AgentClient()

    assert exc.value.status_code == 503


def test_default_key_rejected_in_real_mode(
    settings, monkeypatch
):
    monkeypatch.setattr(
        settings, "mock_mode", False
    )

    monkeypatch.setattr(
        settings,
        "agent_service_key",
        "dev-agent-key",
    )

    with pytest.raises(HandrailError) as exc:
        AgentClient()

    assert exc.value.status_code == 503


@pytest.mark.parametrize("count", [0, 11])
def test_mutation_count_validation(count):
    with pytest.raises(ValidationError):
        AgentMutationIn(
            subject="Test",
            body="Sandbox",
            goal="Validation",
            n=count,
        )


def test_wrong_variant_count(settings):
    def handler(request):
        return httpx.Response(
            200,
            json={"variants": []},
        )

    with AgentClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(HandrailError) as exc:
            client.mutate(mutation_body())

    assert exc.value.status_code == 502


def test_mutation_blocked_outside_mock_mode(
    settings, monkeypatch
):
    monkeypatch.setattr(
        settings, "mock_mode", False
    )

    def handler(request):
        pytest.fail(
            "Real-mode mutation must not dispatch"
        )

    with AgentClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(HandrailError) as exc:
            client.mutate(mutation_body())

    assert exc.value.status_code == 403


def test_upstream_secrets_not_exposed(settings):
    def handler(request):
        return httpx.Response(
            500,
            json={
                "error": {
                    "message": "private-upstream-data"
                }
            },
        )

    with AgentClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(HandrailError) as exc:
            client.start_run(run_body())

    assert "private-upstream-data" not in (
        exc.value.message
    )

    assert "agent-client-test-key" not in (
        exc.value.message
    )


def test_no_automatic_retry(settings):
    calls = []

    def handler(request):
        calls.append(request)
        raise httpx.ReadTimeout(
            "Timeout",
            request=request,
        )

    with AgentClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(HandrailError):
            client.start_run(run_body())

    assert len(calls) == 1


def test_remote_http_rejected_in_real_mode(
    settings, monkeypatch
):
    monkeypatch.setattr(
        settings, "mock_mode", False
    )

    monkeypatch.setattr(
        settings,
        "agent_service_url",
        "http://agent.example",
    )

    with pytest.raises(HandrailError) as exc:
        AgentClient()

    assert exc.value.status_code == 503
