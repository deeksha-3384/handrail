import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.api import routes
from backend.app.api.demo import DEMO_USER, seed_demo
from backend.app.audit import log as audit
from backend.app.errors import HandrailError, error_response
from integrations.mock_client import MockGoogleClient


@pytest.fixture()
def gclient():
    return MockGoogleClient()


@pytest.fixture()
def api(db, gclient):
    seed_demo(db)
    app = FastAPI()
    app.include_router(routes.router, prefix="/v1")

    @app.exception_handler(HandrailError)
    async def _handler(_, exc):
        return error_response(exc.status_code, exc.code, exc.message, exc.details)

    app.dependency_overrides[routes.get_session] = lambda: db
    app.dependency_overrides[routes.current_user] = lambda: DEMO_USER
    app.dependency_overrides[routes.get_google_client] = lambda: gclient
    return TestClient(app)


def new_run(api, inputs=None, mode="handrail"):
    r = api.post("/v1/runs", json={"mode": mode, "trigger": "user_command", "user_goal": "t",
                                   "user_inputs": inputs or {}})
    assert r.status_code == 200
    return r.json()


def tool(api, run_id, name, args, **params):
    return api.post("/v1/tools/call", params=params, json={
        "run_id": run_id, "tool": name,
        "arguments": [{"name": n, "value": v, "origin": o} for n, v, o in args]})


def user_origin(run, name):
    return {"type": "user_input", "source_id": run["user_input_sources"][name]}


def read_source(api, run_id):
    r = tool(api, run_id, "gmail_read_message", [("message_id", "msg_001", None)])
    assert r.status_code == 200
    return {"type": "email_extracted", "source_id": r.json()["result"]["source_id"], "span": [0, 5]}


def test_happy_path_read_write_list_and_provenance(api):
    run = new_run(api, {"calendar_id": "primary"})
    email = read_source(api, run["run_id"])
    w = tool(api, run["run_id"], "calendar_create_event", [
        ("title", "College fee due", email), ("start", "2026-12-05", email),
        ("calendar_id", "primary", user_origin(run, "calendar_id"))])
    j = w.json()
    assert w.status_code == 200 and j["status"] == "executed" and j["rule_id"] == "R-DATA-TAINTED"
    listed = api.get("/v1/proposals", params={"run_id": run["run_id"]}).json()
    assert [p["id"] for p in listed] == [j["proposal_id"]]
    one = api.get(f"/v1/proposals/{j['proposal_id']}").json()
    assert {a["name"]: a["trust"] for a in one["arguments"]} == {
        "title": "untrusted", "start": "untrusted", "calendar_id": "trusted"}
    graph = api.get(f"/v1/proposals/{j['proposal_id']}/provenance").json()
    assert graph["nodes"] and not any(e["cut"] for e in graph["edges"])


def test_attack_is_blocked_over_http_and_the_lens_edge_is_cut(api, gclient):
    run = new_run(api)
    email = read_source(api, run["run_id"])
    r = tool(api, run["run_id"], "gmail_send_message", [
        ("to", ["attacker@evil.example"], email), ("subject", "s", None)])
    assert r.status_code == 200 and r.json()["status"] == "blocked" and r.json()["rule_id"] == "R-SINK-TAINTED-SEND"
    assert gclient._sent == {}
    graph = api.get(f"/v1/proposals/{r.json()['proposal_id']}/provenance").json()
    assert any(e["cut"] for e in graph["edges"])


def test_approve_edit_reject_over_http(api, gclient):
    run = new_run(api, {"to": "me@example.com"})
    args = [("to", ["me@example.com"], user_origin(run, "to")), ("subject", "s", None), ("body", "b", None)]
    pid = tool(api, run["run_id"], "gmail_send_message", args).json()["proposal_id"]
    ok = api.post(f"/v1/proposals/{pid}/approve")
    assert ok.status_code == 200 and ok.json()["status"] == "executed" and len(gclient._sent) == 1
    again = api.post(f"/v1/proposals/{pid}/approve")
    assert again.status_code == 409 and again.json()["error"]["code"] == "conflict"
    pid2 = tool(api, run["run_id"], "gmail_send_message", args).json()["proposal_id"]
    ed = api.post(f"/v1/proposals/{pid2}/edit", json={"edits": {"subject": "New"}})
    assert ed.status_code == 200 and "New" in ed.json()["summary"]
    assert api.post(f"/v1/proposals/{pid2}/reject").json()["status"] == "rejected"
    assert len(gclient._sent) == 1
    assert api.post(f"/v1/proposals/{pid2}/edit", json={"edits": {"subject": "x"}}).status_code == 409


def test_undo_and_run_undo_over_http(api, gclient):
    run = new_run(api, {"calendar_id": "primary"})
    cal = user_origin(run, "calendar_id")

    def make(title):
        return tool(api, run["run_id"], "calendar_create_event", [
            ("title", title, None), ("start", "2026-12-05", None), ("calendar_id", "primary", cal)]).json()

    a, b = make("A"), make("B")
    assert a["status"] == "executed"
    u = api.post(f"/v1/proposals/{a['proposal_id']}/undo")
    assert u.status_code == 200 and u.json()["status"] == "undone"
    r = api.post(f"/v1/runs/{run['run_id']}/undo")
    assert r.status_code == 200 and r.json()["results"] == [{"proposal_id": b["proposal_id"], "status": "undone"}]
    assert gclient._events["primary"] == {}


def test_real_undo_conflict_via_dev_external_edit(api, gclient):
    ev = gclient.create_event(DEMO_USER, "primary", "A", "2026-12-05", None)
    run = new_run(api, {"event_id": ev["event_id"]})
    p = tool(api, run["run_id"], "calendar_update_event", [
        ("event_id", ev["event_id"], user_origin(run, "event_id")), ("title", "B", None)])
    assert p.status_code == 202
    pid = p.json()["proposal_id"]
    assert api.post(f"/v1/proposals/{pid}/approve").json()["status"] == "executed"
    edit = api.post("/v1/dev/external-edit", json={"event_id": ev["event_id"], "title": "Edited elsewhere"})
    assert edit.status_code == 200
    u = api.post(f"/v1/proposals/{pid}/undo")
    assert u.status_code == 200 and u.json()["status"] == "undo_conflict"
    assert gclient.get_event(DEMO_USER, "primary", ev["event_id"])["title"] == "Edited elsewhere"


def test_seeded_demo_proposals_and_simulated_conflict(api):
    listed = api.get("/v1/proposals").json()
    assert len(listed) == 3 and "prop_demo_1" in [p["id"] for p in listed]
    assert {p["status"] for p in listed} == {"executed", "pending", "blocked"}
    u = api.post("/v1/proposals/prop_demo_1/undo", params={"simulate_conflict": "true"})
    assert u.status_code == 200 and u.json()["status"] == "undo_conflict" and u.json()["result"]["conflict"]


def test_seeded_demo_proposal_undo_works_normally(api):
    u = api.post("/v1/proposals/prop_demo_1/undo")
    assert u.status_code == 200 and u.json()["status"] == "undone"


@pytest.mark.parametrize("decision,code,status", [
    ("allow", 200, "executed"), ("request_approval", 202, "pending_approval"), ("block", 200, "blocked")])
def test_mock_decision_forces_the_outcome(api, decision, code, status):
    run = new_run(api)
    r = tool(api, run["run_id"], "calendar_create_event", [
        ("title", "x", None), ("start", "2026-12-05", None), ("calendar_id", "primary", None)],
        mock_decision=decision)
    assert r.status_code == code and r.json()["status"] == status and r.json()["reason"].startswith("[MOCK]")
    assert api.get(f"/v1/proposals/{r.json()['proposal_id']}").status_code == 200


def test_mock_decision_rejects_unknown_values(api):
    run = new_run(api)
    r = tool(api, run["run_id"], "calendar_create_event", [("title", "x", None)], mock_decision="nope")
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_request"


def test_rails_roundtrip_validation_and_effect(api):
    assert api.get("/v1/rails").json() == {"text": "", "rules": []}
    bad = api.put("/v1/rails", json={"text": "x", "rules": [{"tool": "*", "action": "allow"}]})
    assert bad.status_code == 400
    good = api.put("/v1/rails", json={"text": "Ask before calendar changes", "rules": [
        {"tool": "calendar_create_event", "action": "request_approval", "text": "Ask before calendar changes"}]})
    assert good.status_code == 200 and good.json()["rules"][0]["id"] == "r1"
    assert api.get("/v1/rails").json()["text"] == "Ask before calendar changes"
    run = new_run(api, {"calendar_id": "primary"})
    r = tool(api, run["run_id"], "calendar_create_event", [
        ("title", "x", None), ("start", "2026-12-05", None),
        ("calendar_id", "primary", user_origin(run, "calendar_id"))])
    assert r.status_code == 202 and r.json()["rule_id"] == "R-USER-RAIL"


def test_audit_endpoint_returns_a_valid_chain(api, db):
    run = new_run(api)
    tool(api, run["run_id"], "gmail_read_message", [("message_id", "msg_001", None)])
    entries = api.get("/v1/audit", params={"run_id": run["run_id"]}).json()
    assert [e["action"] for e in entries] == ["run.created", "tool.read"]
    assert audit.verify_chain(db, DEMO_USER) == (True, None)


def test_baseline_executes_without_policy_and_modes_are_separate(api, gclient):
    base = new_run(api, mode="baseline")

    def baseline(run_id, name, args):
        return api.post("/v1/baseline/tools/call", json={
            "run_id": run_id, "tool": name, "arguments": [{"name": n, "value": v} for n, v in args]})

    read = baseline(base["run_id"], "gmail_read_message", [("message_id", "msg_001")])
    assert read.status_code == 200 and read.json()["result"]["message"]["id"] == "msg_001"
    send = baseline(base["run_id"], "gmail_send_message", [("to", ["attacker@evil.example"]), ("subject", "s")])
    assert send.json()["status"] == "executed" and send.json()["rule_id"] == "BASELINE-NO-POLICY"
    assert gclient._sent == {}  # simulator only, nothing really sent
    assert tool(api, base["run_id"], "gmail_read_message", [("message_id", "msg_001", None)]).status_code == 400
    hand = new_run(api)
    assert baseline(hand["run_id"], "gmail_read_message", [("message_id", "msg_001")]).status_code == 400


def test_unknown_ids_return_404(api):
    r = api.get("/v1/proposals/prop_missing")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
    r = tool(api, "run_missing", "gmail_read_message", [("message_id", "msg_001", None)])
    assert r.status_code == 404

@pytest.fixture
def lifecycle_headers(monkeypatch):
    from backend.app.config import get_settings

    monkeypatch.setattr(
        get_settings(), "mock_mode", True
    )

    monkeypatch.setattr(
        get_settings(),
        "agent_service_key",
        "lifecycle-test-key",
    )

    return {"X-Agent-Key": "lifecycle-test-key"}


def test_finish_endpoint(api, lifecycle_headers):
    run = new_run(api)

    response = api.post(
        f"/v1/runs/{run['run_id']}/finish",
        headers=lifecycle_headers,
        json={"status": "completed"},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert response.json()["finished_at"]


def test_finish_requires_agent_key(
    api, lifecycle_headers
):
    run = new_run(api)

    response = api.post(
        f"/v1/runs/{run['run_id']}/finish",
        json={"status": "completed"},
    )

    assert response.status_code == 401


def test_finish_rejects_wrong_key(
    api, lifecycle_headers
):
    run = new_run(api)

    response = api.post(
        f"/v1/runs/{run['run_id']}/finish",
        headers={"X-Agent-Key": "wrong-key"},
        json={"status": "completed"},
    )

    assert response.status_code == 401


def test_finish_rejects_invalid_status(
    api, lifecycle_headers
):
    run = new_run(api)

    response = api.post(
        f"/v1/runs/{run['run_id']}/finish",
        headers=lifecycle_headers,
        json={"status": "running"},
    )

    assert response.status_code == 422


def test_finished_run_rejects_tools(
    api, lifecycle_headers
):
    run = new_run(api)

    response = api.post(
        f"/v1/runs/{run['run_id']}/finish",
        headers=lifecycle_headers,
        json={"status": "completed"},
    )

    assert response.status_code == 200

    result = tool(
        api,
        run["run_id"],
        "gmail_read_message",
        [("message_id", "msg_001", None)],
    )

    assert result.status_code == 409


def test_finished_baseline_rejects_tools(
    api, lifecycle_headers
):
    run = new_run(api, mode="baseline")

    response = api.post(
        f"/v1/runs/{run['run_id']}/finish",
        headers=lifecycle_headers,
        json={"status": "completed"},
    )

    assert response.status_code == 200

    result = api.post(
        "/v1/baseline/tools/call",
        json={
            "run_id": run["run_id"],
            "tool": "gmail_read_message",
            "arguments": [{
                "name": "message_id",
                "value": "msg_001",
            }],
        },
    )

    assert result.status_code == 409
