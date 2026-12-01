"""Chooses the LLM client. This is the one place to add another provider."""

from agent.config import Settings
from agent.gemini import GeminiClient
from agent.llm import LLMClient


def build_llm(settings: Settings, model: str) -> LLMClient | None:
    """None means: use the deterministic fallback.

    That happens in MOCK_MODE, or when no provider or key is configured.
    """
    if settings.mock_mode or not settings.llm_provider or not settings.llm_api_key:
        return None
    if settings.llm_provider.strip().lower() != "gemini":
        raise ValueError("Unsupported LLM_PROVIDER; supported: gemini")
    if not model:
        raise ValueError("A model name is required when an LLM key is configured")
    return GeminiClient(settings.llm_api_key, model)
