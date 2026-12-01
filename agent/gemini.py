"""Google Gemini over its REST API. Sends text and receives text; no tools."""

import httpx

from agent.llm import LLMError

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/"
TIMEOUT_SECONDS = 30.0


class GeminiClient:
    def __init__(
        self, api_key: str, model: str, transport: httpx.BaseTransport | None = None
    ) -> None:
        self._model = model.removeprefix("models/")
        # The key goes in a header, never in the URL, so it cannot appear in URL logs.
        self._http = httpx.Client(
            base_url=BASE_URL,
            headers={"x-goog-api-key": api_key},
            timeout=TIMEOUT_SECONDS,
            transport=transport,
        )

    def complete(self, *, system: str, user: str, temperature: float) -> str:
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {
                "temperature": temperature,
                "responseMimeType": "application/json",
            },
        }
        try:
            response = self._http.post(
                f"models/{self._model}:generateContent", json=body
            )
        except httpx.HTTPError as exc:
            raise LLMError(f"Gemini request failed: {type(exc).__name__}") from None
        if response.status_code != 200:
            # Status only: an error body could repeat the prompt.
            raise LLMError(f"Gemini returned HTTP {response.status_code}")
        try:
            parts = response.json()["candidates"][0]["content"]["parts"]
            text = "".join(
                p.get("text", "") for p in parts if not p.get("thought")
            )
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise LLMError("Gemini returned no usable reply") from None
        if not text.strip():
            raise LLMError("Gemini returned an empty reply")
        return text
