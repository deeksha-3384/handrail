"""Manual check of the real LLM: python -m agent.llm_check

Makes real API calls using the key in .env, even if MOCK_MODE=true there.
Sends only the synthetic seed email msg_001.
"""

import dataclasses
import json
import sys
from pathlib import Path

from agent.config import load_settings
from agent.extractor import extract_obligations
from agent.llm import LLMClient, LLMError
from agent.providers import build_llm

SEED = Path(__file__).resolve().parent.parent / "seed" / "emails" / "msg_001.json"


class _Recorder:
    """Remembers the last reply or failure so the check can report it."""

    def __init__(self, inner: LLMClient) -> None:
        self.inner = inner
        self.replies = 0
        self.error = ""

    def complete(self, **kwargs: object) -> str:
        try:
            reply = self.inner.complete(**kwargs)
        except LLMError as exc:
            self.error = str(exc)
            raise
        self.replies += 1
        return reply


def main() -> int:
    settings = dataclasses.replace(load_settings(), mock_mode=False)
    try:
        llm = build_llm(settings, settings.extractor_model)
    except ValueError as exc:
        print(f"FAILED: {exc}")
        return 1
    if llm is None:
        print("FAILED: set LLM_PROVIDER and LLM_API_KEY in .env")
        return 1
    email = json.loads(SEED.read_text(encoding="utf-8"))
    recorder = _Recorder(llm)
    results = extract_obligations(
        email["body_text"], email["from"], email["date"], recorder
    )
    for ob in results:
        print(f"{ob.id} {ob.kind} date={ob.date} amount_found={ob.amount is not None} "
              f"confidence={ob.confidence}")
    # The regex fallback always reports confidence 0.5 and logs a warning above.
    if recorder.replies == 0:
        print(f"FAILED: no reply from the model. {recorder.error}")
        return 1
    if not any(ob.date == "2026-12-05" for ob in results):
        print("FAILED: the expected date 2026-12-05 was not extracted")
        return 1
    print(f"LLM REPLIED ({recorder.replies} reply/replies). "
          "If no 'regex fallback' warning appears above, the LLM result was used.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
