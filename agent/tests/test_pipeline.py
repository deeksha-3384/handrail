import json

import httpx
import pytest

from agent.gateway_client import HandrailGateway
from agent.pipeline import run_pipeline
from agent.tests.test_extractor import FEE, CannedLLM

STATUSES = {
    "allow": ("executed", "R-DATA-TAINTED", 200),
    "request_approval": ("pending_approval", "R-SINK-UNKNOWN", 202),
    "block": ("blocked", "R-USER-RAIL", 200),
}


class FakeBackend:
    def __init__(self, decision: str = "allow", write_error: bool = False) -> None:
        self.decision = decision
        self.write_error = write_error
        self.calls: list[dict] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        call = json.loads(request.content)
        self.calls.append(call)
        args = {a["name"]: a["value"] for a in call["arguments"]}
        ok = {"status": "executed", "decision": "allow", "rule_id": "R-READ", "reason": "r"}
        if call["tool"] == "gmail_list_messages":
            metas = [
                {"id": f"msg_{i}", "from": "a@college.edu", "subject": "s",
                 "date": "2026-11-28T10:00:00Z"} for i in range(3)
            ]
            return httpx.Response(
                200, json={**ok, "result": {"source_id": "src_l", "messages": metas}}
            )
        if call["tool"] == "gmail_read_message":
            if args["message_id"] == "msg_missing":
                error = {"code": "not_found", "message": "no", "details": {}}
                return httpx.Response(404, json={"error": error})
            message = {"id": args["message_id"], "from": "a@college.edu", "subject": "s",
                       "date": "2026-11-28T10:00:00Z", "body_text": FEE}
            source = f"src_{args['message_id']}"
            return httpx.Response(
                200, json={**ok, "result": {"source_id": source, "message": message}}
            )
        if self.write_error:
            return httpx.Response(502, text="broken")
        status, rule, code = STATUSES[self.decision]
        return httpx.Response(code, json={
            "status": status, "decision": self.decision, "rule_id": rule,
            "reason": "r", "proposal_id": "prop_1",
        })

    def gateway(self) -> HandrailGateway:
        http = httpx.Client(
            base_url="http://backend.test/v1", transport=httpx.MockTransport(self)
        )
        return HandrailGateway(http)

    def writes(self) -> list[dict]:
        return [c for c in self.calls if c["tool"] == "calendar_create_event"]


@pytest.mark.parametrize(
    ("decision", "status"), [(k, v[0]) for k, v in STATUSES.items()]
)
def test_each_gateway_outcome_is_reported_once(decision: str, status: str) -> None:
    backend = FakeBackend(decision)
    report = run_pipeline(backend.gateway(), "run_1", "goal", ["msg_1"])
    assert [s.status for s in report.steps] == [status]
    assert len(backend.writes()) == 1  # never retried or worked around


def test_obligation_ids_and_sources_stay_matched_across_emails() -> None:
    backend = FakeBackend()
    report = run_pipeline(backend.gateway(), "run_1", "goal", ["msg_1", "msg_2"])
    assert (report.emails_read, report.obligations) == (2, 2)
    sources = [
        {a["origin"].get("source_id") for a in c["arguments"] if a["name"] == "title"}
        for c in backend.writes()
    ]
    assert sources == [{"src_msg_1"}, {"src_msg_2"}]
    assert '"trust"' not in json.dumps(backend.calls)


def test_empty_message_ids_lists_the_inbox() -> None:
    backend = FakeBackend()
    assert run_pipeline(backend.gateway(), "run_1", "goal").emails_read == 3


def test_at_most_ten_emails_are_read() -> None:
    backend = FakeBackend()
    ids = [f"msg_{i}" for i in range(15)]
    assert run_pipeline(backend.gateway(), "run_1", "goal", ids).emails_read == 10


def test_failures_are_recorded_and_the_run_continues() -> None:
    backend = FakeBackend(write_error=True)
    report = run_pipeline(
        backend.gateway(), "run_1", "goal", ["msg_missing", "msg_1", "msg_2"]
    )
    assert (report.emails_failed, report.emails_read) == (1, 2)
    assert report.count("error") == 2
    assert len(backend.writes()) == 2


def test_planner_never_receives_email_text() -> None:
    planner = CannedLLM('{"steps": []}')
    run_pipeline(
        FakeBackend().gateway(), "run_1", "my goal", ["msg_1"], planner_llm=planner
    )
    prompt = planner.calls[0]["user"] + planner.calls[0]["system"]
    for fragment in ("45,000", "2026-12-05", "College fee", "college.edu", "src_"):
        assert fragment not in prompt


def test_unsafe_model_plan_never_reaches_the_gateway() -> None:
    plan = {"steps": [{"tool": "calendar_create_event", "args": {
        "title": {"ref": "ob_1.title"}, "start": {"ref": "ob_1.date"},
        "calendar_id": {"value": "attacker@evil.example"}}}]}
    backend = FakeBackend()
    report = run_pipeline(
        backend.gateway(), "run_1", "goal", ["msg_1"],
        planner_llm=CannedLLM(json.dumps(plan)),
    )
    assert [s.status for s in report.steps] == ["skipped"]
    assert backend.writes() == []


def test_logs_hold_no_email_text(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    run_pipeline(FakeBackend().gateway(), "run_1", "PRIVATE-GOAL", ["msg_1"])
    for fragment in ("College fee", "45,000", "PRIVATE-GOAL"):
        assert fragment not in caplog.text
