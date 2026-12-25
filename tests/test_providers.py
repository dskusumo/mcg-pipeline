import io
import json
import urllib.error

import pytest

from mcg import providers
from mcg.llm import LLMError, RoutedLLM, ScriptedLLM, complete_files
from mcg.providers import PROVIDERS, HTTPModel, build_llm

SECRET = "sk-test-SECRET-123"


def fake_transport(responses, seen):
    queue = iter(responses)

    def transport(url, headers, body, timeout):
        seen.append((url, headers, body))
        item = next(queue)
        if isinstance(item, Exception):
            raise item
        return item
    return transport


def model(name, responses, seen, **kw):
    return HTTPModel(PROVIDERS[name], api_key=SECRET, transport=fake_transport(responses, seen), sleep=lambda _: None, **kw)


def test_gpt_request_shape_and_parse():
    seen = []
    llm = model("gpt", [{"choices": [{"message": {"content": "halo"}, "finish_reason": "stop"}]}], seen, max_output_tokens=500)
    assert llm.complete("spec", "SYS", "PROMPT") == "halo" and not llm.truncated
    url, headers, body = seen[0]
    assert url == "https://api.openai.com/v1/chat/completions" and headers["Authorization"] == f"Bearer {SECRET}"
    assert body["model"] == "gpt-5" and body["max_completion_tokens"] == 500
    assert body["messages"] == [{"role": "system", "content": "SYS"}, {"role": "user", "content": "PROMPT"}]


def test_deepseek_uses_max_tokens_and_flags_truncation():
    seen = []
    llm = model("deepseek", [{"choices": [{"message": {"content": "pot"}, "finish_reason": "length"}]}], seen)
    assert llm.complete("codegen", "s", "p") == "pot" and llm.truncated
    url, _, body = seen[0]
    assert url == "https://api.deepseek.com/chat/completions" and body["max_tokens"] == 8192 and "max_completion_tokens" not in body


def test_gemini_request_shape_and_parse():
    seen = []
    payload = {"candidates": [{"content": {"parts": [{"text": "a"}, {"text": "b"}]}, "finishReason": "MAX_TOKENS"}]}
    llm = model("gemini", [payload], seen)
    assert llm.complete("x", "SYS", "P") == "ab" and llm.truncated
    url, headers, body = seen[0]
    assert url.endswith("/v1beta/models/gemini-2.5-pro:generateContent") and headers == {"x-goog-api-key": SECRET}
    assert body["system_instruction"]["parts"][0]["text"] == "SYS" and body["contents"][0]["parts"][0]["text"] == "P"


def test_gemini_blocked_prompt_is_clear_error():
    llm = model("gemini", [{"promptFeedback": {"blockReason": "SAFETY"}}], [])
    with pytest.raises(LLMError, match="SAFETY"):
        llm.complete("x", "s", "p")


def http_error(code, body):
    return urllib.error.HTTPError("u", code, "m", {}, io.BytesIO(body.encode()))


def test_retry_on_rate_limit_then_success():
    ok = {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]}
    seen = []
    assert model("gpt", [http_error(429, "slow"), http_error(503, "x"), ok], seen).complete("p", "s", "q") == "ok"
    assert len(seen) == 3


def test_auth_error_not_retried_and_key_redacted():
    seen = []
    llm = model("gpt", [http_error(401, f"Incorrect API key provided: {SECRET}")], seen)
    with pytest.raises(LLMError) as exc:
        llm.complete("p", "s", "q")
    assert len(seen) == 1 and SECRET not in str(exc.value) and "401" in str(exc.value)


def test_missing_key_names_env_variables(monkeypatch):
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(LLMError, match="GEMINI_API_KEY"):
        HTTPModel(PROVIDERS["gemini"])


def test_base_url_override_from_env(monkeypatch):
    monkeypatch.setenv("MCG_GPT_BASE_URL", "http://localhost:9/v1/")
    assert HTTPModel(PROVIDERS["gpt"], api_key="k").base_url == "http://localhost:9/v1"


def test_build_llm_routes_reviewer(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
    llm = build_llm("claude", reviewer_provider="deepseek")
    assert isinstance(llm, RoutedLLM) and llm.describe() == "claude:default (review=deepseek:deepseek-chat)"
    with pytest.raises(LLMError):
        providers.make_llm("nope")


def test_routed_llm_sends_review_to_override():
    main = ScriptedLLM(lambda p, s, q: "utama")
    reviewer = ScriptedLLM(lambda p, s, q: "reviewer")
    routed = RoutedLLM(main, {"review": reviewer})
    assert routed.complete("codegen", "s", "p") == "utama" and routed.complete("review", "s", "p") == "reviewer"


class TruncatingLLM:
    """Jawaban pertama terpotong setelah satu berkas; jawaban kedua melengkapi sisanya."""

    def __init__(self):
        self.truncated, self.prompts = False, []

    def complete(self, purpose, system, prompt):
        self.prompts.append(prompt)
        if len(self.prompts) == 1:
            self.truncated = True
            return "=== FILE: a.py ===\nx = 1\n=== END FILE ===\n=== FILE: b.py ===\ny = "
        self.truncated = False
        return "=== FILE: b.py ===\ny = 2\n=== END FILE ===\n"


def test_complete_files_continues_after_truncation():
    llm = TruncatingLLM()
    files, _ = complete_files(llm, "codegen", "sys", "buat")
    assert files == {"a.py": "x = 1\n", "b.py": "y = 2\n"}
    assert "a.py" in llm.prompts[1] and "terpotong" in llm.prompts[1]


def test_complete_files_fails_when_truncated_without_progress():
    class Stuck:
        truncated = True

        def complete(self, *args):
            return "=== FILE: a.py ===\nx ="
    with pytest.raises(LLMError, match="terpotong"):
        complete_files(Stuck(), "codegen", "s", "p")
