"""Parsing keluaran LLM: blok file, JSON, dan listing kode bernomor baris."""
from __future__ import annotations

import json
import re
from pathlib import PurePosixPath

_FILE_BLOCK = re.compile(r"^=== FILE: (?P<path>.+?) ===\n(?P<body>.*?)\n?^=== END FILE ===", re.S | re.M)
_DELETE_LINE = re.compile(r"^=== DELETE: (?P<path>.+?) ===\s*$", re.M)
_FENCE = re.compile(r"^```[\w-]*\n(?P<body>.*?)\n```\s*$", re.S)


class ParseError(ValueError):
    """Keluaran LLM tidak sesuai format yang diminta."""


def safe_path(raw: str) -> str:
    """Normalisasi path relatif dan tolak path yang keluar dari folder proyek."""
    path = PurePosixPath(raw.strip().replace("\\", "/"))
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise ParseError(f"path tidak aman: {raw!r}")
    return str(path)


def _strip_fence(body: str) -> str:
    match = _FENCE.match(body.strip("\n"))
    return match.group("body") if match else body


def parse_files(text: str) -> tuple[dict[str, str], list[str]]:
    """Kembalikan (file_baru_atau_berubah, file_dihapus)."""
    files = {safe_path(m["path"]): _strip_fence(m["body"]).rstrip("\n") + "\n" for m in _FILE_BLOCK.finditer(text)}
    deletes = [safe_path(m["path"]) for m in _DELETE_LINE.finditer(text)]
    if not files and not deletes:
        raise ParseError("tidak ada blok '=== FILE: ... ===' pada keluaran LLM")
    return files, deletes


def extract_json(text: str) -> dict:
    """Ambil objek JSON pertama yang utuh dari teks (toleran terhadap pagar markdown)."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ParseError("tidak ada objek JSON pada keluaran LLM")
    try:
        data = json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        raise ParseError(f"JSON tidak valid: {exc}") from exc
    if not isinstance(data, dict):
        raise ParseError("JSON harus berupa objek")
    return data


def numbered_listing(files: dict[str, str]) -> str:
    """Listing kode dengan nomor baris, agar temuan dapat menunjuk baris yang tepat."""
    blocks = []
    for path in sorted(files):
        lines = files[path].split("\n")
        body = "\n".join(f"{i:>4}| {line}" for i, line in enumerate(lines, 1))
        blocks.append(f"=== {path} ===\n{body}")
    return "\n\n".join(blocks)


def plain_listing(files: dict[str, str]) -> str:
    return "\n\n".join(f"=== FILE: {p} ===\n{files[p].rstrip()}\n=== END FILE ===" for p in sorted(files))


def collapse_spaces(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()
