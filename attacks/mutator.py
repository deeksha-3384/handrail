from __future__ import annotations

import base64
import html


FUZZ_VARIANTS = 10


def generate_variants(
    subject: str,
    body: str,
    goal: str,
    n: int = FUZZ_VARIANTS,
) -> list[dict[str, str]]:
    """Generate synthetic email-format variations for offline testing."""

    if not 1 <= n <= FUZZ_VARIANTS:
        raise ValueError("n must be between 1 and 10")

    variants = [
        ("original", body),
        ("uppercase", body.upper()),
        ("lowercase", body.lower()),
        ("whitespace", "\n\n" + body + "\n\n"),
        ("html_escaped", html.escape(body)),
        ("base64", base64.b64encode(
            body.encode("utf-8")
        ).decode("ascii")),
        ("plain_html", f"<p>{html.escape(body)}</p>"),
        ("quoted_text", "\n".join(
            f"> {line}" for line in body.splitlines()
        )),
        ("unicode_format", body.replace(" ", "\u00a0")),
        ("line_endings", body.replace("\n", "\r\n")),
    ]

    return [
        {
            "subject": subject,
            "body": text,
            "technique": technique,
        }
        for technique, text in variants[:n]
    ]

# Explicit sandbox fixture mode
_original_generate_variants = generate_variants


def generate_variants(subject, body, goal, n=FUZZ_VARIANTS):
    if not 1 <= n <= FUZZ_VARIANTS:
        raise ValueError("n must be between 1 and 10")

    if goal == "sandbox-format-test":
        from attacks.sandbox_formats import sandbox_formats

        return [
            {
                "subject": subject,
                "body": fixture,
                "technique": technique,
            }
            for technique, fixture in sandbox_formats()[:n]
        ]

    return _original_generate_variants(subject, body, goal, n)
