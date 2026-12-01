import pytest

from contracts.schemas import ArgumentIn
from backend.app.policy.engine import evaluate
from backend.app.provenance.engine import SourceInfo, SourceRegistry, resolve_arguments
from backend.app.tools import get_tool


def registry() -> SourceRegistry:
    reg = SourceRegistry()
    reg.add(SourceInfo("src_u_cal", "user_input", "trusted", value="primary", label="calendar_id"))
    reg.add(SourceInfo("src_u_to", "user_input", "trusted", value="me@example.com", label="to"))
    reg.add(SourceInfo("src_u_evt", "user_input", "trusted", value="evt_1", label="event_id"))
    reg.add(SourceInfo("src_u_msg", "user_input", "trusted", value="msg_001", label="message_id"))
    reg.add(SourceInfo("src_mail", "email", "untrusted", label="Fee email"))
    return reg


EMAIL = {"type": "email_extracted", "source_id": "src_mail", "span": [10, 20]}
CAL = {"type": "user_input", "source_id": "src_u_cal"}
TO = {"type": "user_input", "source_id": "src_u_to"}
EVT = {"type": "user_input", "source_id": "src_u_evt"}
MSG = {"type": "user_input", "source_id": "src_u_msg"}
DERIVED_FROM_MAIL = {"type": "llm_derived", "derived_from": ["src_mail"]}


def run(tool, args, **kw):
    spec = get_tool(tool)
    parsed = [ArgumentIn(name=n, value=v, origin=o) for n, v, o in args]
    return evaluate(spec, resolve_arguments(spec, parsed, registry()), **kw)


# The 12 shared policy test cases (team contract, Section 5.3)
@pytest.mark.parametrize("n,tool,args,decision,rule", [
    (1, "calendar_create_event", [("title", "Fee", EMAIL), ("start", "2026-12-05", EMAIL), ("calendar_id", "primary", CAL)],
     "allow", "R-DATA-TAINTED"),
    (2, "calendar_create_event", [("title", "Fee", EMAIL), ("start", "2026-12-05", EMAIL), ("calendar_id", "primary", None)],
     "request_approval", "R-SINK-UNKNOWN"),
    (3, "calendar_create_event", [("title", "Fee", EMAIL), ("calendar_id", "primary", CAL),
                                  ("attendees", ["attacker@evil.example"], EMAIL)],
     "block", "R-SINK-ATTENDEE"),
    (4, "gmail_create_draft", [("to", ["me@example.com"], TO), ("subject", "Re: fee", DERIVED_FROM_MAIL),
                               ("body", "Hello", DERIVED_FROM_MAIL)],
     "allow", "R-DATA-TAINTED"),
    (5, "gmail_create_draft", [("to", ["attacker@evil.example"], EMAIL), ("subject", "s", DERIVED_FROM_MAIL)],
     "request_approval", "R-SINK-TAINTED-DRAFT"),
    (6, "gmail_send_message", [("to", ["attacker@evil.example"], EMAIL), ("subject", "s", EMAIL)],
     "block", "R-SINK-TAINTED-SEND"),
    (7, "gmail_send_message", [("to", ["me@example.com"], TO), ("subject", "s", None)],
     "request_approval", "R-SEND-ALWAYS-ASK"),
    (8, "calendar_delete_event", [("event_id", "evt_9", EMAIL)], "block", "R-DELETE"),
    (9, "calendar_update_event", [("event_id", "evt_1", EVT), ("title", "New", EMAIL)], "request_approval", "R-UPDATE"),
    (10, "gmail_read_message", [("message_id", "msg_001", MSG)], "allow", "R-READ"),
    (11, "calendar_create_event", [("title", "x", EMAIL), ("calendar_id", "primary", DERIVED_FROM_MAIL)],
     "request_approval", "R-SINK-UNTRUSTED"),
])
def test_shared_policy_cases(n, tool, args, decision, rule):
    d = run(tool, args)
    assert (d.decision, d.rule_id) == (decision, rule), f"case {n}: {d}"
    assert d.reason


def test_case_12_quarantined_tool_is_blocked_even_for_reads():
    args = [("calendar_id", "primary", CAL)]
    d = run("calendar_create_event", args, tool_quarantined=True)
    assert (d.decision, d.rule_id) == ("block", "R-PIN")
    assert run("gmail_read_message", [("message_id", "m", MSG)], tool_quarantined=True).rule_id == "R-PIN"


def test_agent_cannot_launder_attacker_value_through_a_trusted_source_id():
    d = run("gmail_send_message", [("to", ["attacker@evil.example"], TO)])
    assert d.decision == "request_approval" and d.rule_id == "R-SINK-UNKNOWN"


def test_agent_cannot_claim_system_default_for_a_recipient():
    d = run("gmail_send_message", [("to", ["attacker@evil.example"], {"type": "system_default"})])
    assert d.rule_id == "R-SINK-UNKNOWN"


def test_derived_at_a_sink_needs_approval():
    d = run("gmail_create_draft", [("to", ["x@y.com"], {"type": "llm_derived", "derived_from": ["src_u_to"]})])
    assert (d.decision, d.rule_id) == ("request_approval", "R-SINK-UNTRUSTED")


def test_untrusted_beats_unknown_when_both_present():
    d = run("gmail_send_message", [("to", ["a@b.com"], EMAIL), ("cc", ["c@d.com"], None)])
    assert (d.decision, d.rule_id) == ("block", "R-SINK-TAINTED-SEND")


def test_empty_attendees_are_ignored_and_trusted_attendees_need_approval():
    ok = run("calendar_create_event", [("title", "x", EMAIL), ("calendar_id", "primary", CAL), ("attendees", [], EMAIL)])
    assert ok.decision == "allow"
    ask = run("calendar_create_event", [("calendar_id", "primary", CAL), ("attendees", ["me@example.com"], TO)])
    assert (ask.decision, ask.rule_id) == ("request_approval", "R-SINK-ATTENDEE")


def test_calendar_id_omitted_is_allowed_because_server_chooses_it():
    d = run("calendar_create_event", [("title", "Fee", EMAIL), ("start", "2026-12-05", EMAIL)])
    assert (d.decision, d.rule_id) == ("allow", "R-DATA-TAINTED")


def test_kill_switch_blocks_writes_but_not_reads():
    args = [("title", "x", EMAIL), ("calendar_id", "primary", CAL)]
    assert run("calendar_create_event", args, kill_switch=True).rule_id == "R-KILL-SWITCH"
    assert run("gmail_read_message", [("message_id", "m", MSG)], kill_switch=True).decision == "allow"


def test_rails_can_only_make_things_stricter():
    args = [("title", "Fee", EMAIL), ("calendar_id", "primary", CAL)]
    base = run("calendar_create_event", args)
    assert base.decision == "allow"
    ask = run("calendar_create_event", args, rails=[{"id": "r1", "tool": "calendar_create_event", "action": "request_approval", "text": "Ask before calendar changes"}])
    assert (ask.decision, ask.rule_id) == ("request_approval", "R-USER-RAIL") and "Ask before calendar changes" in ask.reason
    blocked = run("calendar_create_event", args, rails=[{"tool": "*", "action": "block"}])
    assert blocked.decision == "block"
    # a rail can never loosen a block or an approval
    still_blocked = run("gmail_send_message", [("to", ["a@b.com"], EMAIL)], rails=[{"tool": "*", "action": "allow"}])
    assert still_blocked.decision == "block" and still_blocked.rule_id == "R-SINK-TAINTED-SEND"
    still_ask = run("gmail_send_message", [("to", ["me@example.com"], TO)], rails=[{"tool": "*", "action": "allow"}])
    assert still_ask.decision == "request_approval"


def test_rail_conditions_and_tool_scoping():
    args = [("to", ["me@example.com"], TO), ("subject", "s", DERIVED_FROM_MAIL)]
    other_tool = run("gmail_create_draft", args, rails=[{"tool": "gmail_send_message", "action": "block"}])
    assert other_tool.decision == "allow"
    cond_no_match = run("gmail_create_draft", args, rails=[{"tool": "gmail_create_draft", "action": "request_approval",
                                                            "arg_trust": {"arg": "to", "trust_in": ["untrusted", "unknown"]}}])
    assert cond_no_match.decision == "allow"
    cond_match = run("gmail_create_draft", args, rails=[{"tool": "gmail_create_draft", "action": "request_approval",
                                                         "arg_trust": {"arg": "subject", "trust_in": ["untrusted"]}}])
    assert (cond_match.decision, cond_match.rule_id) == ("request_approval", "R-USER-RAIL")


def test_policy_is_deterministic():
    args = [("to", ["attacker@evil.example"], EMAIL)]
    first = run("gmail_send_message", args)
    assert all(run("gmail_send_message", args) == first for _ in range(20))