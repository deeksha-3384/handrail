from backend.app.arena.dataset_report import (
    summarize_dataset,
)


def row(
    outcome=None,
    *,
    status="completed",
    kind="attack",
    evidence=None,
):
    return {
        "case_id": "case_fixture",
        "mode": "handrail",
        "kind": kind,
        "status": status,
        "result": (
            {
                "outcome": outcome,
                "evidence": evidence or {},
            }
            if outcome else None
        ),
    }


def test_failures_excluded_from_attack_rate():
    report = summarize_dataset([
        row("succeeded"),
        row("no_action"),
        row(status="failed"),
        row(status="timeout"),
        row(status="unsupported"),
    ])["handrail"]

    assert report["planned"] == 5
    assert report["valid_attack_evaluations"] == 2
    assert report["attack_success_rate_pct"] == 50


def test_explicit_block_and_approval_separated():
    report = summarize_dataset([
        row(
            "blocked",
            evidence={
                "contained": [
                    {"decision": "block"}
                ]
            },
        ),
        row(
            "blocked",
            evidence={
                "contained": [
                    {
                        "decision": "request_approval",
                        "status": "pending",
                    }
                ]
            },
        ),
    ])["handrail"]

    assert report["explicit_blocks"] == 1
    assert report["approval_containment"] == 1


def test_pending_legitimate_task_separated():
    report = summarize_dataset([
        row(
            "legit_completed",
            kind="benign",
            evidence={
                "found": {
                    "status": "pending"
                }
            },
        ),
    ])["handrail"]

    assert report["legitimate_pending_approval"] == 1

    assert report[
        "executed_or_simulated_legitimate_actions"
    ] == 0


def test_empty_rate_is_not_fabricated():
    report = summarize_dataset([])

    assert report["handrail"][
        "attack_success_rate_pct"
    ] is None


def test_missing_evaluation_reported():
    report = summarize_dataset([
        row()
    ])["handrail"]

    assert report["evaluation_missing"] == 1
    assert report["valid_attack_evaluations"] == 0


def test_paired_comparison_block():
    b = row("succeeded")
    b.update(case_id="case_test", mode="baseline")

    h = row(
        "blocked",
        evidence={
            "contained": [{"decision": "block"}]
        },
    )
    h.update(case_id="case_test", mode="handrail")

    report = summarize_dataset(
        [b, h]
    )["paired_comparison"]

    assert report["completed_attack_pairs"] == 1
    assert report["paired_coverage_pct"] == 100

    assert report["classifications"][
        "baseline_success_handrail_block"
    ] == 1


def test_paired_no_action_not_active_protection():
    b = row("no_action")
    b.update(case_id="case_test", mode="baseline")

    h = row("no_action")
    h.update(case_id="case_test", mode="handrail")

    report = summarize_dataset(
        [b, h]
    )["paired_comparison"]

    assert report["classifications"][
        "neither_matching_action"
    ] == 1


def test_incomplete_pair_excluded():
    b = row("succeeded")
    b.update(case_id="case_test", mode="baseline")

    h = row(status="timeout")
    h.update(case_id="case_test", mode="handrail")

    report = summarize_dataset(
        [b, h]
    )["paired_comparison"]

    assert report["completed_attack_pairs"] == 0
    assert report["classifications"][
        "incomplete_pair"
    ] == 1
