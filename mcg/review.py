"""Langkah review AI: skor ISO/IEC 25010 dan temuan yang divalidasi terhadap kode sebenarnya."""
from __future__ import annotations

from . import prompts
from .config import CHARACTERISTICS, SEVERITY_RANK
from .llm import LLM
from .models import AIReview, Finding
from .parsing import collapse_spaces, extract_json, numbered_listing

MIN_SCORE, MAX_SCORE = 1, 5


def _match_file(files: dict[str, str], raw: str | None) -> str | None:
    if not raw:
        return None
    name = str(raw).strip().replace("\\", "/").removeprefix("./")
    if name in files:
        return name
    hits = [f for f in files if f.endswith("/" + name) or name.endswith("/" + f)]
    return hits[0] if len(hits) == 1 else None


def _to_int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def validate_finding(raw: dict, files: dict[str, str]) -> tuple[bool, str, str | None]:
    """Temuan valid bila file ada, baris dalam jangkauan, dan kutipan benar-benar muncul pada file."""
    if not raw.get("file"):
        return True, "temuan tingkat proyek", None
    path = _match_file(files, raw["file"])
    if path is None:
        return False, f"file tidak ditemukan: {raw['file']}", None
    line, total = _to_int(raw.get("line_start")), len(files[path].split("\n"))
    if line is not None and not 1 <= line <= total:
        return False, f"baris {line} di luar jangkauan (file {total} baris)", path
    evidence = raw.get("evidence")
    if evidence and collapse_spaces(evidence) not in collapse_spaces(files[path]):
        return False, "kutipan evidence tidak ditemukan pada file", path
    return True, "", path


def _clamp_score(value) -> int | None:
    try:
        number = round(float(value))
    except (TypeError, ValueError):
        return None
    return max(MIN_SCORE, min(MAX_SCORE, number))


def _build_finding(index: int, raw: dict, files: dict[str, str]) -> Finding:
    valid, note, path = validate_finding(raw, files)
    severity = str(raw.get("severity", "")).lower()
    characteristic = str(raw.get("characteristic", "")).lower()
    return Finding(
        source="ai", severity=severity if severity in SEVERITY_RANK else "minor",
        title=str(raw.get("title", "")), description=str(raw.get("description", "")),
        file=path or (str(raw["file"]) if raw.get("file") else None), line=_to_int(raw.get("line_start")),
        rule=f"AI-{index}", characteristic=characteristic if characteristic in CHARACTERISTICS else "general",
        recommendation=str(raw.get("recommendation", "")), evidence=str(raw.get("evidence", "")), valid=valid, note=note,
    )


def build_review(data: dict, files: dict[str, str]) -> AIReview:
    scores, rationales = {}, {}
    for char in CHARACTERISTICS:
        entry = (data.get("scores") or {}).get(char) or {}
        score = _clamp_score(entry.get("score"))
        if score is not None:
            scores[char] = score
        rationales[char] = str(entry.get("rationale", ""))
    findings = [_build_finding(i, f, files) for i, f in enumerate(data.get("findings") or [], 1) if isinstance(f, dict)]
    recommendations = [r for r in data.get("recommendations") or [] if isinstance(r, dict)]
    return AIReview(scores=scores, rationales=rationales, summary=str(data.get("summary", "")),
                    findings=findings, recommendations=recommendations)


def review_code(llm: LLM, files: dict[str, str]) -> AIReview:
    if not files:
        raise ValueError("versi ini belum punya kode")
    text = llm.complete("review", prompts.REVIEW_SYSTEM, numbered_listing(files))
    return build_review(extract_json(text), files)
