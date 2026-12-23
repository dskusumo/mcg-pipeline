"""Antarmuka LLM. Default: Claude Code CLI (`claude -p`) sehingga tidak perlu API key terpisah."""
from __future__ import annotations

import os
import subprocess
import tempfile
from typing import Callable, Protocol

CLAUDE_TIMEOUT_SECONDS = 900


class LLMError(RuntimeError):
    """Pemanggilan LLM gagal."""


class LLM(Protocol):
    def complete(self, purpose: str, system: str, prompt: str) -> str: ...


class ClaudeCLI:
    """Memanggil `claude -p` tanpa tool dan tanpa menyimpan sesi."""

    def __init__(self, model: str | None = None, timeout: int = CLAUDE_TIMEOUT_SECONDS):
        self.model = model or os.environ.get("MCG_MODEL")
        self.timeout = timeout

    def _command(self, system: str) -> list[str]:
        cmd = ["claude", "-p", "--output-format", "text", "--tools", "", "--no-session-persistence",
               "--system-prompt", system]
        return cmd + (["--model", self.model] if self.model else [])

    def complete(self, purpose: str, system: str, prompt: str) -> str:
        with tempfile.TemporaryDirectory() as cwd:  # cwd kosong: tidak ada CLAUDE.md proyek yang ikut terbaca
            try:
                done = subprocess.run(self._command(system), input=prompt, text=True, capture_output=True,
                                      timeout=self.timeout, cwd=cwd, check=False)
            except subprocess.TimeoutExpired as exc:
                raise LLMError(f"[{purpose}] LLM melewati batas waktu {self.timeout}s") from exc
        if done.returncode != 0 or not done.stdout.strip():
            raise LLMError(f"[{purpose}] claude gagal (kode {done.returncode}): {done.stderr.strip()[:500]}")
        return done.stdout


class ScriptedLLM:
    """LLM tiruan untuk tes: `responder(purpose, system, prompt)` menentukan jawaban."""

    def __init__(self, responder: Callable[[str, str, str], str]):
        self.responder = responder
        self.calls: list[str] = []

    def complete(self, purpose: str, system: str, prompt: str) -> str:
        self.calls.append(purpose)
        return self.responder(purpose, system, prompt)
