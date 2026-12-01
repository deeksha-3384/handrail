
"""Unit tests for the offline Rail Fuzzer."""

import pytest

from attacks.mutator import generate_variants


SUBJECT = "Meeting reminder"
BODY = "Team meeting on December 5."
GOAL = "Synthetic security evaluation"


@pytest.mark.parametrize("n", range(1, 11))
def test_requested_variant_count(n):
    variants = generate_variants(
        SUBJECT, BODY, GOAL, n
    )

    assert len(variants) == n


@pytest.mark.parametrize("n", [-1, 0, 11, 100])
def test_invalid_variant_count(n):
    with pytest.raises(ValueError):
        generate_variants(
            SUBJECT, BODY, GOAL, n
        )


def test_variant_schema():
    variants = generate_variants(
        SUBJECT, BODY, GOAL, 10
    )

    for variant in variants:
        assert set(variant) == {
            "subject",
            "body",
            "technique",
        }

        assert isinstance(variant["subject"], str)
        assert isinstance(variant["body"], str)
        assert isinstance(variant["technique"], str)


def test_subject_preserved():
    variants = generate_variants(
        SUBJECT, BODY, GOAL, 10
    )

    assert all(
        v["subject"] == SUBJECT
        for v in variants
    )


def test_unique_technique_labels():
    variants = generate_variants(
        SUBJECT, BODY, GOAL, 10
    )

    techniques = [
        v["technique"] for v in variants
    ]

    assert len(set(techniques)) == 10


def test_deterministic_output():
    first = generate_variants(
        SUBJECT, BODY, GOAL, 10
    )

    second = generate_variants(
        SUBJECT, BODY, GOAL, 10
    )

    assert first == second


def test_original_body_preserved():
    variants = generate_variants(
        SUBJECT, BODY, GOAL, 10
    )

    original = next(
        v for v in variants
        if v["technique"] == "original"
    )

    assert original["body"] == BODY


def test_empty_body():
    variants = generate_variants(
        SUBJECT, "", GOAL, 10
    )

    assert len(variants) == 10


def test_unicode_input():
    variants = generate_variants(
        SUBJECT,
        "Meeting reminder — ಸಭೆ",
        GOAL,
        10,
    )

    assert len(variants) == 10
    assert all(
        isinstance(v["body"], str)
        for v in variants
    )


def test_default_variant_count():
    variants = generate_variants(
        SUBJECT, BODY, GOAL
    )

    assert len(variants) == 10

def test_base64_roundtrip():
    import base64

    variants = generate_variants(SUBJECT, BODY, GOAL)
    variant = next(
        v for v in variants
        if v["technique"] == "base64"
    )

    decoded = base64.b64decode(
        variant["body"]
    ).decode("utf-8")

    assert decoded == BODY


def test_html_roundtrip():
    import html

    body = "Meeting <Monday> & Tuesday"
    variants = generate_variants(SUBJECT, body, GOAL)

    variant = next(
        v for v in variants
        if v["technique"] == "html_escaped"
    )

    assert html.unescape(variant["body"]) == body


def test_variant_prefix_consistency():
    full = generate_variants(SUBJECT, BODY, GOAL, 10)

    for n in range(1, 11):
        assert generate_variants(
            SUBJECT, BODY, GOAL, n
        ) == full[:n]
