import pytest

from fastapi import Request

from backend.app.api import routes
from backend.app.auth.agent_permissions import (
    agent_user,
    authorize_agent_run,
    require_authorized_run,
)
from backend.app.config import get_settings
from backend.app.db import models as m
from backend.app.errors import HandrailError


@pytest.fixture
def permission_db(db, monkeypatch):
    settings = get_settings()

    monkeypatch.setattr(
        settings, "mock_mode", False
    )
    monkeypatch.setattr(
        settings,
        "agent_service_key",
        "test-service-key",
    )
    monkeypatch.setattr(
        settings,
        "sandbox_user_email",
        "sandbox@example.com",
    )

    db.add_all([
        m.User(
            id="usr_sandbox",
            email="sandbox@example.com",
        ),
        m.User(
            id="usr_other",
            email="other@example.com",
        ),
    ])
    db.commit()

    db.add(m.Connection(
        id="conn_sandbox",
        user_id="usr_sandbox",
        app="google",
        scopes=[],
        encrypted_token="test-ciphertext",
    ))

    for run_id, owner in [
        ("run_sandbox", "usr_sandbox"),
        ("run_other", "usr_other"),
    ]:
        db.add(m.Run(
            id=run_id,
            user_id=owner,
            mode="handrail",
            trigger="user_command",
            user_goal="test",
            status="running",
        ))

    db.commit()

    return db


def request_with_key(key="test-service-key"):
    return Request({
        "type": "http",
        "method": "POST",
        "path": "/v1/tools/call",
        "headers": [
            (b"x-agent-key", key.encode("utf-8")),
        ],
        "query_string": b"",
    })


def test_agent_resolves_sandbox_user(permission_db):
    assert agent_user(permission_db) == "usr_sandbox"


def test_agent_key_rejected_for_browser_operation(
    permission_db,
):
    with pytest.raises(HandrailError) as exc:
        routes.current_user(
            request_with_key(), permission_db
        )

    assert exc.value.status_code == 403


def test_agent_gateway_identity(permission_db):
    assert routes.gateway_user(
        request_with_key(), permission_db
    ) == "usr_sandbox"


def test_wrong_key_rejected(permission_db):
    with pytest.raises(HandrailError) as exc:
        routes.gateway_user(
            request_with_key("wrong-key"),
            permission_db,
        )

    assert exc.value.status_code == 401


def test_agent_cannot_create_real_run(permission_db):
    with pytest.raises(HandrailError) as exc:
        routes.run_creator(
            request_with_key(), permission_db
        )

    assert exc.value.status_code == 403


def test_ungranted_run_rejected(permission_db):
    with pytest.raises(HandrailError) as exc:
        require_authorized_run(
            permission_db,
            "usr_sandbox",
            "run_sandbox",
        )

    assert exc.value.status_code == 403


def test_authorized_run_allowed(permission_db):
    authorize_agent_run(
        permission_db,
        "usr_sandbox",
        "run_sandbox",
    )

    run = require_authorized_run(
        permission_db,
        "usr_sandbox",
        "run_sandbox",
    )

    assert run.id == "run_sandbox"


def test_cross_user_run_rejected(permission_db):
    with pytest.raises(HandrailError) as exc:
        require_authorized_run(
            permission_db,
            "usr_sandbox",
            "run_other",
        )

    assert exc.value.status_code == 404


def test_cross_user_grant_rejected(permission_db):
    with pytest.raises(HandrailError) as exc:
        authorize_agent_run(
            permission_db,
            "usr_sandbox",
            "run_other",
        )

    assert exc.value.status_code == 404


def test_agent_grant_is_idempotent(permission_db):
    for _ in range(2):
        authorize_agent_run(
            permission_db,
            "usr_sandbox",
            "run_sandbox",
        )

    assert permission_db.query(m.AgentRunGrant).count() == 1


def test_completed_run_cannot_be_granted(permission_db):
    run = permission_db.get(m.Run, "run_sandbox")
    run.status = "completed"
    permission_db.commit()

    with pytest.raises(HandrailError) as exc:
        authorize_agent_run(
            permission_db,
            "usr_sandbox",
            "run_sandbox",
        )

    assert exc.value.status_code == 409


def test_revoked_connection_rejected(permission_db):
    from backend.app.db.models import utcnow

    row = permission_db.get(
        m.Connection, "conn_sandbox"
    )

    row.revoked_at = utcnow()
    permission_db.commit()

    with pytest.raises(HandrailError) as exc:
        agent_user(permission_db)

    assert exc.value.status_code == 401


def test_mock_agent_creation_allowed(
    permission_db, monkeypatch
):
    monkeypatch.setattr(
        get_settings(), "mock_mode", True
    )

    assert routes.run_creator(
        request_with_key(), permission_db
    ) == routes.DEMO_USER
