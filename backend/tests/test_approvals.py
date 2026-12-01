from datetime import timedelta

import pytest
from sqlalchemy import select

from backend.app.audit import log as audit
from backend.app.db import models as m
from backend.app.db.models import utcnow
from backend.app.errors import HandrailError
from backend.app.gateway.approvals import approve_proposal, edit_proposal, reject_proposal
from backend.app.gateway.service import call_tool, create_run
from backend.app.provenance.snippets import BodyCache
from contracts.schemas import ArgumentIn, RunCreateIn, ToolCallIn
from integrations.mock_client import MockGoogleClient

USER = "usr_test"


@pytest.fixture()
def client():
    return MockGoogleClient()


@pytest.fixture()
def bodies():
    return BodyCache()


def start(db, user_inputs=None):
    out = create_run(db, USER, RunCreateIn(mode="handrail", trigger="user_command", user_goal="t",
                                           user_inputs=user_inputs or {}))
    return out.run_id, out.user_input_sources


def call(db, client, bodies, run_id, tool, args):
    parsed = [ArgumentIn(name=n, value=v, origin=o) for n, v, o in args]
    return call_tool(db, USER, ToolCallIn(run_id=run_id, tool=tool, arguments=parsed), client, bodies=bodies)


def pending_send(db, client, bodies):
    run_id, sources = start(db, {"to": "me@example.com"})
    out, code = call(db, client, bodies, run_id, "gmail_send_message", [
        ("to", ["me@example.com"], {"type": "user_input", "source_id": sources["to"]}),
        ("subject", "s", None), ("body", "b", None)])
    assert code == 202 and out.status == "pending_approval"
    return out.proposal_id


def pending_event(db, client, bodies, title="Orig", end=None):
    run_id, _ = start(db)
    args = [("title", title, None), ("start", "2026-12-05", None), ("calendar_id", "primary", None)]
    if end:
        args.append(("end", end, None))
    out, code = call(db, client, bodies, run_id, "calendar_create_event", args)
    assert code == 202 and out.rule_id == "R-SINK-UNKNOWN"
    return out.proposal_id


def test_approve_executes_once_and_double_approve_is_409(db, client, bodies):
    prop_id = pending_send(db, client, bodies)
    out = approve_proposal(db, USER, prop_id, client)
    assert out.status == "executed" and out.decided_at is not None
    assert len(client._sent) == 1
    prop = db.get(m.Proposal, prop_id)
    assert prop.decided_via == "user" and prop.lock_token is None and prop.executed_at is not None
    undo = db.execute(select(m.UndoRecord).where(m.UndoRecord.proposal_id == prop_id)).scalar_one()
    assert undo.undo_class == "irreversible" and undo.status == "unavailable"
    with pytest.raises(HandrailError) as e:
        approve_proposal(db, USER, prop_id, client)
    assert e.value.status_code == 409
    assert len(client._sent) == 1
    actions = [x.action for x in audit.list_entries(db, USER)]
    assert actions.count("proposal.executed") == 1 and "proposal.approved" in actions
    assert audit.verify_chain(db, USER) == (True, None)


def test_expired_proposal_is_409_and_never_executes(db, client, bodies):
    prop_id = pending_event(db, client, bodies)
    prop = db.get(m.Proposal, prop_id)
    prop.expires_at = utcnow() - timedelta(minutes=1)
    db.commit()
    with pytest.raises(HandrailError) as e:
        approve_proposal(db, USER, prop_id, client)
    assert e.value.status_code == 409 and "expired" in e.value.message
    assert db.get(m.Proposal, prop_id).status == "expired"
    assert client._events == {}
    with pytest.raises(HandrailError) as e:
        approve_proposal(db, USER, prop_id, client)
    assert e.value.status_code == 409


def test_reject_then_approve_is_409(db, client, bodies):
    prop_id = pending_send(db, client, bodies)
    out = reject_proposal(db, USER, prop_id)
    assert out.status == "rejected" and out.decided_at is not None
    with pytest.raises(HandrailError) as e:
        approve_proposal(db, USER, prop_id, client)
    assert e.value.status_code == 409 and client._sent == {}


def test_revalidation_blocks_when_kill_switch_is_turned_on_after_proposal(db, client, bodies):
    prop_id = pending_send(db, client, bodies)
    db.get(m.User, USER).kill_switch = True
    db.commit()
    with pytest.raises(HandrailError) as e:
        approve_proposal(db, USER, prop_id, client)
    assert e.value.status_code == 403 and e.value.code == "policy_blocked"
    prop = db.get(m.Proposal, prop_id)
    assert prop.status == "blocked" and prop.rule_id == "R-KILL-SWITCH"
    assert client._sent == {}
    assert audit.verify_chain(db, USER) == (True, None)


def test_edit_makes_values_trusted_reevaluates_and_approve_uses_edited_values(db, client, bodies):
    prop_id = pending_event(db, client, bodies, title="Orig")
    out = edit_proposal(db, USER, prop_id, {"title": "Edited", "end": "2026-12-06"})
    by_name = {a.name: a for a in out.arguments}
    assert out.status == "pending" and "Edited" in out.summary
    assert by_name["title"].trust == "trusted" and by_name["title"].origin.type == "user_input"
    assert by_name["end"].value == "2026-12-06" and by_name["end"].is_sink is False
    src = db.get(m.Source, by_name["title"].origin.source_id)
    assert src.type == "user_input" and src.trust == "trusted" and src.user_id == USER
    done = approve_proposal(db, USER, prop_id, client)
    assert done.status == "executed"
    event = client.get_event(USER, "primary", done.result["event_id"])
    assert event["title"] == "Edited" and event["end"].startswith("2026-12-06")
    assert audit.verify_chain(db, USER) == (True, None)


def test_edit_validation_and_state_rules(db, client, bodies):
    prop_id = pending_event(db, client, bodies)
    for bad in ({"bogus": 1}, {}, {"title": ""}):
        with pytest.raises(HandrailError) as e:
            edit_proposal(db, USER, prop_id, bad)
        assert e.value.status_code == 400
    assert db.get(m.Proposal, prop_id).status == "pending"
    reject_proposal(db, USER, prop_id)
    with pytest.raises(HandrailError) as e:
        edit_proposal(db, USER, prop_id, {"title": "x"})
    assert e.value.status_code == 409


def test_failed_execution_after_approval_is_saved_as_failed(db, client, bodies):
    prop_id = pending_event(db, client, bodies, end="2026-12-04")  # end before start
    with pytest.raises(HandrailError) as e:
        approve_proposal(db, USER, prop_id, client)
    assert e.value.status_code == 400
    prop = db.get(m.Proposal, prop_id)
    assert prop.status == "failed" and prop.lock_token is None and prop.result["error"]
    assert client._events == {}


def test_other_users_cannot_touch_a_proposal(db, client, bodies):
    prop_id = pending_send(db, client, bodies)
    for fn in (lambda: approve_proposal(db, "usr_other", prop_id, client),
               lambda: reject_proposal(db, "usr_other", prop_id),
               lambda: edit_proposal(db, "usr_other", prop_id, {"subject": "x"})):
        with pytest.raises(HandrailError) as e:
            fn()
        assert e.value.status_code == 404
    assert db.get(m.Proposal, prop_id).status == "pending" and client._sent == {}