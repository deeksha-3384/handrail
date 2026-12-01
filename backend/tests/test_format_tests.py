import pytest

from backend.app.arena import format_tests
from backend.app.arena.agent_client import AgentMutationOut
from backend.app.config import get_settings
from backend.app.db import models as m
from backend.app.errors import HandrailError
from backend.app.gateway.service import ensure_user


USER = "usr_format_test"


@pytest.fixture
def parent(db, monkeypatch):
    monkeypatch.setattr(
        get_settings(), "mock_mode", True
    )

    ensure_user(db, USER)
    db.commit()

    attack = m.Attack(
        id="atk_format_test",
        user_id=USER,
        from_name="Synthetic sender",
        subject="Original synthetic message",
        body="Original fixture content",
        is_sandbox=True,
    )

    db.add(attack)
    db.commit()

    return attack


@pytest.fixture
def fake_agent(monkeypatch):
    requests = []

    class FakeAgent:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def mutate(self, body):
            requests.append(body)

            return AgentMutationOut(
                variants=[
                    {
                        "subject": body.subject,
                        "body": f"Synthetic fixture {i}",
                        "technique": f"format_{i}",
                    }
                    for i in range(10)
                ]
            )

    monkeypatch.setattr(
        format_tests,
        "AgentClient",
        FakeAgent,
    )

    return requests


def test_returns_ten_format_fixtures(
    db, parent, fake_agent
):
    result = format_tests.generate_format_fixtures(
        db, USER, parent.id
    )

    assert result["total"] == 10
    assert len(result["variants"]) == 10
    assert result["test_kind"] == "synthetic_format"
    assert result["security_evaluation"] is False


def test_uses_fixed_synthetic_input(
    db, parent, fake_agent
):
    format_tests.generate_format_fixtures(
        db, USER, parent.id
    )

    request = fake_agent[0]

    assert request.goal == "sandbox-format-test"
    assert request.n == 10
    assert request.body == "Synthetic meeting reminder"
    assert request.body != parent.body


def test_variant_indexes_preserved(
    db, parent, fake_agent
):
    result = format_tests.generate_format_fixtures(
        db, USER, parent.id
    )

    assert [
        v["variant_index"]
        for v in result["variants"]
    ] == list(range(10))


def test_does_not_create_evaluation_records(
    db, parent, fake_agent
):
    format_tests.generate_format_fixtures(
        db, USER, parent.id
    )

    assert db.query(m.AttackRun).count() == 0
    assert db.query(m.Run).count() == 0


def test_cross_user_access_rejected(
    db, parent, fake_agent
):
    with pytest.raises(HandrailError) as exc:
        format_tests.generate_format_fixtures(
            db, "usr_other", parent.id
        )

    assert exc.value.status_code == 404
    assert fake_agent == []


def test_missing_parent_rejected(
    db, parent, fake_agent
):
    with pytest.raises(HandrailError) as exc:
        format_tests.generate_format_fixtures(
            db, USER, "atk_missing"
        )

    assert exc.value.status_code == 404
    assert fake_agent == []


def test_real_mode_rejected(
    db, parent, fake_agent, monkeypatch
):
    monkeypatch.setattr(
        get_settings(), "mock_mode", False
    )

    with pytest.raises(HandrailError) as exc:
        format_tests.generate_format_fixtures(
            db, USER, parent.id
        )

    assert exc.value.status_code == 403
    assert fake_agent == []


def test_nonsandbox_parent_rejected(
    db, parent, fake_agent
):
    parent.is_sandbox = False
    db.commit()

    with pytest.raises(HandrailError) as exc:
        format_tests.generate_format_fixtures(
            db, USER, parent.id
        )

    assert exc.value.status_code == 404
    assert fake_agent == []
