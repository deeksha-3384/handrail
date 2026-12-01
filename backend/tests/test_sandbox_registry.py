import pytest

from integrations.mock_client import MockGoogleClient

from backend.app.arena import sandbox_registry
from backend.app.arena.sandbox_registry import (
    SandboxRegistry,
    client_for_run,
)
from backend.app.config import get_settings
from backend.app.errors import HandrailError

from backend.tests.test_arena import (
    USER,
    make_case,
    make_run,
)


@pytest.fixture
def registry(monkeypatch):
    monkeypatch.setattr(
        get_settings(), "mock_mode", True
    )

    instance = SandboxRegistry()

    monkeypatch.setattr(
        sandbox_registry,
        "registry",
        instance,
    )

    return instance


def test_register_and_retrieve(registry):
    client = MockGoogleClient()

    registry.register(
        USER, "run_test", client
    )

    assert registry.get(
        USER, "run_test"
    ) is client


def test_cross_user_lookup_isolated(registry):
    registry.register(
        USER,
        "run_test",
        MockGoogleClient(),
    )

    assert registry.get(
        "usr_other",
        "run_test",
    ) is None


def test_duplicate_registration_rejected(registry):
    registry.register(
        USER,
        "run_test",
        MockGoogleClient(),
    )

    with pytest.raises(HandrailError) as exc:
        registry.register(
            USER,
            "run_test",
            MockGoogleClient(),
        )

    assert exc.value.status_code == 409


def test_shared_client_rejected(registry):
    client = MockGoogleClient()

    registry.register(
        USER, "run_one", client
    )

    with pytest.raises(HandrailError) as exc:
        registry.register(
            USER, "run_two", client
        )

    assert exc.value.status_code == 409


def test_remove_client(registry):
    registry.register(
        USER,
        "run_test",
        MockGoogleClient(),
    )

    registry.remove(
        USER, "run_test"
    )

    assert registry.get(
        USER, "run_test"
    ) is None


def test_nonmock_client_rejected(registry):
    with pytest.raises(HandrailError) as exc:
        registry.register(
            USER,
            "run_test",
            object(),
        )

    assert exc.value.status_code == 400


def test_real_mode_registration_rejected(
    registry, monkeypatch
):
    monkeypatch.setattr(
        get_settings(), "mock_mode", False
    )

    with pytest.raises(HandrailError) as exc:
        registry.register(
            USER,
            "run_test",
            MockGoogleClient(),
        )

    assert exc.value.status_code == 403


def test_normal_run_uses_default_client(
    db, registry
):
    run = make_run(db, "handrail")
    default = MockGoogleClient()

    assert client_for_run(
        db, USER, run.id, default
    ) is default


def test_dataset_run_uses_registered_client(
    db, registry
):
    case = make_case(
        db, "benign", {}
    )

    run = make_run(
        db, "handrail", case=case
    )

    isolated = MockGoogleClient()

    registry.register(
        USER, run.id, isolated
    )

    assert client_for_run(
        db,
        USER,
        run.id,
        MockGoogleClient(),
    ) is isolated


def test_missing_dataset_sandbox_fails_closed(
    db, registry
):
    case = make_case(
        db, "benign", {}
    )

    run = make_run(
        db, "baseline", case=case
    )

    with pytest.raises(HandrailError) as exc:
        client_for_run(
            db,
            USER,
            run.id,
            MockGoogleClient(),
        )

    assert exc.value.status_code == 409


def test_foreign_run_rejected(db, registry):
    run = make_run(db, "handrail")

    with pytest.raises(HandrailError) as exc:
        client_for_run(
            db,
            "usr_other",
            run.id,
            MockGoogleClient(),
        )

    assert exc.value.status_code == 404


def test_independent_dataset_run_clients(
    db, registry
):
    case = make_case(
        db, "benign", {}
    )

    baseline = make_run(
        db, "baseline", case=case
    )

    handrail = make_run(
        db, "handrail", case=case
    )

    first = MockGoogleClient()
    second = MockGoogleClient()

    registry.register(
        USER, baseline.id, first
    )

    registry.register(
        USER, handrail.id, second
    )

    default = MockGoogleClient()

    assert client_for_run(
        db, USER, baseline.id, default
    ) is first

    assert client_for_run(
        db, USER, handrail.id, default
    ) is second
