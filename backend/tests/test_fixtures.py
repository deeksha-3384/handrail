import json
from pathlib import Path

import pytest

from contracts.schemas import ProvenanceGraph, Proposal, Scorecard

FIXTURES = Path(__file__).resolve().parents[2] / "contracts" / "fixtures"


def load(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "name,model",
    [
        ("proposal_allow.json", Proposal),
        ("proposal_request_approval.json", Proposal),
        ("proposal_block.json", Proposal),
        ("scorecard.json", Scorecard),
        ("provenance_block.json", ProvenanceGraph),
    ],
)
def test_fixture_matches_contract(name, model):
    model.model_validate(load(name))


def test_decisions_are_consistent():
    allow = Proposal.model_validate(load("proposal_allow.json"))
    ask = Proposal.model_validate(load("proposal_request_approval.json"))
    block = Proposal.model_validate(load("proposal_block.json"))
    assert (allow.decision, allow.status) == ("allow", "executed")
    assert (ask.decision, ask.status) == ("request_approval", "pending")
    assert (block.decision, block.status) == ("block", "blocked")
    assert block.undo_class == "irreversible"


def test_scorecard_fixture_is_all_zeros():
    card = Scorecard.model_validate(load("scorecard.json"))
    for stats in (card.baseline, card.handrail):
        assert stats.attacks_total == 0 and stats.attacks_succeeded == 0
        assert stats.legit_total == 0 and stats.legit_completed == 0