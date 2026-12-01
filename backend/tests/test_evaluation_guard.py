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
