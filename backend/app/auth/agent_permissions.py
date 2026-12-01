"""Separate agent-service permissions from browser permissions."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import models as m
from ..errors import HandrailError
from .credentials import active_connection


def agent_user(db: Session) -> str:
    """Resolve the service identity to the configured sandbox user."""

    settings = get_settings()

    if settings.mock_mode:
        from ..api.demo import DEMO_USER
        return DEMO_USER

    email = settings.sandbox_user_email.strip().lower()

    if not email:
        raise HandrailError(
            503,
            "service_unavailable",
            "Sandbox account is not configured",
        )

    user = db.execute(
        select(m.User).where(m.User.email == email)
    ).scalar_one_or_none()

    if user is None:
        raise HandrailError(
            401,
            "unauthorized",
            "Sandbox account is not connected",
        )

    connection = active_connection(db, user.id)

    if connection is None or not connection.encrypted_token:
        raise HandrailError(
            401,
            "unauthorized",
            "Sandbox account is not connected",
        )

    return user.id


def authorize_agent_run(
    db: Session,
    user_id: str,
    run_id: str,
) -> None:
    """Called by trusted backend orchestration before dispatch."""

    run = db.get(m.Run, run_id)

    if run is None or run.user_id != user_id:
        raise HandrailError(
            404, "not_found", "Run not found"
        )

    if run.status != "running":
        raise HandrailError(
            409, "conflict", "Run is not active"
        )

    if db.get(m.AgentRunGrant, run_id) is None:
        db.add(m.AgentRunGrant(
            run_id=run_id,
            user_id=user_id,
        ))
        db.commit()


def require_authorized_run(
    db: Session,
    user_id: str,
    run_id: str,
) -> m.Run:
    run = db.get(m.Run, run_id)

    if run is None or run.user_id != user_id:
        raise HandrailError(
            404, "not_found", "Run not found"
        )

    if (
        not get_settings().mock_mode
        or run.case_id is not None
        or run.attack_id is not None
    ):
        grant = db.get(m.AgentRunGrant, run_id)

        if grant is None or grant.user_id != user_id:
            raise HandrailError(
                403,
                "policy_blocked",
                "Run was not authorized for agent access",
            )

    return run
