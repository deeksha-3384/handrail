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