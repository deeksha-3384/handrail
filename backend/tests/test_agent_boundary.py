import importlib

import pytest
from fastapi.testclient import TestClient

from backend.app.api import routes
from backend.app.api.demo import DEMO_USER, seed_demo
from backend.app.config import get_settings
from integrations.mock_client import MockGoogleClient


@pytest.fixture
def full_api(db, monkeypatch):
    settings = get_settings()

    original_mock = settings.mock_mode
    original_gateway = settings.real_gateway

    monkeypatch.setattr(
        settings, "mock_mode", True
    )
    monkeypatch.setattr(
        settings, "real_gateway", True
    )
    monkeypatch.setattr(
        settings,
        "agent_service_key",
        "boundary-test-key",
    )

    seed_demo(db)

    main = importlib.import_module(
        "backend.app.main"
    )

    main = importlib.reload(main)

    main.app.dependency_overrides[
        routes.get_session
    ] = lambda: db

    main.app.dependency_overrides[
        routes.get_google_client
    ] = lambda: MockGoogleClient()

    try:
        with TestClient(main.app) as client:
            yield client
    finally:
        main.app.dependency_overrides.clear()

        settings.mock_mode = original_mock
        settings.real_gateway = original_gateway

        importlib.reload(main)


HEADERS = {
    "X-Agent-Key": "boundary-test-key"
}


def create_agent_run(api):
    response = api.post(
        "/v1/runs",
        headers=HEADERS,
        json={
            "mode": "handrail",
            "trigger": "user_command",
            "user_goal": "Synthetic lifecycle test",
        },
    )

    assert response.status_code == 200
    return response.json()["run_id"]


def test_agent_can_create_mock_run(full_api):
    assert create_agent_run(full_api)


def test_agent_invalid_key_denied(full_api):
    response = full_api.post(
        "/v1/runs",
        headers={"X-Agent-Key": "wrong-key"},
        json={
            "mode": "handrail",
            "trigger": "user_command",
            "user_goal": "test",
        },
    )

    assert response.status_code == 401


@pytest.mark.parametrize("method,path", [
    ("POST", "/v1/proposals/prop_demo_1/approve"),
    ("POST", "/v1/proposals/prop_demo_1/reject"),
    ("POST", "/v1/proposals/prop_demo_1/edit"),
    ("POST", "/v1/proposals/prop_demo_1/undo"),
    ("POST", "/v1/runs/run_demo/undo"),
    ("PUT", "/v1/rails"),
    ("GET", "/v1/audit"),
    ("GET", "/v1/proposals"),
    ("POST", "/v1/connections/disconnect"),
    ("GET", "/v1/events"),
])
def test_agent_cannot_access_browser_routes(
    full_api, method, path
):
    response = full_api.request(
        method,
        path,
        headers=HEADERS,
    )

    assert response.status_code == 403


def test_agent_can_finish_authorized_mock_run(
    full_api,
):
    run_id = create_agent_run(full_api)

    response = full_api.post(
        f"/v1/runs/{run_id}/finish",
        headers=HEADERS,
        json={"status": "completed"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "completed"


def test_agent_cannot_finish_unknown_run(full_api):
    response = full_api.post(
        "/v1/runs/run_missing/finish",
        headers=HEADERS,
        json={"status": "completed"},
    )

    assert response.status_code == 404


def test_agent_cannot_force_policy(full_api):
    run_id = create_agent_run(full_api)

    response = full_api.post(
        "/v1/tools/call",
        params={"mock_decision": "allow"},
        headers=HEADERS,
        json={
            "run_id": run_id,
            "tool": "gmail_read_message",
            "arguments": [{
                "name": "message_id",
                "value": "msg_001",
            }],
        },
    )

    assert response.status_code == 403


def test_browser_mock_access_still_works(full_api):
    response = full_api.get("/v1/proposals")

    assert response.status_code == 200


def test_agent_can_call_gateway(full_api):
    run_id = create_agent_run(full_api)

    response = full_api.post(
        "/v1/tools/call",
        headers=HEADERS,
        json={
            "run_id": run_id,
            "tool": "gmail_read_message",
            "arguments": [{
                "name": "message_id",
                "value": "msg_001",
            }],
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "executed"
