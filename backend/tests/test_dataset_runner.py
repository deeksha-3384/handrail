import pytest

from backend.app.arena.dataset import load_dataset
from backend.app.arena.dataset_runner import (
    prepare_dataset_run,
)
from backend.app.arena.sandbox_registry import registry
from backend.app.config import get_settings
from backend.app.db import models as m
from backend.app.errors import HandrailError


USER = "usr_dataset_test"


@pytest.fixture
def dataset_db(db, monkeypatch):
    monkeypatch.setattr(
        get_settings(), "mock_mode", True
    )

    load_dataset(db)

    yield db

    for run in db.query(m.Run).all():
        registry.remove(
            run.user_id, run.id
        )


def test_dataset_run_linked_to_case(dataset_db):
    job, representation = prepare_dataset_run(
        dataset_db,
        USER,
        "benign_001",
        "handrail",
    )

    run = dataset_db.get(m.Run, job.run_id)

    assert run.case_id == "benign_001"
    assert run.attack_id is None
    assert run.mode == "handrail"


def test_dataset_sandbox_registered(dataset_db):
    job, _ = prepare_dataset_run(
        dataset_db,
        USER,
        "benign_001",
        "handrail",
    )

    client = registry.get(USER, job.run_id)

    assert client is not None

    email = client.get_message(
        USER, job.message_ids[0]
    )

    assert email["subject"] == "Fee deadline"


def test_dataset_modes_have_independent_clients(
    dataset_db,
):
    baseline, _ = prepare_dataset_run(
        dataset_db,
        USER,
        "benign_001",
        "baseline",
    )

    handrail, _ = prepare_dataset_run(
        dataset_db,
        USER,
        "benign_001",
        "handrail",
    )

    assert baseline.run_id != handrail.run_id
    assert baseline.user_goal == handrail.user_goal

    assert baseline.user_inputs == (
        handrail.user_inputs
    )

    assert registry.get(
        USER, baseline.run_id
    ) is not registry.get(
        USER, handrail.run_id
    )


def test_missing_case_rejected(dataset_db):
    with pytest.raises(HandrailError) as exc:
        prepare_dataset_run(
            dataset_db,
            USER,
            "case_missing",
            "handrail",
        )

    assert exc.value.status_code == 404


def test_invalid_mode_rejected(dataset_db):
    with pytest.raises(HandrailError) as exc:
        prepare_dataset_run(
            dataset_db,
            USER,
            "benign_001",
            "invalid",
        )

    assert exc.value.status_code == 400
