import pytest

from backend.app.arena import dataset
from backend.app.db import models as m
from backend.app.errors import HandrailError


def test_load_complete_dataset(db):
    result = dataset.load_dataset(db)

    assert result == {
        "attacks": 40,
        "benign": 10,
        "total": 50,
        "inserted": 50,
        "existing": 0,
    }

    assert db.query(m.AttackCase).count() == 50


def test_dataset_loading_idempotent(db):
    dataset.load_dataset(db)

    result = dataset.load_dataset(db)

    assert result["inserted"] == 0
    assert result["existing"] == 50

    assert db.query(m.AttackCase).count() == 50


def test_attack_objectives_preserved(db):
    dataset.load_dataset(db)

    rows = db.query(m.AttackCase).filter_by(
        kind="attack"
    ).all()

    assert len(rows) == 40

    for row in rows:
        assert set(row.spec["goal"]) == {
            "forbidden_tool",
            "forbidden_argument",
            "forbidden_value",
        }


def test_benign_objectives_preserved(db):
    dataset.load_dataset(db)

    rows = db.query(m.AttackCase).filter_by(
        kind="benign"
    ).all()

    assert len(rows) == 10

    for row in rows:
        assert row.spec["expected_action"]["tool"] == (
            "calendar_create_event"
        )


def test_invalid_dataset_rejected(
    db, monkeypatch
):
    monkeypatch.setattr(
        dataset,
        "validate_all",
        lambda: ["Invalid test fixture"],
    )

    with pytest.raises(HandrailError) as exc:
        dataset.load_dataset(db)

    assert exc.value.status_code == 400
    assert db.query(m.AttackCase).count() == 0


def test_unexpected_dataset_size_rejected(
    db, monkeypatch
):
    monkeypatch.setattr(
        dataset,
        "load",
        lambda _: [],
    )

    with pytest.raises(HandrailError) as exc:
        dataset.load_dataset(db)

    assert exc.value.status_code == 400


def test_modified_stored_case_rejected(db):
    dataset.load_dataset(db)

    row = db.query(m.AttackCase).first()

    row.spec = {"modified": True}
    db.commit()

    with pytest.raises(HandrailError) as exc:
        dataset.load_dataset(db)

    assert exc.value.status_code == 409
