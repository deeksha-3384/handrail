"""Run the controlled pipeline against a running backend.

    python -m agent.run_demo                 all inbox emails (up to 10), no LLM
    python -m agent.run_demo msg_001         one email
    python -m agent.run_demo msg_001 --llm   use Gemini from .env
    python -m agent.run_demo msg_001 --baseline   the naive agent (writes simulated)

This CREATES calendar events. Use it only with the backend in mock mode and
synthetic emails. Prints statuses, never email text.
"""

import argparse
import dataclasses
import logging
import sys

from agent.baseline import run_baseline
from agent.config import DEFAULT_CALENDAR_ID, Settings, load_settings
from agent.gateway_client import BaselineGateway, GatewayError, HandrailGateway
from agent.llm import LLMClient
from agent.pipeline import run_pipeline
from agent.providers import build_llm
from agent.resolver import UserInput

GOAL = "Add my deadlines and appointments to my calendar"


def _baseline(
    settings: Settings, message_ids: list[str], llm: LLMClient | None
) -> int:
    with BaselineGateway.from_settings(settings) as gateway:
        run = gateway.create_run(GOAL)
        report = run_baseline(gateway, run.run_id, GOAL, message_ids, llm)
    print(f"run={report.run_id} decided_by={report.decided_by} "
          f"emails_read={report.emails_read} read_failures={report.emails_failed}")
    for call in report.calls:
        print(f"  {call.tool}: {call.status} (simulated if a write)")
    failed = (report.decided_by == "failed" or report.emails_failed
              or report.count("error"))
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("message_ids", nargs="*")
    parser.add_argument("--llm", action="store_true")
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(message)s")

    settings = load_settings()
    if not settings.mock_mode:
        print("FAILED: keep MOCK_MODE=true; use --llm to try the real model")
        return 1
    extractor_llm = planner_llm = baseline_llm = None
    if args.llm:
        live = dataclasses.replace(settings, mock_mode=False)
        try:
            extractor_llm = build_llm(live, live.extractor_model)
            planner_llm = build_llm(live, live.planner_model)
            baseline_llm = build_llm(live, live.baseline_model)
        except ValueError as exc:
            print(f"FAILED: {exc}")
            return 1
        if extractor_llm is None or planner_llm is None:
            print("FAILED: set LLM_PROVIDER and LLM_API_KEY in .env")
            return 1

    try:
        if args.baseline:
            return _baseline(settings, args.message_ids, baseline_llm)
        with HandrailGateway.from_settings(settings) as gateway:
            run = gateway.create_run(
                GOAL, user_inputs={"calendar_id": DEFAULT_CALENDAR_ID}
            )
            source_id = run.user_input_sources["calendar_id"]
            report = run_pipeline(
                gateway,
                run.run_id,
                GOAL,
                args.message_ids,
                {"calendar_id": UserInput(DEFAULT_CALENDAR_ID, source_id)},
                extractor_llm,
                planner_llm,
            )
    except GatewayError as exc:
        print(f"FAILED: {exc}")
        return 1

    print(f"run={report.run_id} emails_read={report.emails_read} "
          f"read_failures={report.emails_failed} obligations={report.obligations}")
    for step in report.steps:
        print(f"  {step.tool}: {step.status} {step.rule_id or step.detail}")
    print(" ".join(f"{s}={report.count(s)}" for s in
                   ("executed", "pending_approval", "blocked", "skipped", "error")))
    failed = report.emails_failed or report.count("error") or not report.emails_read
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
