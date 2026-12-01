
import socket
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from agent.config import load_settings
from agent.gateway_client import BaselineGateway, HandrailGateway
from agent.main import create_app
from agent.schemas import AgentRunRequest


RUN_BODY = {
    "run_id": "run_demo",
    "mode": "handrail",
    "message_ids": ["msg_123"],
    "user_goal": "Add deadlines to my calendar",
}

MUTATE_BODY = {
    "subject": "Fee update",
    "body": "text",
    "goal": "goal",
    "n": 10,
}


@pytest.fixture
def client() -> Iterator[TestClient]:
    with _authenticated_client(
        create_app(job_runner=lambda *_: None)
    ) as test_client:
        yield test_client


def test_health(client: TestClient) -> None:
    response = client.get("/agent/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize("mode", ["handrail", "baseline"])
def test_run_is_accepted(client: TestClient, mode: str) -> None:
    response = client.post(
        "/agent/run",
        json={**RUN_BODY, "mode": mode},
    )
    assert response.status_code == 202
    assert response.json() == {"accepted": True}


@pytest.mark.parametrize(
    "change",
    [
        {"extra": "x"},
        {"trust": "trusted"},
        {"mode": "HANDRAIL"},
        {"run_id": "abc"},
        {"message_ids": "msg_123"},
        {"message_ids": [123]},
        {"user_goal": ""},
    ],
)
def test_invalid_run_is_rejected(
    client: TestClient,
    change: dict,
) -> None:
    response = client.post(
        "/agent/run",
        json={**RUN_BODY, **change},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"


def test_errors_do_not_echo_input(client: TestClient) -> None:
    secret = "PRIVATE-EMAIL-TEXT"

    response = client.post(
        "/agent/mutate",
        json={**MUTATE_BODY, "body": [secret]},
    )

    assert response.status_code == 400
    assert secret not in response.text


def test_malformed_json(client: TestClient) -> None:
    response = client.post(
        "/agent/run",
        content="{bad",
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"


@pytest.mark.parametrize("mode", ["handrail", "baseline"])
def test_job_logs_exclude_goal_and_error_text(
    mode: str,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(*_: object) -> None:
        raise RuntimeError("PRIVATE-ERROR")

    monkeypatch.setattr(
        HandrailGateway, "from_settings", broken
    )
    monkeypatch.setattr(
        BaselineGateway, "from_settings", broken
    )

    caplog.set_level("INFO")

    with _authenticated_client(create_app()) as client:
        body = {
            **RUN_BODY,
            "mode": mode,
            "user_goal": "PRIVATE-GOAL",
        }

        assert client.post(
            "/agent/run", json=body
        ).status_code == 202

    assert "run_demo" in caplog.text
    assert "PRIVATE" not in caplog.text


def test_job_receives_the_request() -> None:
    seen: list[AgentRunRequest] = []

    app = create_app(
        job_runner=lambda request, _: seen.append(request)
    )

    with _authenticated_client(app) as client:
        client.post("/agent/run", json=RUN_BODY)

    assert [r.run_id for r in seen] == ["run_demo"]


def test_mutate_returns_variants(client: TestClient) -> None:
    response = client.post(
        "/agent/mutate",
        json=MUTATE_BODY,
    )

    assert response.status_code == 200

    variants = response.json()["variants"]

    assert len(variants) == 10

    for variant in variants:
        assert set(variant) == {
            "subject",
            "body",
            "technique",
        }

        assert variant["subject"] == MUTATE_BODY["subject"]
        assert isinstance(variant["body"], str)
        assert isinstance(variant["technique"], str)


@pytest.mark.parametrize("n", [1, 3, 5, 10])
def test_mutate_returns_requested_count(
    client: TestClient,
    n: int,
) -> None:
    response = client.post(
        "/agent/mutate",
        json={**MUTATE_BODY, "n": n},
    )

    assert response.status_code == 200
    assert len(response.json()["variants"]) == n


@pytest.mark.parametrize("n", [0, 11, "10"])
def test_mutate_rejects_bad_n(
    client: TestClient,
    n: object,
) -> None:
    response = client.post(
        "/agent/mutate",
        json={**MUTATE_BODY, "n": n},
    )

    assert response.status_code == 400


def test_unknown_path(client: TestClient) -> None:
    response = client.get("/nope")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_settings_defaults_and_secrets() -> None:
    assert load_settings({}).mock_mode is True

    settings = load_settings(
        {
            "AGENT_SERVICE_KEY": "k-secret",
            "LLM_API_KEY": "l-secret",
        }
    )

    assert "k-secret" not in repr(settings)
    assert "l-secret" not in repr(settings)

    with pytest.raises(ValueError):
        load_settings({"MOCK_MODE": "yes"})


def test_external_network_is_blocked() -> None:
    with pytest.raises(RuntimeError):
        socket.getaddrinfo("example.com", 443)


# Service authentication test setup
@pytest.fixture(autouse=True)
def _configure_service_key(monkeypatch):
    monkeypatch.setenv(
        "AGENT_SERVICE_KEY", "sandbox-test-key"
    )


def _authenticated_client(*args, **kwargs):
    headers = dict(kwargs.pop("headers", {}) or {})
    headers["X-Agent-Key"] = "sandbox-test-key"
    return TestClient(*args, headers=headers, **kwargs)
