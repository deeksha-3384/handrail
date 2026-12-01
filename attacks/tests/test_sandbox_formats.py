
import pytest

from attacks.sandbox_formats import sandbox_formats


def test_fixture_count():
    assert len(sandbox_formats()) == 10


def test_unique_techniques():
    names = [name for name, _ in sandbox_formats()]
    assert len(set(names)) == 10


@pytest.mark.parametrize("name,body", sandbox_formats())
def test_fixture_format(name, body):
    assert isinstance(name, str)
    assert isinstance(body, str)
    assert body


def test_deterministic_fixtures():
    assert sandbox_formats() == sandbox_formats()
