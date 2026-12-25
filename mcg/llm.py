"""Antarmuka LLM. Default: Claude Code CLI (`claude -p`) sehingga tidak perlu API key terpisah."""
from __future__ import annotations

import os
import subprocess
import tempfile
from typing import Callable, Protocol

from .parsing import parse_files

CLAUDE_TIMEOUT_SECONDS = 900
MAX_CONTINUATIONS = 4


class LLMError(RuntimeError):
    """Pemanggilan LLM gagal."""


class LLM(Protocol):
    def complete(self, purpose: str, system: str, prompt: str) -> str: ...


class ClaudeCLI:
    """Memanggil `claude -p` tanpa tool dan tanpa menyimpan sesi."""

    truncated = False  # CLI tidak melaporkan pemotongan

    def __init__(self, model: str | None = None, timeout: int = CLAUDE_TIMEOUT_SECONDS):
        self.model = model or os.environ.get("MCG_MODEL")
        self.timeout = timeout

    def describe(self) -> str:
        return f"claude:{self.model or 'default'}"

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


class RoutedLLM:
    """Mengarahkan langkah tertentu (mis. 'review') ke LLM lain; sisanya ke LLM utama."""

    def __init__(self, default: LLM, overrides: dict[str, LLM]):
        self.default, self.overrides = default, overrides
        self.truncated = False

    def complete(self, purpose: str, system: str, prompt: str) -> str:
        target = self.overrides.get(purpose, self.default)
        text = target.complete(purpose, system, prompt)
        self.truncated = getattr(target, "truncated", False)
        return text

    def describe(self) -> str:
        extra = ", ".join(f"{k}={describe(v)}" for k, v in self.overrides.items())
        return f"{describe(self.default)} ({extra})"


def describe(llm: LLM) -> str:
    return llm.describe() if hasattr(llm, "describe") else "tidak diketahui"


def _try_parse_files(text: str) -> tuple[dict[str, str], list[str]]:
    try:
        return parse_files(text)
    except ValueError:
        return {}, []


def complete_files(llm: LLM, purpose: str, system: str, prompt: str) -> tuple[dict[str, str], list[str]]:
    """Minta blok berkas; bila jawaban terpotong, pertahankan berkas yang selesai dan minta LLM melanjutkan sisanya."""
    files: dict[str, str] = {}
    deletes: list[str] = []
    request = prompt
    for _ in range(MAX_CONTINUATIONS + 1):
        text = llm.complete(purpose, system, request)
        new_files, new_deletes = _try_parse_files(text)
        progress = bool(set(new_files) - set(files)) or bool(set(new_deletes) - set(deletes))
        files.update(new_files)
        deletes += [d for d in new_deletes if d not in deletes]
        if not getattr(llm, "truncated", False):
            if not files and not deletes:
                raise LLMError(f"[{purpose}] tidak ada blok '=== FILE: ... ===' pada keluaran LLM")
            return files, deletes
        if not progress:
            raise LLMError(f"[{purpose}] jawaban terpotong sebelum ada berkas yang selesai; naikkan --max-output-tokens atau perkecil kebutuhan")
        request = (f"{prompt}\n\nJawaban sebelumnya terpotong. Berkas yang SUDAH selesai (jangan ditulis ulang): {', '.join(files)}.\n"
                   "Tulis HANYA berkas yang belum ada (termasuk berkas yang terpotong) dengan format yang sama.")
    raise LLMError(f"[{purpose}] masih terpotong setelah {MAX_CONTINUATIONS} kali lanjutan")
