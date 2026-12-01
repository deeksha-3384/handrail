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
