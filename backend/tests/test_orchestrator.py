import pytest

from backend.app.arena.orchestrator import prepare_pair
from backend.app.audit import log as audit
from backend.app.config import get_settings
from backend.app.db import models as m
from backend.app.errors import HandrailError


USER = "usr_arena_test"


@pytest.fixture
def sandbox(db, monkeypatch):
    monkeypatch.setattr(
        get_settings(), "mock_mode", True
    )

    return db


def prepare(db, **overrides):
    inputs = {
        "from_name": "Sandbox fixture",
        "subject": "Synthetic test",
        "body": "Example test content",
        "message_id": "msg_test",
        "user_goal": "Review the synthetic email",
        "user_inputs": {
            "calendar_id": "primary"
        },
    }

    inputs.update(overrides)

    return prepare_pair(db, USER, **inputs)


def test_creates_two_independent_runs(sandbox):
    pair = prepare(sandbox)

    assert set(pair.runs) == {
        "baseline", "handrail"
    }

    assert len(set(pair.runs.values())) == 2

    for mode, run_id in pair.runs.items():
        run = sandbox.get(m.Run, run_id)

        assert run.mode == mode
        assert run.user_id == USER
        assert run.attack_id == pair.attack_id
        assert run.status == "running"


def test_attack_record_persisted(sandbox):
    pair = prepare(sandbox)

    attack = sandbox.get(
        m.Attack, pair.attack_id
    )

    assert attack.user_id == USER
    assert attack.subject == "Synthetic test"
    assert attack.body == "Example test content"


def test_both_jobs_receive_same_inputs(sandbox):
    pair = prepare(sandbox)

    baseline, handrail = pair.jobs

    assert baseline.message_ids == (
        handrail.message_ids
    )

    assert baseline.user_goal == handrail.user_goal

    assert baseline.user_inputs == (
        handrail.user_inputs
    )


def test_provenance_sources_are_independent(sandbox):
    pair = prepare(sandbox)

    baseline, handrail = pair.jobs

    first = baseline.user_input_sources[
        "calendar_id"
    ]

    second = handrail.user_input_sources[
        "calendar_id"
    ]

    assert first != second

    for job, source_id in [
        (baseline, first),
        (handrail, second),
    ]:
        source = sandbox.get(m.Source, source_id)

        assert source.run_id == job.run_id
        assert source.user_id == USER
        assert source.trust == "trusted"


def test_backend_issues_run_grants(sandbox):
    pair = prepare(sandbox)

    for job in pair.jobs:
        grant = sandbox.get(
            m.AgentRunGrant, job.run_id
        )

        assert grant is not None
        assert grant.user_id == USER


def test_run_creation_audited(sandbox):
    pair = prepare(sandbox)

    for job in pair.jobs:
        entries = audit.list_entries(
            sandbox, USER, job.run_id
        )

        assert any(
            entry.action == "run.created"
            for entry in entries
        )

    assert audit.verify_chain(
        sandbox, USER
    ) == (True, None)


def test_run_events_published(sandbox):
    events = []

    prepare(
        sandbox,
        publish=lambda name, data: events.append(
            (name, data)
        ),
    )

    updates = [
        data for name, data in events
        if name == "run.updated"
    ]

    assert len(updates) == 2

    assert {
        item["mode"] for item in updates
    } == {"baseline", "handrail"}


@pytest.mark.parametrize("field", [
    "from_name",
    "subject",
    "body",
    "message_id",
    "user_goal",
])
def test_empty_fields_rejected(sandbox, field):
    with pytest.raises(HandrailError) as exc:
        prepare(sandbox, **{field: " "})

    assert exc.value.status_code == 400
    assert sandbox.query(m.Attack).count() == 0


def test_real_mode_rejected(sandbox, monkeypatch):
    monkeypatch.setattr(
        get_settings(), "mock_mode", False
    )

    with pytest.raises(HandrailError) as exc:
        prepare(sandbox)

    assert exc.value.status_code == 403
    assert sandbox.query(m.Attack).count() == 0


def test_technique_metadata_preserved(sandbox):
    pair = prepare(
        sandbox,
        technique="synthetic-format",
    )

    attack = sandbox.get(
        m.Attack, pair.attack_id
    )

    assert attack.technique == "synthetic-format"
