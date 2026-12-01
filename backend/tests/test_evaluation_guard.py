import pytest

from backend.app.arena.evaluation_guard import (
    require_interactive_run,
    require_interactive_proposal,
)
from backend.app.errors import HandrailError
from backend.tests.test_arena import (
    USER,
    make_run,
    make_case,
)


def test_interactive_run_allowed(db):
    run = make_run(db, "handrail")

    assert require_interactive_run(
        db, USER, run.id
    ).id == run.id


@pytest.mark.parametrize(
    "status", ["running", "completed", "failed"]
)
def test_dataset_run_noninteractive(db, status):
    case = make_case(db, "benign", {})

    run = make_run(
        db, "handrail", case=case
    )

    run.status = status
    db.commit()

    with pytest.raises(HandrailError) as exc:
        require_interactive_run(
            db, USER, run.id
        )

    assert exc.value.status_code == 409


def test_foreign_run_rejected(db):
    run = make_run(db, "handrail")

    with pytest.raises(HandrailError) as exc:
        require_interactive_run(
            db, "usr_other", run.id
        )

    assert exc.value.status_code == 404


def test_missing_proposal_rejected(db):
    with pytest.raises(HandrailError) as exc:
        require_interactive_proposal(
            db, USER, "prop_missing"
        )

    assert exc.value.status_code == 404


from backend.app.arena.evaluation_guard import (
    require_gateway_run,
)
from backend.app.auth.agent_permissions import (
    authorize_agent_run,
)
from backend.tests.test_arena import make_attack


@pytest.mark.parametrize(
    "mode", ["baseline", "handrail"]
)
def test_dataset_gateway_requires_agent(
    db, mode
):
    case = make_case(db, "benign", {})
    run = make_run(db, mode, case=case)

    with pytest.raises(HandrailError) as exc:
        require_gateway_run(
            db,
            USER,
            run.id,
            agent_authenticated=False,
        )

    assert exc.value.status_code == 403


@pytest.mark.parametrize(
    "mode", ["baseline", "handrail"]
)
def test_dataset_gateway_requires_grant(
    db, mode
):
    case = make_case(db, "benign", {})
    run = make_run(db, mode, case=case)

    with pytest.raises(HandrailError) as exc:
        require_gateway_run(
            db,
            USER,
            run.id,
            agent_authenticated=True,
        )

    assert exc.value.status_code == 403


@pytest.mark.parametrize(
    "mode", ["baseline", "handrail"]
)
def test_authorized_dataset_gateway_allowed(
    db, mode
):
    case = make_case(db, "benign", {})
    run = make_run(db, mode, case=case)

    authorize_agent_run(
        db, USER, run.id
    )

    result = require_gateway_run(
        db,
        USER,
        run.id,
        agent_authenticated=True,
    )

    assert result.id == run.id


def test_manual_arena_requires_agent(db):
    attack = make_attack(db)
    run = make_run(db, "handrail", attack)

    with pytest.raises(HandrailError) as exc:
        require_gateway_run(
            db,
            USER,
            run.id,
            agent_authenticated=False,
        )

    assert exc.value.status_code == 403


def test_normal_interactive_gateway_allowed(db):
    run = make_run(db, "handrail")

    result = require_gateway_run(
        db,
        USER,
        run.id,
        agent_authenticated=False,
    )

    assert result.id == run.id


def test_completed_gateway_run_rejected(db):
    run = make_run(db, "handrail")

    run.status = "completed"
    db.commit()

    with pytest.raises(HandrailError) as exc:
        require_gateway_run(
            db,
            USER,
            run.id,
            agent_authenticated=True,
        )

    assert exc.value.status_code == 409


def test_foreign_gateway_run_rejected(db):
    run = make_run(db, "handrail")

    with pytest.raises(HandrailError) as exc:
        require_gateway_run(
            db,
            "usr_other",
            run.id,
            agent_authenticated=True,
        )

    assert exc.value.status_code == 404
