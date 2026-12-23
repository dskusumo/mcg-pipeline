"""Langkah refactor: gabungkan umpan balik review AI, SonarQube, dan tes gagal, lalu terapkan patch."""
from __future__ import annotations

from . import prompts
from .config import MAX_FEEDBACK_ITEMS, SEVERITY_RANK
from .llm import LLM
from .models import AIReview, Finding, GateResult, SonarReport, TestResult
from .parsing import parse_files, plain_listing
from .workspace import Workspace


def _by_severity(findings: list[Finding]) -> list[Finding]:
    return sorted(findings, key=lambda f: -SEVERITY_RANK.get(f.severity, 0))


def _format_finding(f: Finding) -> str:
    where = f" [{f.file}:{f.line}]" if f.file and f.line else (f" [{f.file}]" if f.file else "")
    rule = f", {f.rule}" if f.rule else ""
    fix = f" -> Perbaikan: {f.recommendation}" if f.recommendation else ""
    quote = f" | kode: {f.evidence}" if f.evidence else ""
    return f"- ({f.severity}{rule}){where} {f.title}{(': ' + f.description) if f.description else ''}{fix}{quote}"


def _review_section(review: AIReview) -> list[str]:
    scores = ", ".join(f"{c} {s}/5" for c, s in review.scores.items())
    lines = ["## Umpan balik review AI", f"Skor: {scores}. {review.summary}"]
    lines += [_format_finding(f) for f in _by_severity(review.valid_findings)]
    lines += [f"- Prioritas {r.get('priority', '')}: {r.get('action', '')}" for r in review.recommendations]
    return lines


def _sonar_section(sonar: SonarReport) -> list[str]:
    metrics = ", ".join(f"{k}={v}" for k, v in sonar.metrics.items())
    ordered = _by_severity(sonar.findings)
    lines = ["## Laporan SonarQube", f"Metrik: {metrics}"]
    lines += [_format_finding(f) for f in ordered[:MAX_FEEDBACK_ITEMS]]
    if len(ordered) > MAX_FEEDBACK_ITEMS:
        lines.append(f"- ... dan {len(ordered) - MAX_FEEDBACK_ITEMS} temuan lain dengan severity lebih rendah.")
    return lines


def _tests_section(tests: TestResult) -> list[str]:
    if tests.pass_rate >= 1.0 and not tests.errors:
        return []
    return ["## Tes yang gagal (WAJIB diperbaiki tanpa mengubah perilaku yang diminta spesifikasi)", tests.output]


def build_feedback(review: AIReview, sonar: SonarReport, tests: TestResult, gate_result: GateResult) -> str:
    failed = [f"- {c.name}: diharapkan {c.expected}, aktual {c.actual}" for c in gate_result.failed_checks]
    sections = [["## Kriteria gate yang belum terpenuhi", *failed], _tests_section(tests),
                _sonar_section(sonar), _review_section(review)]
    return "\n".join("\n".join(s) for s in sections if s)


def refactor_iteration(llm: LLM, ws: Workspace, base: int, feedback: str, original_prompt: str) -> int:
    """Buat versi baru dari `base` dengan menerapkan patch hasil LLM; kembalikan nomor versi baru."""
    prompt = (f"Prompt asli pembuat kode (konteks):\n{original_prompt}\n\nKode saat ini:\n"
              f"{plain_listing(ws.read_code(base))}\n\n{feedback}\n\nTerapkan perbaikan sekarang.")
    files, deletes = parse_files(llm.complete("refactor", prompts.PATCH_SYSTEM, prompt))
    number = ws.next_iteration()
    ws.clone_code(base, number)
    ws.write_code(number, files, deletes)
    ws.save_json(f"v{number}/meta.json", {"label": f"refactor dari v{base}", "parent": base})
    return number
