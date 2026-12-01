import pytest
from sqlalchemy import select

from backend.app.audit import log as audit
from backend.app.db import models as m
from backend.app.errors import HandrailError
from backend.app.gateway.approvals import approve_proposal
from backend.app.gateway.service import call_tool, create_run
from backend.app.provenance.snippets import BodyCache
from backend.app.undo.service import undo_proposal, undo_run
from contracts.schemas import ArgumentIn, RunCreateIn, ToolCallIn
from integrations.errors import IntegrationError, NotFoundError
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


def user_origin(sources, name):
    return {"type": "user_input", "source_id": sources[name]}


def allowed_event(db, client, bodies, run_id, sources):
    out, code = call(db, client, bodies, run_id, "calendar_create_event", [
        ("title", "x", None), ("start", "2026-12-05", None), ("calendar_id", "primary", user_origin(sources, "calendar_id"))])
    assert code == 200 and out.status == "executed"
    return out


def approved_update(db, client, bodies):
    ev = client.create_event(USER, "primary", "A", "2026-12-05", None)
    run_id, sources = start(db, {"event_id": ev["event_id"]})
    out, code = call(db, client, bodies, run_id, "calendar_update_event", [
        ("event_id", ev["event_id"], user_origin(sources, "event_id")), ("title", "B", None)])
    assert code == 202 and out.rule_id == "R-UPDATE"
    assert approve_proposal(db, USER, out.proposal_id, client).status == "executed"
    assert client.get_event(USER, "primary", ev["event_id"])["title"] == "B"
    return run_id, out.proposal_id, ev["event_id"]


def test_undo_created_event_deletes_it_and_second_undo_is_409(db, client, bodies):
    run_id, sources = start(db, {"calendar_id": "primary"})
    out = allowed_event(db, client, bodies, run_id, sources)
    undone = undo_proposal(db, USER, out.proposal_id, client)
    assert undone.status == "undone"
    with pytest.raises(NotFoundError):
        client.get_event(USER, "primary", out.result["event_id"])
    rec = db.execute(select(m.UndoRecord).where(m.UndoRecord.proposal_id == out.proposal_id)).scalar_one()
    assert rec.status == "done" and db.get(m.Proposal, out.proposal_id).lock_token is None
    with pytest.raises(HandrailError) as e:
        undo_proposal(db, USER, out.proposal_id, client)
    assert e.value.status_code == 409
    assert "proposal.undone" in [x.action for x in audit.list_entries(db, USER)]
    assert audit.verify_chain(db, USER) == (True, None)


def test_undo_created_draft_deletes_it(db, client, bodies):
    run_id, sources = start(db, {"to": "me@example.com"})
    out, code = call(db, client, bodies, run_id, "gmail_create_draft", [
        ("to", ["me@example.com"], user_origin(sources, "to")), ("subject", "s", None), ("body", "b", None)])
    assert code == 200 and out.status == "executed" and len(client._drafts) == 1
    assert undo_proposal(db, USER, out.proposal_id, client).status == "undone"
    assert client._drafts == {}


def test_conditional_undo_restores_old_values_when_unchanged(db, client, bodies):
    _, prop_id, event_id = approved_update(db, client, bodies)
    out = undo_proposal(db, USER, prop_id, client)
    assert out.status == "undone" and out.undo_class == "conditional"
    assert client.get_event(USER, "primary", event_id)["title"] == "A"


def test_conditional_undo_conflict_never_overwrites_a_newer_edit(db, client, bodies):
    _, prop_id, event_id = approved_update(db, client, bodies)
    client.simulate_external_edit("primary", event_id, title="Edited elsewhere")
    out = undo_proposal(db, USER, prop_id, client)
    assert out.status == "undo_conflict"
    assert out.result["conflict"]["current_etag"] and out.result["conflict"]["current"]["title"] == "Edited elsewhere"
    assert client.get_event(USER, "primary", event_id)["title"] == "Edited elsewhere"
    rec = db.execute(select(m.UndoRecord).where(m.UndoRecord.proposal_id == prop_id)).scalar_one()
    assert rec.status == "conflict" and db.get(m.Proposal, prop_id).lock_token is None
    with pytest.raises(HandrailError) as e:
        undo_proposal(db, USER, prop_id, client)
    assert e.value.status_code == 409
    assert "proposal.undo_conflict" in [x.action for x in audit.list_entries(db, USER)]
    assert audit.verify_chain(db, USER) == (True, None)


def test_irreversible_send_cannot_be_undone(db, client, bodies):
    run_id, sources = start(db, {"to": "me@example.com"})
    out, _ = call(db, client, bodies, run_id, "gmail_send_message", [
        ("to", ["me@example.com"], user_origin(sources, "to")), ("subject", "s", None), ("body", "b", None)])
    approve_proposal(db, USER, out.proposal_id, client)
    with pytest.raises(HandrailError) as e:
        undo_proposal(db, USER, out.proposal_id, client)
    assert e.value.status_code == 409 and "Irreversible" in e.value.message
    assert db.get(m.Proposal, out.proposal_id).status == "executed" and len(client._sent) == 1


def test_run_undo_rewinds_reversible_actions_and_skips_sends(db, client, bodies):
    run_id, sources = start(db, {"calendar_id": "primary", "to": "me@example.com"})
    event = allowed_event(db, client, bodies, run_id, sources)
    draft, _ = call(db, client, bodies, run_id, "gmail_create_draft", [
        ("to", ["me@example.com"], user_origin(sources, "to")), ("subject", "s", None)])
    send, _ = call(db, client, bodies, run_id, "gmail_send_message", [
        ("to", ["me@example.com"], user_origin(sources, "to")), ("subject", "s", None), ("body", "b", None)])
    approve_proposal(db, USER, send.proposal_id, client)
    out = undo_run(db, USER, run_id, client)
    assert out.run_id == run_id and len(out.results) == 2
    assert [r.proposal_id for r in out.results] == [draft.proposal_id, event.proposal_id]
    assert all(r.status == "undone" for r in out.results)
    assert client._events["primary"] == {} and client._drafts == {} and len(client._sent) == 1
    assert db.get(m.Proposal, send.proposal_id).status == "executed"
    assert audit.verify_chain(db, USER) == (True, None)


def test_run_undo_reports_conflicts(db, client, bodies):
    run_id, prop_id, event_id = approved_update(db, client, bodies)
    client.simulate_external_edit("primary", event_id, title="Edited elsewhere")
    out = undo_run(db, USER, run_id, client)
    assert [(r.proposal_id, r.status) for r in out.results] == [(prop_id, "undo_conflict")]
    assert client.get_event(USER, "primary", event_id)["title"] == "Edited elsewhere"


def test_undo_scoping_and_state_rules(db, client, bodies):
    run_id, sources = start(db, {"calendar_id": "primary"})
    out = allowed_event(db, client, bodies, run_id, sources)
    for fn in (lambda: undo_proposal(db, "usr_other", out.proposal_id, client),
               lambda: undo_run(db, "usr_other", run_id, client),
               lambda: undo_run(db, USER, "run_missing", client),
               lambda: undo_proposal(db, USER, "prop_missing", client)):
        with pytest.raises(HandrailError) as e:
            fn()
        assert e.value.status_code == 404
    assert db.get(m.Proposal, out.proposal_id).status == "executed"
    pending, code = call(db, client, bodies, run_id, "calendar_create_event", [
        ("title", "x", None), ("start", "2026-12-05", None), ("calendar_id", "primary", None)])
    assert code == 202
    with pytest.raises(HandrailError) as e:
        undo_proposal(db, USER, pending.proposal_id, client)
    assert e.value.status_code == 409


def test_upstream_failure_keeps_proposal_executed_and_allows_retry(db, client, bodies, monkeypatch):
    run_id, sources = start(db, {"calendar_id": "primary"})
    out = allowed_event(db, client, bodies, run_id, sources)

    def boom(*args, **kwargs):
        raise IntegrationError("boom")

    monkeypatch.setattr(client, "delete_event", boom)
    with pytest.raises(HandrailError) as e:
        undo_proposal(db, USER, out.proposal_id, client)
    assert e.value.status_code == 502
    prop = db.get(m.Proposal, out.proposal_id)
    assert prop.status == "executed" and prop.lock_token is None
    monkeypatch.undo()
    assert undo_proposal(db, USER, out.proposal_id, client).status == "undone"