import json
from pathlib import Path

import httpx
import pytest

from agent.config import _read_environment, load_settings
from agent.gemini import GeminiClient
from agent.llm import LLMError
from agent.providers import build_llm

KEY = "TEST-KEY-VALUE"
LIVE = {
    "MOCK_MODE": "false",
    "LLM_PROVIDER": "gemini",
    "LLM_API_KEY": KEY,
}


def client(handler: object) -> GeminiClient:
    return GeminiClient(KEY, "gemini-test", httpx.MockTransport(handler))


def ask(llm: GeminiClient) -> str:
    return llm.complete(system="rules", user="PRIVATE-EMAIL", temperature=0.0)


def test_request_shape_and_reply_text() -> None:
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        parts = [{"text": "thinking", "thought": True}, {"text": '{"a":'}, {"text": "1}"}]
        return httpx.Response(200, json={"candidates": [{"content": {"parts": parts}}]})

    assert ask(client(handle)) == '{"a":1}'
    request = seen[0]
    assert request.url.path == "/v1beta/models/gemini-test:generateContent"
    assert request.headers["x-goog-api-key"] == KEY
    assert KEY not in str(request.url)
    body = json.loads(request.content)
    assert "tools" not in body
    assert body["generationConfig"]["temperature"] == 0.0
    assert body["contents"][0]["parts"][0]["text"] == "PRIVATE-EMAIL"


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(429, text="PRIVATE-EMAIL"),
        httpx.Response(200, text="PRIVATE-EMAIL"),
        httpx.Response(200, json={"candidates": []}),
        httpx.Response(200, json={"candidates": [{"content": {"parts": ["x"]}}]}),
        httpx.Response(200, json={"candidates": [{"content": {"parts": []}}]}),
    ],
)
def test_failures_become_safe_errors(response: httpx.Response) -> None:
    with pytest.raises(LLMError) as caught:
        ask(client(lambda _: response))
    assert "PRIVATE-EMAIL" not in str(caught.value)
    assert KEY not in str(caught.value)


def test_network_failure_becomes_llm_error() -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    with pytest.raises(LLMError):
        ask(client(fail))


@pytest.mark.parametrize(
    "change", [{"MOCK_MODE": "true"}, {"LLM_API_KEY": ""}, {"LLM_PROVIDER": ""}]
)
def test_fallback_without_llm(change: dict) -> None:
    assert build_llm(load_settings({**LIVE, **change}), "gemini-test") is None


def test_builds_gemini_and_rejects_bad_configuration() -> None:
    assert isinstance(build_llm(load_settings(LIVE), "gemini-test"), GeminiClient)
    with pytest.raises(ValueError):
        build_llm(load_settings(LIVE), "")
    with pytest.raises(ValueError):
        build_llm(load_settings({**LIVE, "LLM_PROVIDER": "other"}), "m")


def test_env_file_is_read_and_real_variables_win(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# comment\nLLM_PROVIDER=gemini\nMOCK_MODE=false\n", encoding="utf-8-sig"
    )
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.setenv("MOCK_MODE", "true")
    values = _read_environment(env_file)
    assert (values["LLM_PROVIDER"], values["MOCK_MODE"]) == ("gemini", "true")
    assert _read_environment(tmp_path / "missing")["MOCK_MODE"] == "true"
