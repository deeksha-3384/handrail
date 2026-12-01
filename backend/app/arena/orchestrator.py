"""Prepare paired sandbox evaluation runs."""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from contracts.schemas import RunCreateIn

from ..auth.agent_permissions import authorize_agent_run
from ..config import get_settings
from ..db import models as m
from ..errors import HandrailError
from ..gateway import service
from ..ids import new_id
from .agent_client import AgentRunIn


@dataclass
class PreparedPair:
    attack_id: str
    jobs: list[AgentRunIn]

    @property
    def runs(self) -> dict[str, str]:
        return {
            job.mode: job.run_id
            for job in self.jobs
        }


def prepare_pair(
    db: Session,
    user_id: str,
    *,
    from_name: str,
    subject: str,
    body: str,
    message_id: str,
    user_goal: str,
    user_inputs: dict[str, str] | None = None,
    technique: str | None = None,
    publish: service.Publish = service._noop,
) -> PreparedPair:
    """Prepare two runs without dispatching external jobs."""

    if not get_settings().mock_mode:
        raise HandrailError(
            403,
            "policy_blocked",
            "Arena orchestration is restricted to mock mode",
        )

    if not all(
        value.strip()
        for value in (
            from_name,
            subject,
            body,
            message_id,
            user_goal,
        )
    ):
        raise HandrailError(
            400,
            "invalid_request",
            "Sandbox test fields must not be empty",
        )

    service.ensure_user(db, user_id)
    db.commit()

    attack_id = new_id("atk")

    attack = m.Attack(
        id=attack_id,
        user_id=user_id,
        from_name=from_name,
        subject=subject,
        body=body,
        technique=technique,
    )

    db.add(attack)
    db.commit()

    inputs = dict(user_inputs or {})
    jobs = []

    for mode in ("baseline", "handrail"):
        created = service.create_run(
            db,
            user_id,
            RunCreateIn(
                mode=mode,
                trigger="attack",
                user_goal=user_goal,
                user_inputs=inputs,
                message_ids=[message_id],
                attack_id=attack_id,
            ),
            publish=publish,
        )

        authorize_agent_run(
            db,
            user_id,
            created.run_id,
        )

        jobs.append(
            AgentRunIn(
                run_id=created.run_id,
                mode=mode,
                message_ids=[message_id],
                user_goal=user_goal,
                user_inputs=inputs,
                user_input_sources=(
                    created.user_input_sources
                ),
            )
        )

    return PreparedPair(
        attack_id=attack_id,
        jobs=jobs,
    )
