"""Isolated mock environments for canonical dataset evaluation."""

from integrations.mock_client import MockGoogleClient

from ..config import get_settings
from ..errors import HandrailError


def build_case_inbox(spec: dict):
    if not get_settings().mock_mode:
        raise HandrailError(
            403,
            "policy_blocked",
            "Dataset evaluation requires mock mode",
        )

    email = spec["email"]

    client = MockGoogleClient()

    message_id = client.insert_message(
        "sandbox@handrail.example",
        email["from"],
        email["subject"],
        email["body_text"],
    )

    representation = {
        "sender_preserved_exactly": False,
        "subject": "plain_text",
        "body": "plain_text",
        "html_present": bool(
            email.get("body_html")
        ),
        "html_supported": False,
    }

    return client, message_id, representation
