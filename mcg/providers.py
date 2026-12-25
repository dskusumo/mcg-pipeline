"""Penyedia LLM selain Claude: GPT (OpenAI), Gemini (Google), dan DeepSeek lewat API HTTP.

Hanya pustaka standar. Kunci API dibaca dari variabel lingkungan dan tidak pernah ditulis ke berkas, log, atau pesan error.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable

from .llm import ClaudeCLI, LLM, LLMError, RoutedLLM

HTTP_TIMEOUT_SECONDS = 600
RETRY_STATUS = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 3
BACKOFF_BASE_SECONDS = 2
ERROR_BODY_CHARS = 300


@dataclass(frozen=True)
class ProviderSpec:
    name: str
    style: str                      # "openai" (kompatibel chat/completions) | "gemini"
    base_url: str
    key_envs: tuple[str, ...]
    default_model: str
    max_output_tokens: int
    token_param: str = "max_tokens"


PROVIDERS = {
    "gpt": ProviderSpec("gpt", "openai", "https://api.openai.com/v1", ("OPENAI_API_KEY",), "gpt-5", 32000, "max_completion_tokens"),
    "deepseek": ProviderSpec("deepseek", "openai", "https://api.deepseek.com", ("DEEPSEEK_API_KEY",), "deepseek-chat", 8192),
    "gemini": ProviderSpec("gemini", "gemini", "https://generativelanguage.googleapis.com",
                           ("GEMINI_API_KEY", "GOOGLE_API_KEY"), "gemini-2.5-pro", 65536),
}
PROVIDER_CHOICES = ("claude", *PROVIDERS)

Request = tuple[str, dict, dict]          # (url, header, body)
Transport = Callable[[str, dict, dict, int], dict]


# ---------- bentuk permintaan dan jawaban per gaya API ----------
def build_openai_request(spec: ProviderSpec, base_url: str, model: str, key: str, system: str, prompt: str, max_tokens: int) -> Request:
    body = {"model": model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
            spec.token_param: max_tokens}
    return f"{base_url}/chat/completions", {"Authorization": f"Bearer {key}"}, body


def parse_openai(payload: dict) -> tuple[str, bool]:
    choices = payload.get("choices") or []
    if not choices:
        raise LLMError("jawaban tanpa 'choices'")
    text = (choices[0].get("message") or {}).get("content")
    if not text:
        raise LLMError(f"jawaban kosong (finish_reason={choices[0].get('finish_reason')})")
    return text, choices[0].get("finish_reason") == "length"


def build_gemini_request(spec: ProviderSpec, base_url: str, model: str, key: str, system: str, prompt: str, max_tokens: int) -> Request:
    body = {"system_instruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"maxOutputTokens": max_tokens}}
    return f"{base_url}/v1beta/models/{model}:generateContent", {"x-goog-api-key": key}, body


def parse_gemini(payload: dict) -> tuple[str, bool]:
    candidates = payload.get("candidates") or []
    if not candidates:
        reason = (payload.get("promptFeedback") or {}).get("blockReason", "tidak diketahui")
        raise LLMError(f"Gemini tidak mengembalikan kandidat (blockReason={reason})")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts)
    if not text:
        raise LLMError(f"jawaban kosong (finishReason={candidates[0].get('finishReason')})")
    return text, candidates[0].get("finishReason") == "MAX_TOKENS"


STYLES = {"openai": (build_openai_request, parse_openai), "gemini": (build_gemini_request, parse_gemini)}


# ---------- transport HTTP ----------
def http_post(url: str, headers: dict, body: dict, timeout: int) -> dict:
    request = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode())


class HTTPModel:
    """Satu model di satu penyedia. `truncated` diperbarui setelah setiap pemanggilan."""

    def __init__(self, spec: ProviderSpec, model: str | None = None, api_key: str | None = None, base_url: str | None = None,
                 max_output_tokens: int | None = None, transport: Transport = http_post,
                 sleep: Callable[[float], None] = time.sleep):
        self.spec = spec
        self.model = model or os.environ.get("MCG_MODEL") or spec.default_model
        self.base_url = (base_url or os.environ.get(f"MCG_{spec.name.upper()}_BASE_URL") or spec.base_url).rstrip("/")
        self.max_output_tokens = max_output_tokens or spec.max_output_tokens
        self._key = api_key or self._key_from_env()
        self._transport, self._sleep = transport, sleep
        self.truncated = False

    def _key_from_env(self) -> str:
        for name in self.spec.key_envs:
            if os.environ.get(name):
                return os.environ[name]
        raise LLMError(f"kunci API {self.spec.name} tidak ditemukan; set salah satu variabel: {', '.join(self.spec.key_envs)}")

    def describe(self) -> str:
        return f"{self.spec.name}:{self.model}"

    def _redact(self, message: str) -> str:
        return message.replace(self._key, "***")[:ERROR_BODY_CHARS]

    def _post_with_retry(self, purpose: str, url: str, headers: dict, body: dict) -> dict:
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                return self._transport(url, headers, body, HTTP_TIMEOUT_SECONDS)
            except urllib.error.HTTPError as exc:
                detail = self._redact(exc.read().decode(errors="replace"))
                if exc.code not in RETRY_STATUS or attempt == MAX_ATTEMPTS:
                    raise LLMError(f"[{purpose}] {self.describe()} HTTP {exc.code}: {detail}") from None
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                if attempt == MAX_ATTEMPTS:
                    raise LLMError(f"[{purpose}] {self.describe()} gagal terhubung: {self._redact(str(exc))}") from None
            self._sleep(BACKOFF_BASE_SECONDS ** attempt)
        raise AssertionError("tidak tercapai")

    def complete(self, purpose: str, system: str, prompt: str) -> str:
        build, parse = STYLES[self.spec.style]
        url, headers, body = build(self.spec, self.base_url, self.model, self._key, system, prompt, self.max_output_tokens)
        payload = self._post_with_retry(purpose, url, headers, body)
        try:
            text, self.truncated = parse(payload)
        except LLMError as exc:
            raise LLMError(f"[{purpose}] {self.describe()}: {exc}") from None
        return text


# ---------- pabrik ----------
def make_llm(provider: str, model: str | None = None, max_output_tokens: int | None = None) -> LLM:
    if provider == "claude":
        return ClaudeCLI(model)
    if provider not in PROVIDERS:
        raise LLMError(f"penyedia tidak dikenal: {provider} (pilihan: {', '.join(PROVIDER_CHOICES)})")
    return HTTPModel(PROVIDERS[provider], model, max_output_tokens=max_output_tokens)


def build_llm(provider: str = "claude", model: str | None = None, reviewer_provider: str | None = None,
              reviewer_model: str | None = None, max_output_tokens: int | None = None) -> LLM:
    """LLM utama untuk semua langkah; reviewer terpisah (opsional) agar penilaian tidak oleh model penulis kodenya."""
    main = make_llm(provider, model, max_output_tokens)
    if not reviewer_provider and not reviewer_model:
        return main
    reviewer = make_llm(reviewer_provider or provider, reviewer_model, max_output_tokens)
    return RoutedLLM(main, {"review": reviewer})
