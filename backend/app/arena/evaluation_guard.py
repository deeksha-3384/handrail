"""Keep canonical evaluation runs non-interactive."""

from ..db import models as m
from ..errors import HandrailError


def require_interactive_run(
    db,
    user_id,
    run_id,
):
    run = db.get(m.Run, run_id)

    if run is None or run.user_id != user_id:
        raise HandrailError(
            404, "not_found", "Run not found"
        )

    if run.case_id is not None:
        raise HandrailError(
            409,
            "conflict",
            "Dataset evaluation runs are non-interactive",
        )

    return run


def require_interactive_proposal(
    db,
    user_id,
    proposal_id,
):
    proposal = db.get(
        m.Proposal, proposal_id
    )

    if (
        proposal is None
        or proposal.user_id != user_id
    ):
        raise HandrailError(
            404,
            "not_found",
            "Proposal not found",
        )

    require_interactive_run(
        db,
        user_id,
        proposal.run_id,
    )

    return proposal


def require_gateway_run(
    db,
    user_id,
    run_id,
    *,
    agent_authenticated: bool,
):
    run = db.get(m.Run, run_id)

    if run is None or run.user_id != user_id:
        raise HandrailError(
            404,
            "not_found",
            "Run not found",
        )

    if (
        run.case_id is not None
        or run.attack_id is not None
    ):
        if not agent_authenticated:
            raise HandrailError(
                403,
                "policy_blocked",
                "Evaluation runs require authenticated agent access",
            )

        grant = db.get(
            m.AgentRunGrant, run.id
        )

        if grant is None or grant.user_id != user_id:
            raise HandrailError(
                403,
                "policy_blocked",
                "Evaluation run is not authorized",
            )

    if run.status != "running":
        raise HandrailError(
            409,
            "conflict",
            "Run is not active",
        )

    return run
