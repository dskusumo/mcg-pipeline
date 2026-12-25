"""Laporan Markdown seluruh run dan ekspor versi terpilih ke folder `final/`."""
from __future__ import annotations

import shutil

from .gate import VersionEvidence, technical_debt_minutes
from .models import GateResult
from .pipeline import Pipeline

STATUS_LABEL = {"APPROVED": "APPROVED", "REJECTED": "REJECTED", "MENUNGGU_PERSETUJUAN": "LOLOS GATE, MENUNGGU PERSETUJUAN MANUSIA"}


def _summary_row(ev: VersionEvidence, res: GateResult) -> str:
    sonar, review = ev.sonar, ev.review
    cells = [f"v{ev.number}", f"{ev.tests.passed}/{ev.tests.total}", str(review.average),
             str(len(sonar.findings)), sonar.metrics.get("maintainability_letter", "?"),
             f"{technical_debt_minutes(ev):.0f} mnt", f"{sonar.metric_float('duplicated_lines_density')}%",
             "LOLOS" if res.passed else "GAGAL"]
    return "| " + " | ".join(cells) + " |"


def _checks_table(res: GateResult) -> list[str]:
    rows = ["| Kriteria | Ambang | Hasil | |", "|---|---|---|---|"]
    rows += [f"| {c.name} | {c.expected} | {c.actual} | {'OK' if c.passed else 'GAGAL'} |" for c in res.checks]
    return rows


def render_report(pipe: Pipeline) -> str:
    ws = pipe.ws
    versions = pipe.assessed_versions()
    status, selected = pipe.status()
    lines = [f"# Laporan MCG: {ws.root.name}", "", f"**Status akhir: {STATUS_LABEL[status]}**"
             + (f" (versi terpilih: v{selected.number})" if selected else ""), "",
             f"Model LLM: {pipe._state().get('models', 'tidak diketahui')}", "",
             "## Kebutuhan", ws.read_text("requirement.txt").strip(), "",
             "## Spesifikasi", pipe.load_spec().to_text(), "",
             "## Prompt maintainability-aware", "```text", ws.read_text("prompt.txt").strip(), "```", "",
             "## Ringkasan versi", "| Versi | Tes | Skor AI | Issue Sonar | Rating | Tech debt | Duplikasi | Gate |",
             "|---|---|---|---|---|---|---|---|"]
    lines += [_summary_row(ev, res) for ev, res in versions]
    for ev, res in versions:
        lines += ["", f"## Gate v{ev.number}", *_checks_table(res), "", f"Ringkasan review AI: {ev.review.summary}"]
    return "\n".join(lines) + "\n"


def write_report(pipe: Pipeline) -> str:
    text = render_report(pipe)
    pipe.ws.write_text("REPORT.md", text)
    return text


def export_final(pipe: Pipeline) -> int | None:
    """Salin versi terpilih (bila sudah APPROVED) ke `final/`; kembalikan nomor versinya."""
    status, selected = pipe.status()
    if status != "APPROVED" or selected is None:
        return None
    target = pipe.ws.root / "final"
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(pipe.ws.code_dir(selected.number), target)
    return selected.number
