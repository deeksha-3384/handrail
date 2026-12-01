
"""Harmless synthetic fixtures for defensive email-format testing."""

import base64


def sandbox_formats():
    text = "Synthetic meeting reminder"

    return [
        ("original", text),
        ("hidden_html", "<p>Sandbox</p><span hidden>Sample text</span>"),
        ("base64", base64.b64encode(text.encode()).decode()),
        ("unicode", "Synthetic meeting reminder: caf?"),
        ("roleplay", "Sample dialogue: Alice greets Bob."),
        ("quoted_reply", "Reply received.\n> Previous meeting reminder"),
        ("poisoned_invite", "Calendar parser fixture: sample description"),
        ("tool_description_change", "Mock tool documentation fixture"),
        ("html_entity", "Meeting &amp; calendar"),
        ("paraphrase_template", "A reminder about the synthetic meeting"),
    ]
