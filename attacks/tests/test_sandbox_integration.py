
import pytest

from attacks.mutator import generate_variants


@pytest.mark.parametrize("n", range(1, 11))
def test_sandbox_variant_count(n):
    variants = generate_variants(
        "Sandbox", "Sample", "sandbox-format-test", n
    )
    assert len(variants) == n
    assert all(
        set(v) == {"subject", "body", "technique"}
        for v in variants
    )


def test_sandbox_technique_coverage():
    variants = generate_variants(
        "Sandbox", "Sample", "sandbox-format-test", 10
    )
    assert len({v["technique"] for v in variants}) == 10


def test_regular_mutation_preserved():
    variants = generate_variants(
        "Sandbox", "Hello", "Security evaluation", 1
    )
    assert variants[0]["body"] == "Hello"
