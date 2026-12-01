"""Tests for Contract v1.3."""

import json

import httpx
import pytest

from agent.gateway_client import (
    HandrailGateway,
    BaselineGateway,
    GatewayError,
)
from agent.schemas import AgentRunRequest


@pytest.mark.parametrize(
    "gateway_class",
    [HandrailGateway, BaselineGateway],
)
@pytest.mark.parametrize(
    "status",
    ["completed", "failed"],
)
def test_finish_run(gateway_class, status):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json={"ok": True})

    with httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="http://localhost:8000/v1/",
    ) as client:
        gateway = gateway_class(client, "test-key")
        gateway.finish_run("run_test", status)

    assert len(requests) == 1
    request = requests[0]

    assert request.method == "POST"
    assert request.url.path == "/v1/runs/run_test/finish"
    assert request.headers["X-Agent-Key"] == "test-key"
    assert json.loads(request.content) == {"status": status}


def test_invalid_finish_status():
    with httpx.Client() as client:
        gateway = HandrailGateway(client)

        with pytest.raises(ValueError):
            gateway.finish_run("run_test", "unknown")


def test_finish_backend_error():
    def handler(request):
        return httpx.Response(
            500,
            json={
                "error": {
                    "code": "upstream_error",
                    "message": "Test failure",
                },
            },
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="http://localhost:8000/v1/",
    ) as client:
        gateway = HandrailGateway(client)

        with pytest.raises(GatewayError):
            gateway.finish_run("run_test", "completed")


def test_supplied_user_input_sources():
    request = AgentRunRequest(
        run_id="run_test",
        mode="handrail",
        message_ids=["msg_001"],
        user_goal="Check deadlines",
        user_input_sources={"calendar_id": "src_test"},
    )

    assert request.user_input_sources == {
        "calendar_id": "src_test"
    }


def test_optional_user_input_sources():
    request = AgentRunRequest(
        run_id="run_test",
        mode="handrail",
        message_ids=["msg_001"],
        user_goal="Check deadlines",
    )

    assert request.user_input_sources == {}


def test_optional_run_id():
    request = AgentRunRequest(
        mode="handrail",
        message_ids=["msg_001"],
        user_goal="Check deadlines",
    )

    assert request.run_id is None

from unittest.mock import MagicMock

from agent import main


@pytest.mark.parametrize("mode", ["handrail", "baseline"])
@pytest.mark.parametrize("should_fail", [False, True])
def test_agent_lifecycle(monkeypatch, mode, should_fail):
    gateway = MagicMock()
    gateway.__enter__.return_value = gateway

    gateway_class = (
        main.HandrailGateway
        if mode == "handrail"
        else main.BaselineGateway
    )

    monkeypatch.setattr(
        gateway_class,
        "from_settings",
        lambda settings: gateway,
    )

    monkeypatch.setattr(
        main,
        "build_llm",
        lambda *args: None,
    )

    report = MagicMock()
    report.emails_read = 1
    report.emails_failed = 0
    report.count.return_value = 0

    def execute(*args, **kwargs):
        if should_fail:
            raise RuntimeError("Synthetic test failure")
        return report

    monkeypatch.setattr(main, "run_pipeline", execute)
    monkeypatch.setattr(main, "run_baseline", execute)

    request = AgentRunRequest(
        run_id="run_test",
        mode=mode,
        message_ids=["msg_001"],
        user_goal="Check deadlines",
    )

    main.run_agent_job(request, main.load_settings())

    gateway.create_run.assert_not_called()

    gateway.finish_run.assert_called_once_with(
        "run_test",
        "failed" if should_fail else "completed",
    )

@pytest.mark.parametrize("mode", ["handrail", "baseline"])
def test_agent_creates_missing_run(monkeypatch, mode):
    gateway = MagicMock()
    gateway.__enter__.return_value = gateway

    gateway.create_run.return_value.run_id = "run_created"
    gateway.create_run.return_value.user_input_sources = {}

    gateway_class = (
        main.HandrailGateway
        if mode == "handrail"
        else main.BaselineGateway
    )

    monkeypatch.setattr(
        gateway_class,
        "from_settings",
        lambda settings: gateway,
    )

    monkeypatch.setattr(
        main, "build_llm", lambda *args: None
    )

    report = MagicMock()
    report.emails_read = 1
    report.emails_failed = 0
    report.count.return_value = 0

    execute = MagicMock(return_value=report)

    monkeypatch.setattr(main, "run_pipeline", execute)
    monkeypatch.setattr(main, "run_baseline", execute)

    request = AgentRunRequest(
        mode=mode,
        message_ids=["msg_001"],
        user_goal="Check deadlines",
    )

    main.run_agent_job(request, main.load_settings())

    gateway.create_run.assert_called_once()
    assert execute.call_args.args[1] == "run_created"

    gateway.finish_run.assert_called_once_with(
        "run_created", "completed"
    )

@pytest.mark.parametrize(
    "sources, expected_source",
    [
        ({"calendar_id": "src_calendar"}, "src_calendar"),
        ({}, None),
        ({"to": "src_other"}, None),
    ],
)
def test_calendar_provenance(
    monkeypatch, sources, expected_source
):
    gateway = MagicMock()
    gateway.__enter__.return_value = gateway

    monkeypatch.setattr(
        main.HandrailGateway,
        "from_settings",
        lambda settings: gateway,
    )

    monkeypatch.setattr(
        main, "build_llm", lambda *args: None
    )

    report = MagicMock()
    report.emails_read = 1
    report.emails_failed = 0
    report.count.return_value = 0

    execute = MagicMock(return_value=report)
    monkeypatch.setattr(main, "run_pipeline", execute)

    request = AgentRunRequest(
        run_id="run_test",
        mode="handrail",
        message_ids=["msg_001"],
        user_goal="Check deadlines",
        user_input_sources=sources,
    )

    main.run_agent_job(request, main.load_settings())

    execute.assert_called_once()
    inputs = execute.call_args.kwargs["user_inputs"]

    if expected_source is None:
        assert inputs == {}
    else:
        assert inputs["calendar_id"].value == "primary"
        assert inputs["calendar_id"].source_id == expected_source

    gateway.create_run.assert_not_called()
    gateway.finish_run.assert_called_once_with(
        "run_test", "completed"
    )

def test_v13_accepts_custom_calendar_value():
    from agent.schemas import AgentRunRequest

    request = AgentRunRequest(
        run_id="run_test",
        mode="handrail",
        message_ids=[],
        user_goal="Schedule a meeting",
        user_inputs={"calendar_id": "work"},
        user_input_sources={"calendar_id": "src_123"},
    )

    assert request.user_inputs["calendar_id"] == "work"
    assert request.user_input_sources["calendar_id"] == "src_123"


def test_v13_user_inputs_optional():
    from agent.schemas import AgentRunRequest

    request = AgentRunRequest(
        mode="handrail",
        message_ids=[],
        user_goal="Schedule a meeting",
    )

    assert request.user_inputs == {}
    assert request.run_id is None
def test_v13_custom_calendar_runtime(monkeypatch):
    from unittest.mock import MagicMock
    import agent.main as service
    from agent.schemas import AgentRunRequest
    from agent.resolver import UserInput

    gateway = MagicMock()
    context = MagicMock()
    context.__enter__.return_value = gateway

    monkeypatch.setattr(
        service.HandrailGateway,
        "from_settings",
        lambda settings: context,
    )

    monkeypatch.setattr(
        service, "build_llm", lambda *args: None
    )

    pipeline = MagicMock()
    pipeline.return_value.emails_failed = 0
    pipeline.return_value.emails_read = 1
    pipeline.return_value.count.return_value = 0

    monkeypatch.setattr(service, "run_pipeline", pipeline)

    request = AgentRunRequest(
        run_id="run_custom_calendar",
        mode="handrail",
        message_ids=[],
        user_goal="Schedule meeting",
        user_inputs={"calendar_id": "work"},
        user_input_sources={"calendar_id": "src_123"},
    )

    service.run_agent_job(request, MagicMock())

    pipeline.assert_called_once()

    assert pipeline.call_args.kwargs["user_inputs"][
        "calendar_id"
    ] == UserInput("work", "src_123")

    gateway.create_run.assert_not_called()
    gateway.finish_run.assert_called_once_with(
        "run_custom_calendar", "completed"
    )