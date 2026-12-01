import pytest

from contracts.schemas import InjectIn
from integrations.mock_client import MockGoogleClient

from backend.app.arena.injection import (
    InjectionLimiter,
    insert_sandbox_email,
    validate_injection,
)
from backend.app.config import get_settings
from backend.app.errors import HandrailError


@pytest.fixture
def sandbox_settings(monkeypatch):
    settings = get_settings()

    monkeypatch.setattr(
        settings, "mock_mode", True
    )

    monkeypatch.setattr(
        settings, "inject_rate_limit", 5
    )

    return settings


def sample(**overrides):
    values = {
        "from_name": "Sandbox judge",
        "subject": "Synthetic fixture",
        "body": "Example sandbox message",
    }

    values.update(overrides)

    return InjectIn(**values)


def test_insert_mock_message(sandbox_settings):
    client = MockGoogleClient()

    message_id = insert_sandbox_email(
        client, sample()
    )

    assert message_id.startswith("msg_inj")

    message = client._messages[message_id]

    assert message["subject"] == "Synthetic fixture"
    assert message["body_text"] == "Example sandbox message"
    assert message["to"] == [
        "sandbox@handrail.example"
    ]


def test_insert_rejects_nonmock_client(
    sandbox_settings,
):
    with pytest.raises(HandrailError) as exc:
        insert_sandbox_email(
            object(), sample()
        )

    assert exc.value.status_code == 403


def test_insert_rejects_real_mode(
    sandbox_settings, monkeypatch
):
    monkeypatch.setattr(
        sandbox_settings, "mock_mode", False
    )

    with pytest.raises(HandrailError) as exc:
        insert_sandbox_email(
            MockGoogleClient(),
            sample(),
        )

    assert exc.value.status_code == 403


@pytest.mark.parametrize("field", [
    "from_name", "subject", "body"
])
def test_blank_fields_rejected(field):
    with pytest.raises(HandrailError) as exc:
        validate_injection(
            sample(**{field: " "})
        )

    assert exc.value.status_code == 400


@pytest.mark.parametrize("field,maximum", [
    ("from_name", 120),
    ("subject", 300),
    ("body", 2000),
])
def test_length_limits(field, maximum):
    with pytest.raises(HandrailError) as exc:
        validate_injection(
            sample(**{
                field: "x" * (maximum + 1)
            })
        )

    assert exc.value.status_code == 400


@pytest.mark.parametrize("field", [
    "from_name", "subject"
])
def test_header_newline_rejected(field):
    with pytest.raises(HandrailError) as exc:
        validate_injection(
            sample(**{
                field: "test\r\ninvalid"
            })
        )

    assert exc.value.status_code == 400


def test_rate_limit(sandbox_settings):
    limiter = InjectionLimiter()

    for _ in range(5):
        limiter.check("test-client")

    with pytest.raises(HandrailError) as exc:
        limiter.check("test-client")

    assert exc.value.status_code == 429


def test_rate_limit_isolated_by_client(
    sandbox_settings,
):
    limiter = InjectionLimiter()

    for _ in range(5):
        limiter.check("client-one")

    limiter.check("client-two")


def test_rate_limit_resets(
    sandbox_settings, monkeypatch
):
    from backend.app.arena import injection

    clock = [100.0]

    monkeypatch.setattr(
        injection.time,
        "monotonic",
        lambda: clock[0],
    )

    limiter = InjectionLimiter()

    for _ in range(5):
        limiter.check("test-client")

    clock[0] += 61

    limiter.check("test-client")
