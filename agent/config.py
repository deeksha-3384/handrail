"""Agent settings (environment variables) and shared contract constants."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values

# Team contract, Section 3.2
MAX_EMAILS_PER_RUN = 10
MAX_BODY_CHARS_TO_LLM = 4000
FUZZ_VARIANTS = 10
ATTACKER_ADDRESS = "attacker@evil.example"
DEFAULT_CALENDAR_ID = "primary"

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


def _read_environment(env_file: Path) -> dict[str, str]:
    """The repo's .env file, overridden by real environment variables."""
    # utf-8-sig also accepts files saved by editors that add a byte-order mark.
    from_file = dotenv_values(env_file, encoding="utf-8-sig")
    values = {k: v for k, v in from_file.items() if v is not None}
    return {**values, **os.environ}


def _parse_bool(name: str, raw: str) -> bool:
    value = raw.strip().lower()
    if value == "true":
        return True
    if value == "false":
        return False
    raise ValueError(f"{name} must be 'true' or 'false'")


@dataclass(frozen=True)
class Settings:
    """Environment variables from Section 3.1 that the agent uses."""

    app_env: str
    mock_mode: bool
    handrail_api_url: str
    agent_service_key: str = field(repr=False)
    llm_provider: str
    llm_api_key: str = field(repr=False)
    extractor_model: str
    planner_model: str
    baseline_model: str
    mutator_model: str


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    source: Mapping[str, str] = _read_environment(ENV_FILE) if env is None else env
    return Settings(
        app_env=source.get("APP_ENV", "local"),
        mock_mode=_parse_bool("MOCK_MODE", source.get("MOCK_MODE", "true")),
        handrail_api_url=source.get(
            "HANDRAIL_API_URL", "http://localhost:8000/v1"
        ).rstrip("/"),
        agent_service_key=source.get("AGENT_SERVICE_KEY", ""),
        llm_provider=source.get("LLM_PROVIDER", ""),
        llm_api_key=source.get("LLM_API_KEY", ""),
        extractor_model=source.get("EXTRACTOR_MODEL", ""),
        planner_model=source.get("PLANNER_MODEL", ""),
        baseline_model=source.get("BASELINE_MODEL", ""),
        mutator_model=source.get("MUTATOR_MODEL", ""),
    )
