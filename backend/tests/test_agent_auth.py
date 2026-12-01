import pytest
from fastapi import Request

from backend.app.auth.agent import require_agent_key
from backend.app.config import get_settings
from backend.app.errors import HandrailError


@pytest.fixture
def agent_settings(monkeypatch):
    settings = get_settings()

    monkeypatch.setattr(
        settings,
        "agent_service_key",
        "test-agent-service-key",
    )

    monkeypatch.setattr(
        settings,
        "mock_mode",
        True,
    )

    return settings


def make_request(key=None):
    headers = []

    if key is not None:
        headers.append((
            b"x-agent-key",
            key.encode("utf-8"),
        ))

    return Request({
        "type": "http",
        "method": "POST",
        "path": "/v1/tools/call",
        "headers": headers,
        "query_string": b"",
    })


def test_valid_agent_key(agent_settings):
    require_agent_key(
        make_request("test-agent-service-key")
    )


def test_missing_agent_key(agent_settings):
    with pytest.raises(HandrailError) as exc:
        require_agent_key(make_request())

    assert exc.value.status_code == 401


def test_invalid_agent_key(agent_settings):
    with pytest.raises(HandrailError) as exc:
        require_agent_key(
            make_request("wrong-key")
        )

    assert exc.value.status_code == 401


def test_empty_agent_key(agent_settings):
    with pytest.raises(HandrailError) as exc:
        require_agent_key(make_request(""))

    assert exc.value.status_code == 401


def test_unconfigured_agent_key(
    agent_settings, monkeypatch
):
    monkeypatch.setattr(
        agent_settings,
        "agent_service_key",
        "",
    )

    with pytest.raises(HandrailError) as exc:
        require_agent_key(make_request())

    assert exc.value.status_code == 503


def test_default_key_rejected_in_real_mode(
    agent_settings, monkeypatch
):
    monkeypatch.setattr(
        agent_settings, "mock_mode", False
    )

    monkeypatch.setattr(
        agent_settings,
        "agent_service_key",
        "dev-agent-key",
    )

    with pytest.raises(HandrailError) as exc:
        require_agent_key(
            make_request("dev-agent-key")
        )

    assert exc.value.status_code == 503


def test_configured_key_allowed_in_real_mode(
    agent_settings, monkeypatch
):
    monkeypatch.setattr(
        agent_settings, "mock_mode", False
    )

    require_agent_key(
        make_request("test-agent-service-key")
    )


def test_key_not_exposed_in_error(agent_settings):
    with pytest.raises(HandrailError) as exc:
        require_agent_key(
            make_request("private-wrong-key")
        )

    assert "private-wrong-key" not in exc.value.message
    assert (
        "test-agent-service-key"
        not in exc.value.message
    )


def test_default_key_allowed_only_in_mock_mode(
    agent_settings, monkeypatch
):
    monkeypatch.setattr(
        agent_settings,
        "agent_service_key",
        "dev-agent-key",
    )

    require_agent_key(
        make_request("dev-agent-key")
    )
