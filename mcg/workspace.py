"""Penyimpanan satu run di disk: spec, prompt, versi kode, dan laporan per versi."""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

IGNORED_PARTS = {"__pycache__", ".pytest_cache", ".scannerwork", ".git", "functional_tests"}
ITERATION_DIR = re.compile(r"^v(\d+)$")


class Workspace:
    def __init__(self, root: Path):
        self.root = Path(root)

    def create(self) -> "Workspace":
        self.root.mkdir(parents=True, exist_ok=True)
        return self

    # --- berkas umum ---
    def write_text(self, rel: str, text: str) -> None:
        target = self.root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def read_text(self, rel: str) -> str:
        return (self.root / rel).read_text(encoding="utf-8")

    def exists(self, rel: str) -> bool:
        return (self.root / rel).exists()

    def save_json(self, rel: str, data: Any) -> None:
        self.write_text(rel, json.dumps(data, ensure_ascii=False, indent=2))

    def load_json(self, rel: str) -> Any:
        return json.loads(self.read_text(rel))

    # --- iterasi ---
    def iteration_dir(self, number: int) -> Path:
        return self.root / f"v{number}"

    def code_dir(self, number: int) -> Path:
        return self.iteration_dir(number) / "code"

    def iterations(self) -> list[int]:
        found = [int(m.group(1)) for p in self.root.glob("v*") if (m := ITERATION_DIR.match(p.name))]
        return sorted(found)

    def next_iteration(self) -> int:
        return (self.iterations() or [0])[-1] + 1

    def write_code(self, number: int, files: dict[str, str], deletes: list[str] = ()) -> None:
        code = self.code_dir(number)
        code.mkdir(parents=True, exist_ok=True)
        for rel in deletes:
            (code / rel).unlink(missing_ok=True)
        for rel, content in files.items():
            target = code / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

    def read_code(self, number: int) -> dict[str, str]:
        code = self.code_dir(number)
        files = {}
        for path in sorted(code.rglob("*")):
            rel = path.relative_to(code)
            if path.is_file() and not IGNORED_PARTS.intersection(rel.parts) and path.suffix != ".pyc":
                try:
                    files[rel.as_posix()] = path.read_text(encoding="utf-8")
                except UnicodeDecodeError:
                    continue  # berkas biner bukan bagian dari kode yang dinilai
        return files

    def clone_code(self, source: int, target: int) -> None:
        shutil.copytree(self.code_dir(source), self.code_dir(target), ignore=shutil.ignore_patterns(*IGNORED_PARTS))

    def install_functional_tests(self, number: int) -> None:
        """Salin tes fungsional beku ke versi ini agar versi apa pun dinilai dengan tes yang sama."""
        source = self.root / "functional_tests"
        if source.is_dir():
            target = self.code_dir(number) / "functional_tests"
            shutil.rmtree(target, ignore_errors=True)
            shutil.copytree(source, target)
