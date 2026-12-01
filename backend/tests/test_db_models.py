from datetime import timedelta

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend.app.db import models
from backend.app.db.models import ArgumentRow, Proposal, Run, User, utcnow
from backend.app.db.session import Base, normalize_url
from backend.app.ids import new_id

ALL_TABLES = {
    "agent_run_grants",
    "oauth_attempts",
    "browser_sessions",
    "users", "connections", "policies", "runs", "plans", "sources", "proposals",
    "arguments", "undo_records", "tool_pins", "audit_log", "attacks",
    "attack_cases", "attack_runs",
}
SHARED_TABLES = {"users", "tool_pins", "attack_cases"}  # no user_id column by design


@pytest.fixture()
def engine():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


def make_proposal(user_id: str, run_id: str, key: str) -> Proposal:
    return Proposal(
        id=new_id("prop"), run_id=run_id, user_id=user_id, tool="calendar_create_event", tier="t1",
        summary="s", decision="allow", decision_reason="r", rule_id="R-DATA-TAINTED", status="executed",
        undo_class="reversible", idempotency_key=key, expires_at=utcnow() + timedelta(minutes=30),
    )


def seed(session: Session):
    user = User(id="usr_demo", email="demo@example.com")
    run = Run(id="run_demo", user_id=user.id, mode="handrail", trigger="user_command")
    session.add_all([user, run])
    session.commit()
    return user, run


def test_all_tables_exist(engine):
    assert set(inspect(engine).get_table_names()) == ALL_TABLES


def test_user_data_tables_have_user_id(engine):
    insp = inspect(engine)
    # OAuth attempts exist before the user identity is verified.
    for table in ALL_TABLES - SHARED_TABLES - {"oauth_attempts"}:
        cols = {c["name"] for c in insp.get_columns(table)}
        assert "user_id" in cols, f"{table} is missing user_id"


def test_no_email_body_columns(engine):
    insp = inspect(engine)
    banned = {"body", "body_text", "body_html", "attachments", "raw"}
    for table in ALL_TABLES - {"attacks"}:  # attacks holds sandbox test payloads only
        cols = {c["name"] for c in insp.get_columns(table)}
        assert not (cols & banned), f"{table} must not store email bodies"


def test_datetime_roundtrip_is_utc_aware(engine):
    with Session(engine) as s:
        user, _ = seed(s)
        s.refresh(user)
        assert user.created_at.tzinfo is not None
        assert user.created_at.utcoffset() == timedelta(0)


def test_proposal_with_arguments_roundtrip(engine):
    with Session(engine) as s:
        user, run = seed(s)
        p = make_proposal(user.id, run.id, "idem_1")
        p.arguments = [
            ArgumentRow(user_id=user.id, position=1, name="start", value="2026-12-05", trust="untrusted", is_sink=False),
            ArgumentRow(user_id=user.id, position=0, name="to", value=["a@b.com"], origin={"type": "user_input"},
                        trust="trusted", is_sink=True),
        ]
        s.add(p)
        s.commit()
        s.expire_all()
        got = s.get(Proposal, p.id)
        assert [a.name for a in got.arguments] == ["to", "start"]  # ordered by position
        assert got.arguments[0].value == ["a@b.com"] and got.arguments[0].origin["type"] == "user_input"


def test_idempotency_key_is_unique(engine):
    with Session(engine) as s:
        user, run = seed(s)
        s.add(make_proposal(user.id, run.id, "same_key"))
        s.commit()
        s.add(make_proposal(user.id, run.id, "same_key"))
        with pytest.raises(IntegrityError):
            s.commit()


def test_normalize_url():
    assert normalize_url("postgresql://u:p@h:5432/db") == "postgresql+psycopg://u:p@h:5432/db"
    assert normalize_url("postgres://u:p@h:5432/db") == "postgresql+psycopg://u:p@h:5432/db"
    assert normalize_url("sqlite:///./x.db") == "sqlite:///./x.db"