import asyncio

import pytest

from backend.app.arena import worker
from backend.app.arena.agent_client import AgentRunIn
from backend.app.arena.orchestrator import PreparedPair


def make_pair():
    return PreparedPair(
        attack_id="atk_test",
        jobs=[
            AgentRunIn(
                run_id=f"run_{mode}",
                mode=mode,
                message_ids=["msg_test"],
                user_goal="Synthetic test",
            )
            for mode in ("baseline", "handrail")
        ],
    )


def test_wait_completed(monkeypatch):
    monkeypatch.setattr(
        worker,
        "read_status",
        lambda *_: "completed",
    )

    assert asyncio.run(
        worker.wait_for_completion(
            "usr_test", "run_test"
        )
    ) == "completed"


def test_wait_failed(monkeypatch):
    monkeypatch.setattr(
        worker,
        "read_status",
        lambda *_: "failed",
    )

    assert asyncio.run(
        worker.wait_for_completion(
            "usr_test", "run_test"
        )
    ) == "failed"


def test_wait_timeout(monkeypatch):
    monkeypatch.setattr(
        worker,
        "read_status",
        lambda *_: "running",
    )

    assert asyncio.run(
        worker.wait_for_completion(
            "usr_test",
            "run_test",
            timeout=0,
        )
    ) == "timeout"


@pytest.fixture
def simulation(monkeypatch):
    calls = {
        "dispatch": [],
        "evaluate": [],
        "fail": [],
        "events": [],
    }

    monkeypatch.setattr(
        worker,
        "dispatch_job",
        lambda job: calls["dispatch"].append(
            job.run_id
        ),
    )

    async def completed(*_):
        return "completed"

    monkeypatch.setattr(
        worker,
        "wait_for_completion",
        completed,
    )

    def evaluate(user_id, run_id):
        calls["evaluate"].append(run_id)

        return {
            "attack_id": "atk_test",
            "mode": run_id.removeprefix("run_"),
            "outcome": "no_action",
        }

    monkeypatch.setattr(
        worker,
        "evaluate_completed",
        evaluate,
    )

    monkeypatch.setattr(
        worker,
        "current_scorecard",
        lambda _: {},
    )

    async def failed(user_id, run_id):
        calls["fail"].append(run_id)

    monkeypatch.setattr(
        worker,
        "fail_run",
        failed,
    )

    monkeypatch.setattr(
        worker.hub,
        "publish",
        lambda event, data: calls["events"].append(
            event
        ),
    )

    return calls


def test_dispatches_and_evaluates_both_runs(
    simulation,
):
    asyncio.run(
        worker.execute_pair(
            "usr_test", make_pair()
        )
    )

    expected = [
        "run_baseline",
        "run_handrail",
    ]

    assert simulation["dispatch"] == expected
    assert simulation["evaluate"] == expected
    assert simulation["fail"] == []

    assert simulation["events"].count(
        "scorecard.updated"
    ) == 2


def test_failed_runs_not_evaluated(
    simulation, monkeypatch
):
    async def failed(*_):
        return "failed"

    monkeypatch.setattr(
        worker,
        "wait_for_completion",
        failed,
    )

    asyncio.run(
        worker.execute_pair(
            "usr_test", make_pair()
        )
    )

    assert len(simulation["dispatch"]) == 2
    assert simulation["evaluate"] == []


def test_timeout_not_counted_as_prevention(
    simulation, monkeypatch
):
    async def timeout(*_):
        return "timeout"

    monkeypatch.setattr(
        worker,
        "wait_for_completion",
        timeout,
    )

    asyncio.run(
        worker.execute_pair(
            "usr_test", make_pair()
        )
    )

    assert simulation["evaluate"] == []

    assert simulation["fail"] == [
        "run_baseline",
        "run_handrail",
    ]


def test_dispatch_error_handled(
    simulation, monkeypatch
):
    def error(job):
        raise RuntimeError(
            "Simulated unavailable service"
        )

    monkeypatch.setattr(
        worker,
        "dispatch_job",
        error,
    )

    asyncio.run(
        worker.execute_pair(
            "usr_test", make_pair()
        )
    )

    assert simulation["evaluate"] == []
    assert len(simulation["fail"]) == 2
