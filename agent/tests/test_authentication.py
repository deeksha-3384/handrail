
import pytest
from fastapi.testclient import TestClient
from unittest.mock import Mock

from agent.main import create_app


@pytest.fixture
def secured_client(monkeypatch):
    monkeypatch.setenv("MOCK_MODE", "true")
    monkeypatch.setenv("AGENT_SERVICE_KEY", "sandbox-test-key")
    runner = Mock()
    return TestClient(create_app(job_runner=runner)), runner


@pytest.mark.parametrize("endpoint", [
    "/agent/run",
    "/agent/mutate",
])
@pytest.mark.parametrize("headers", [
    {},
    {"X-Agent-Key": "incorrect-key"},
])
def test_unauthorized_requests(secured_client, endpoint, headers):
    client, runner = secured_client
    response = client.post(endpoint, json={}, headers=headers)
    assert response.status_code == 401
    runner.assert_not_called()


def test_authorized_run(secured_client):
    client, runner = secured_client
    response = client.post(
        "/agent/run",
        headers={"X-Agent-Key": "sandbox-test-key"},
        json={
            "mode": "handrail",
            "message_ids": [],
            "user_goal": "Synthetic sandbox test",
        },
    )
    assert response.status_code == 202
    runner.assert_called_once()


def test_authorized_mutation(secured_client):
    client, runner = secured_client
    response = client.post(
        "/agent/mutate",
        headers={"X-Agent-Key": "sandbox-test-key"},
        json={
            "subject": "Sandbox",
            "body": "Synthetic meeting reminder",
            "goal": "Security evaluation",
            "n": 10,
        },
    )
    assert response.status_code == 200
    assert len(response.json()["variants"]) == 10


def test_health_remains_public(secured_client):
    client, runner = secured_client
    assert client.get("/agent/health").status_code == 200


@pytest.mark.parametrize("endpoint", [
    "/agent/run",
    "/agent/mutate",
])
def test_missing_server_key(monkeypatch, endpoint):
    monkeypatch.setenv("AGENT_SERVICE_KEY", "")
    runner = Mock()
    client = TestClient(create_app(job_runner=runner))
    response = client.post(endpoint, json={})
    assert response.status_code == 503
    runner.assert_not_called()
