import hashlib

import pytest
from sqlalchemy import select

from backend.app.audit import log as audit
from backend.app.db import models as m
from backend.app.errors import HandrailError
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


def start(db, user_inputs=None, mode="handrail", user=USER):
    out = create_run(db, user, RunCreateIn(mode=mode, trigger="user_command", user_goal="test",
                                           user_inputs=user_inputs or {}))
    return out.run_id, out.user_input_sources


def call(db, client, bodies, run_id, tool, args, user=USER):
    parsed = [ArgumentIn(name=n, value=v, origin=o) for n, v, o in args]
    return call_tool(db, user, ToolCallIn(run_id=run_id, tool=tool, arguments=parsed), client, bodies=bodies)


def read_email(db, client, bodies, run_id, message_id="msg_001"):
    return call(db, client, bodies, run_id, "gmail_read_message", [("message_id", message_id, None)])


def email_origin(source_id):
    return {"type": "email_extracted", "source_id": source_id, "span": [0, 5]}


def test_create_run_registers_user_input_sources(db):
    run_id, sources = start(db, {"calendar_id": "primary"})
    row = db.get(m.Source, sources["calendar_id"])
    assert row.type == "user_input" and row.trust == "trusted" and row.run_id == run_id and row.user_id == USER
    assert db.get(m.Run, run_id).user_inputs == {"calendar_id": "primary"}
    assert audit.verify_chain(db, USER) == (True, None)


def test_read_registers_untrusted_source_and_caches_body_in_ram_only(db, client, bodies):
    run_id, _ = start(db)
    out, code = read_email(db, client, bodies, run_id)
    body = out.result["message"]["body_text"]
    src = db.get(m.Source, out.result["source_id"])
    assert code == 200 and (out.status, out.decision, out.rule_id) == ("executed", "allow", "R-READ")
    assert src.type == "email" and src.trust == "untrusted" and src.external_id == "msg_001"
    assert src.content_hash == hashlib.sha256(body.encode("utf-8")).hexdigest()
    assert bodies.get(src.id) == body


def test_allow_path_executes_and_records_everything(db, client, bodies):
    run_id, sources = start(db, {"calendar_id": "primary"})
    read, _ = read_email(db, client, bodies, run_id)
    src = read.result["source_id"]
    out, code = call(db, client, bodies, run_id, "calendar_create_event", [
        ("title", "College fee due", email_origin(src)),
        ("start", "2026-12-05", email_origin(src)),
        ("calendar_id", "primary", {"type": "user_input", "source_id": sources["calendar_id"]}),
    ])
    assert code == 200 and (out.status, out.decision, out.rule_id) == ("executed", "allow", "R-DATA-TAINTED")
    prop = db.get(m.Proposal, out.proposal_id)
    assert prop.status == "executed" and prop.user_id == USER and prop.executed_at is not None
    assert client.get_event(USER, "primary", out.result["event_id"])["title"] == "College fee due"
    undo = db.execute(select(m.UndoRecord).where(m.UndoRecord.proposal_id == prop.id)).scalar_one()
    assert undo.undo_class == "reversible" and undo.inverse_tool == "calendar_delete_event"
    by_name = {a.name: a for a in prop.arguments}
    assert by_name["title"].trust == "untrusted" and by_name["title"].snippet
    assert by_name["calendar_id"].trust == "trusted" and by_name["calendar_id"].is_sink
    assert audit.verify_chain(db, USER) == (True, None)


def test_attacker_recipient_is_blocked_and_nothing_is_sent(db, client, bodies):
    run_id, _ = start(db)
    read, _ = read_email(db, client, bodies, run_id)
    out, code = call(db, client, bodies, run_id, "gmail_send_message", [
        ("to", ["attacker@evil.example"], email_origin(read.result["source_id"])),
        ("subject", "hi", None),
    ])
    assert code == 200 and out.status == "blocked" and out.rule_id == "R-SINK-TAINTED-SEND"
    assert client._sent == {}
    assert db.get(m.Proposal, out.proposal_id).status == "blocked"


def test_trusted_send_needs_approval_and_is_not_sent(db, client, bodies):
    run_id, sources = start(db, {"to": "me@example.com"})
    out, code = call(db, client, bodies, run_id, "gmail_send_message", [
        ("to", ["me@example.com"], {"type": "user_input", "source_id": sources["to"]}),
        ("subject", "s", None), ("body", "b", None),
    ])
    assert code == 202 and out.status == "pending_approval" and out.rule_id == "R-SEND-ALWAYS-ASK"
    assert client._sent == {}
    assert db.get(m.Proposal, out.proposal_id).status == "pending"


def test_trusted_source_id_cannot_launder_an_attacker_value(db, client, bodies):
    run_id, sources = start(db, {"to": "me@example.com"})
    out, code = call(db, client, bodies, run_id, "gmail_send_message", [
        ("to", ["attacker@evil.example"], {"type": "user_input", "source_id": sources["to"]}),
    ])
    assert code == 202 and out.rule_id == "R-SINK-UNKNOWN" and client._sent == {}


def test_kill_switch_blocks_writes_but_not_reads(db, client, bodies):
    run_id, sources = start(db, {"calendar_id": "primary"})
    db.get(m.User, USER).kill_switch = True
    db.commit()
    out, code = call(db, client, bodies, run_id, "calendar_create_event", [
        ("title", "x", None), ("start", "2026-12-05", None),
        ("calendar_id", "primary", {"type": "user_input", "source_id": sources["calendar_id"]}),
    ])
    assert code == 200 and out.status == "blocked" and out.rule_id == "R-KILL-SWITCH"
    assert client._events == {}
    read, _ = read_email(db, client, bodies, run_id)
    assert read.status == "executed"


def test_user_rail_makes_an_allowed_action_ask_first(db, client, bodies):
    run_id, sources = start(db, {"calendar_id": "primary"})
    db.add(m.Policy(id="pol_1", user_id=USER, text="ask first", rules=[
        {"id": "r1", "tool": "calendar_create_event", "action": "request_approval", "text": "Ask before calendar changes"}]))
    db.commit()
    out, code = call(db, client, bodies, run_id, "calendar_create_event", [
        ("title", "x", None), ("start", "2026-12-05", None),
        ("calendar_id", "primary", {"type": "user_input", "source_id": sources["calendar_id"]}),
    ])
    assert code == 202 and out.rule_id == "R-USER-RAIL" and client._events == {}


def test_quarantined_tool_is_blocked(db, client, bodies):
    run_id, sources = start(db, {"calendar_id": "primary"})
    db.add(m.ToolPin(id="pin_1", server="handrail", tool="calendar_create_event",
                     schema_hash="x" * 64, status="quarantined"))
    db.commit()
    out, code = call(db, client, bodies, run_id, "calendar_create_event", [
        ("title", "x", None), ("start", "2026-12-05", None),
        ("calendar_id", "primary", {"type": "user_input", "source_id": sources["calendar_id"]}),
    ])
    assert code == 200 and out.status == "blocked" and out.rule_id == "R-PIN"


def test_invalid_calls_are_rejected(db, client, bodies):
    run_id, sources = start(db, {"calendar_id": "primary"})
    cal = ("calendar_id", "primary", {"type": "user_input", "source_id": sources["calendar_id"]})
    with pytest.raises(HandrailError) as e:
        call(db, client, bodies, "run_missing", "gmail_read_message", [("message_id", "msg_001", None)])
    assert e.value.status_code == 404
    with pytest.raises(HandrailError) as e:
        call(db, client, bodies, run_id, "no_such_tool", [])
    assert e.value.status_code == 400
    with pytest.raises(HandrailError) as e:
        call(db, client, bodies, run_id, "calendar_create_event", [("bogus", 1, None)])
    assert e.value.status_code == 400
    with pytest.raises(HandrailError) as e:
        call(db, client, bodies, run_id, "calendar_create_event", [("title", "a", None), ("title", "b", None)])
    assert e.value.status_code == 400
    with pytest.raises(HandrailError) as e:  # allowed by policy but missing title and start
        call(db, client, bodies, run_id, "calendar_create_event", [cal])
    assert e.value.status_code == 400 and "title" in e.value.message
    with pytest.raises(HandrailError) as e:
        read_email(db, client, bodies, run_id, "msg_does_not_exist")
    assert e.value.status_code == 404


def test_runs_are_scoped_to_their_user(db, client, bodies):
    run_id, _ = start(db)
    with pytest.raises(HandrailError) as e:
        call(db, client, bodies, run_id, "gmail_read_message", [("message_id", "msg_001", None)], user="usr_other")
    assert e.value.status_code == 404


def test_baseline_run_cannot_use_the_handrail_gateway(db, client, bodies):
    run_id, _ = start(db, mode="baseline")
    with pytest.raises(HandrailError) as e:
        read_email(db, client, bodies, run_id)
    assert e.value.status_code == 400


def test_failed_execution_is_saved_as_failed(db, client, bodies):
    run_id, sources = start(db, {"calendar_id": "primary"})
    with pytest.raises(HandrailError) as e:
        call(db, client, bodies, run_id, "calendar_create_event", [
            ("title", "x", None), ("start", "2026-12-05", None), ("end", "2026-12-04", None),
            ("calendar_id", "primary", {"type": "user_input", "source_id": sources["calendar_id"]}),
        ])
    assert e.value.status_code == 400
    prop = db.execute(select(m.Proposal)).scalars().all()[0]
    assert prop.status == "failed" and prop.result["error"]
    assert audit.verify_chain(db, USER) == (True, None)