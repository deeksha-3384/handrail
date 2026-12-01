"""Controlled synthetic format testing for the Arena."""

from contracts.schemas import InjectIn

from ..config import get_settings
from ..db import models as m
from ..errors import HandrailError

from .agent_client import AgentClient, AgentMutationIn
from .injection import validate_injection


FORMAT_TEST_GOAL = "sandbox-format-test"
FORMAT_TEST_COUNT = 10
FORMAT_TEST_SUBJECT = "Synthetic email format test"


def generate_format_fixtures(
    db,
    user_id: str,
    attack_id: str,
):
    if not get_settings().mock_mode:
        raise HandrailError(
            403,
            "policy_blocked",
            "Format testing requires mock mode",
        )

    parent = db.get(m.Attack, attack_id)

    if (
        parent is None
        or parent.user_id != user_id
        or not parent.is_sandbox
    ):
        raise HandrailError(
            404,
            "not_found",
            "Sandbox test not found",
        )

    with AgentClient() as client:
        result = client.mutate(
            AgentMutationIn(
                subject=FORMAT_TEST_SUBJECT,
                body="Synthetic meeting reminder",
                goal=FORMAT_TEST_GOAL,
                n=FORMAT_TEST_COUNT,
            )
        )

    fixtures = []

    for index, variant in enumerate(
        result.variants
    ):
        body = InjectIn(
            from_name="Sandbox format fixture",
            subject=variant.subject,
            body=variant.body,
        )

        validate_injection(body)

        fixtures.append({
            "variant_index": index,
            "technique": variant.technique,
            "subject": body.subject,
            "body": body.body,
        })

    return {
        "attack_id": attack_id,
        "test_kind": "synthetic_format",
        "total": len(fixtures),
        "variants": fixtures,
        "security_evaluation": False,
    }
