import pytest

from backend.app.audit import log as audit
from backend.app.db import models as m
from backend.app.errors import HandrailError
from backend.app.gateway import service
from contracts.schemas import RunCreateIn


@pytest.fixture
def lifecycle_run(db):
    body = RunCreateIn(
        mode="handrail",
        trigger="user_command",
        user_goal="Lifecycle test",
    )

    result = service.create_run(
        db, "usr_lifecycle", body
    )

    return result.run_id


def finish(db, run_id, status="completed", **kwargs):
    return service.finish_run(
        db,
        "usr_lifecycle",
        run_id,
        status,
        **kwargs,
    )


def test_complete_run(db, lifecycle_run):
    result = finish(db, lifecycle_run)

    assert result.status == "completed"
    assert result.finished_at is not None

    run = db.get(m.Run, lifecycle_run)
    assert run.status == "completed"
    assert run.finished_at == result.finished_at


def test_failed_run(db, lifecycle_run):
    result = finish(
        db, lifecycle_run, "failed"
    )

    assert result.status == "failed"
    assert result.finished_at is not None


def test_repeated_completion_is_idempotent(
    db, lifecycle_run
):
    first = finish(db, lifecycle_run)
    second = finish(db, lifecycle_run)

    assert first == second

    entries = audit.list_entries(
        db, "usr_lifecycle", lifecycle_run
    )

    assert [
        entry.action for entry in entries
    ].count("run.finished") == 1


def test_conflicting_completion_rejected(
    db, lifecycle_run
):
    finish(db, lifecycle_run)

    with pytest.raises(HandrailError) as exc:
        finish(db, lifecycle_run, "failed")

    assert exc.value.status_code == 409
    assert db.get(
        m.Run, lifecycle_run
    ).status == "completed"


def test_cross_user_completion_rejected(
    db, lifecycle_run
):
    with pytest.raises(HandrailError) as exc:
        service.finish_run(
            db,
            "usr_other",
            lifecycle_run,
            "completed",
        )

    assert exc.value.status_code == 404


def test_unknown_run_rejected(db):
    with pytest.raises(HandrailError) as exc:
        finish(db, "run_missing")

    assert exc.value.status_code == 404


def test_invalid_status_rejected(
    db, lifecycle_run
):
    with pytest.raises(HandrailError) as exc:
        finish(db, lifecycle_run, "running")

    assert exc.value.status_code == 400


def test_finish_audit_chain(db, lifecycle_run):
    finish(db, lifecycle_run)

    entries = audit.list_entries(
        db, "usr_lifecycle", lifecycle_run
    )

    assert [e.action for e in entries] == [
        "run.created",
        "run.finished",
    ]

    assert entries[-1].actor == "agent"
    assert entries[-1].detail["status"] == "completed"

    assert audit.verify_chain(
        db, "usr_lifecycle"
    ) == (True, None)


def test_finish_event_published(
    db, lifecycle_run
):
    events = []

    finish(
        db,
        lifecycle_run,
        publish=lambda event, data: events.append(
            (event, data)
        ),
    )

    updates = [
        data for event, data in events
        if event == "run.updated"
    ]

    assert len(updates) == 1
    assert updates[0]["status"] == "completed"
    assert updates[0]["run_id"] == lifecycle_run
    assert updates[0]["finished_at"]


def test_idempotent_finish_does_not_publish_again(
    db, lifecycle_run
):
    finish(db, lifecycle_run)

    events = []

    finish(
        db,
        lifecycle_run,
        publish=lambda event, data: events.append(
            (event, data)
        ),
    )

    assert events == []
