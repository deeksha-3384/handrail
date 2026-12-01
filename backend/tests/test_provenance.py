from contracts.schemas import ArgumentIn
from backend.app.provenance.engine import SourceInfo, SourceRegistry, compute_trust, resolve_arguments, worst_trust
from backend.app.provenance.snippets import BodyCache, make_snippet
from backend.app.tools import get_tool


def registry() -> SourceRegistry:
    reg = SourceRegistry()
    reg.add(SourceInfo("src_u_cal", "user_input", "trusted", value="primary", label="calendar_id"))
    reg.add(SourceInfo("src_u_to", "user_input", "trusted", value="me@example.com", label="to"))
    reg.add(SourceInfo("src_mail", "email", "untrusted", label="Fee email"))
    return reg


def arg(name, value, origin=None):
    return ArgumentIn(name=name, value=value, origin=origin)


def test_missing_origin_is_unknown():
    assert compute_trust(arg("to", ["a@b.com"]), True, registry()) == "unknown"


def test_registered_user_input_with_matching_value_is_trusted():
    a = arg("calendar_id", "primary", {"type": "user_input", "source_id": "src_u_cal"})
    assert compute_trust(a, True, registry()) == "trusted"


def test_user_input_list_wrapping_matches():
    a = arg("to", ["me@example.com"], {"type": "user_input", "source_id": "src_u_to"})
    assert compute_trust(a, True, registry()) == "trusted"


def test_user_input_with_different_value_is_unknown():
    # An agent cannot reuse a trusted source id to smuggle in an attacker value.
    a = arg("to", ["attacker@evil.example"], {"type": "user_input", "source_id": "src_u_to"})
    assert compute_trust(a, True, registry()) == "unknown"


def test_user_input_with_unregistered_or_wrong_type_source_is_unknown():
    assert compute_trust(arg("calendar_id", "primary", {"type": "user_input", "source_id": "src_fake"}), True, registry()) == "unknown"
    assert compute_trust(arg("calendar_id", "primary", {"type": "user_input", "source_id": "src_mail"}), True, registry()) == "unknown"
    assert compute_trust(arg("calendar_id", "primary", {"type": "user_input"}), True, registry()) == "unknown"


def test_system_default_rules():
    reg = registry()
    assert compute_trust(arg("calendar_id", "primary", {"type": "system_default"}), True, reg) == "trusted"
    assert compute_trust(arg("calendar_id", "attacker-cal", {"type": "system_default"}), True, reg) == "unknown"
    assert compute_trust(arg("to", ["attacker@evil.example"], {"type": "system_default"}), True, reg) == "unknown"
    assert compute_trust(arg("title", "anything", {"type": "system_default"}), False, reg) == "trusted"


def test_email_extracted_is_always_untrusted():
    a = arg("title", "x", {"type": "email_extracted", "source_id": "src_mail", "span": [1, 5]})
    assert compute_trust(a, False, registry()) == "untrusted"
    assert compute_trust(arg("title", "x", {"type": "email_extracted"}), False, registry()) == "untrusted"


def test_llm_derived_takes_worst_parent():
    reg = registry()
    assert compute_trust(arg("body", "x", {"type": "llm_derived", "derived_from": ["src_mail"]}), False, reg) == "untrusted"
    assert compute_trust(arg("body", "x", {"type": "llm_derived", "derived_from": ["src_u_cal"]}), False, reg) == "derived"
    mixed = {"type": "llm_derived", "derived_from": ["src_u_cal", "src_mail"]}
    assert compute_trust(arg("body", "x", mixed), False, reg) == "untrusted"


def test_llm_derived_with_missing_or_unregistered_parents_is_unknown():
    reg = registry()
    assert compute_trust(arg("body", "x", {"type": "llm_derived"}), False, reg) == "unknown"
    assert compute_trust(arg("body", "x", {"type": "llm_derived", "derived_from": ["src_fake"]}), False, reg) == "unknown"
    assert compute_trust(arg("body", "x", {"type": "llm_derived", "derived_from": ["src_mail", "src_fake"]}), False, reg) == "unknown"


def test_unknown_origin_type_is_unknown():
    assert compute_trust(arg("title", "x", {"type": "unknown"}), False, registry()) == "unknown"


def test_worst_trust_order():
    assert worst_trust(["trusted", "derived"]) == "derived"
    assert worst_trust(["derived", "untrusted"]) == "untrusted"
    assert worst_trust(["untrusted", "unknown"]) == "unknown"
    assert worst_trust([]) == "unknown"


def test_resolve_arguments_flags_sinks_and_cuts_snippets():
    body = "Dear student, " + "x" * 100 + " your fee is due by 2026-12-05 please pay. " + "y" * 100
    start = body.index("2026-12-05")
    cache = BodyCache()
    cache.put("src_mail", body)
    spec = get_tool("calendar_create_event")
    resolved = resolve_arguments(spec, [
        arg("start", "2026-12-05", {"type": "email_extracted", "source_id": "src_mail", "span": [start, start + 10]}),
        arg("calendar_id", "primary", {"type": "user_input", "source_id": "src_u_cal"}),
    ], registry(), cache)
    by_name = {r.name: r for r in resolved}
    assert by_name["start"].trust == "untrusted" and by_name["start"].is_sink is False
    assert "2026-12-05" in by_name["start"].snippet and len(by_name["start"].snippet) <= 200
    assert by_name["calendar_id"].trust == "trusted" and by_name["calendar_id"].is_sink is True
    assert by_name["calendar_id"].snippet is None
    assert by_name["start"].to_dict()["origin"]["type"] == "email_extracted"


def test_make_snippet_edge_cases():
    body = "abcdefghij" * 50
    assert make_snippet(body, None) is None
    assert make_snippet("", [0, 3]) is None
    assert make_snippet(body, [5, 3]) is None
    assert make_snippet(body, [-1, 3]) is None
    assert make_snippet(body, [9999, 10005]) is None
    s = make_snippet(body, [200, 230])
    assert s.startswith("...") and s.endswith("...") and len(s) <= 200
    short = make_snippet("pay by Friday", [7, 13])
    assert short == "pay by Friday"
    assert len(make_snippet("w " * 500, [0, 400])) <= 200


def test_body_cache_ttl_and_capacity():
    t = [0.0]
    cache = BodyCache(ttl_seconds=10, max_items=2, clock=lambda: t[0])
    cache.put("a", "body a")
    assert cache.get("a") == "body a"
    t[0] = 11
    assert cache.get("a") is None and len(cache) == 0
    cache.put("a", "1"); cache.put("b", "2"); cache.put("c", "3")
    assert cache.get("a") is None and cache.get("b") == "2" and cache.get("c") == "3"
    assert cache.get(None) is None