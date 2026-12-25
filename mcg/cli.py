"""Antarmuka baris perintah: `python -m mcg <perintah>`."""
from __future__ import annotations

import argparse
from pathlib import Path

from . import report, sonar
from .providers import PROVIDER_CHOICES, build_llm
from .config import load_gate
from .llm import LLMError, describe
from .pipeline import Pipeline
from .workspace import Workspace

DEFAULT_RUNS_DIR = Path("runs")


def _pipeline(args: argparse.Namespace) -> Pipeline:
    llm = build_llm(args.provider, args.model, args.reviewer_provider, args.reviewer_model, args.max_output_tokens)
    print(f"Model LLM: {describe(llm)}")
    return Pipeline(Workspace(args.runs_dir / args.name), llm, load_gate(args.gate))


def _confirm(question: str, assume_yes: bool) -> bool:
    return assume_yes or input(f"{question} [y/N] ").strip().lower() == "y"


def cmd_new(args) -> None:
    pipe = _pipeline(args)
    requirement = args.text or Path(args.file).read_text(encoding="utf-8")
    pipe.start(requirement, args.language)
    print(f"Run dibuat di {pipe.ws.root}")


def cmd_auto(args) -> None:
    """Alur penuh: spec -> (persetujuan) -> prompt -> kode -> loop perbaikan -> seleksi -> laporan."""
    pipe = _pipeline(args)
    print(pipe.make_spec().to_text())
    if not _confirm("\nSetujui spec ini?", args.yes):
        return print("Dihentikan: spec belum disetujui. Ubah spec.json lalu jalankan `prompt`/`generate`.")
    print("\n--- PROMPT MAINTAINABILITY-AWARE ---\n" + pipe.make_prompt())
    print(f"\n[v{pipe.generate()}] kode awal dan tes fungsional dibuat.")
    pipe.run_loop()
    _finish(pipe)


def _finish(pipe: Pipeline) -> None:
    report.write_report(pipe)
    status, selected = pipe.status()
    print(f"\nStatus: {status}" + (f" (versi terpilih v{selected.number})" if selected else ""))
    print(f"Laporan: {pipe.ws.root / 'REPORT.md'}")


def cmd_resume(args) -> None:
    pipe = _pipeline(args)
    pipe.resume()
    _finish(pipe)


def cmd_assess(args) -> None:
    pipe = _pipeline(args)
    imported = sonar.load_import_files(args.sonar_issues, args.sonar_measures) if args.sonar_issues else None
    _, result = pipe.assess(args.version, imported)
    for check in result.checks:
        print(f"{'OK   ' if check.passed else 'GAGAL'} {check.name}: {check.actual} (ambang {check.expected})")


def cmd_approve(args) -> None:
    pipe = _pipeline(args)
    pipe.approve(args.version)
    exported = report.export_final(pipe)
    _finish(pipe)
    print(f"Kode final diekspor dari v{exported} ke {pipe.ws.root / 'final'}")


def cmd_report(args) -> None:
    _finish(_pipeline(args))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mcg", description="Pipeline pembuatan kode yang maintainable")
    parser.add_argument("--runs-dir", type=Path, default=DEFAULT_RUNS_DIR)
    parser.add_argument("--gate", type=Path, default=None, help="berkas gate.toml")
    model = parser.add_argument_group("model LLM (kunci API dibaca dari OPENAI_API_KEY, GEMINI_API_KEY, DEEPSEEK_API_KEY)")
    model.add_argument("--provider", choices=PROVIDER_CHOICES, default="claude", help="penyedia LLM utama (default: claude)")
    model.add_argument("--model", help="nama model; default per penyedia (atau env MCG_MODEL)")
    model.add_argument("--max-output-tokens", type=int, help="batas token keluaran per jawaban")
    model.add_argument("--reviewer-provider", choices=PROVIDER_CHOICES, help="penyedia terpisah khusus review AI (disarankan beda dari penulis kode)")
    model.add_argument("--reviewer-model", help="model khusus review AI")
    sub = parser.add_subparsers(dest="command", required=True)

    new = sub.add_parser("new", help="buat run baru dari kebutuhan")
    new.add_argument("name")
    new.add_argument("--language", default="Python")
    source = new.add_mutually_exclusive_group(required=True)
    source.add_argument("--text")
    source.add_argument("--file")
    new.set_defaults(func=cmd_new)

    auto = sub.add_parser("auto", help="jalankan seluruh alur untuk run yang sudah dibuat")
    auto.add_argument("name")
    auto.add_argument("--yes", action="store_true", help="setujui spec otomatis")
    auto.set_defaults(func=cmd_auto)

    resume = sub.add_parser("resume", help="lanjutkan loop nilai-perbaiki dari versi terakhir")
    resume.add_argument("name")
    resume.set_defaults(func=cmd_resume)

    assess = sub.add_parser("assess", help="nilai satu versi (tes, review AI, Sonar, gate)")
    assess.add_argument("name")
    assess.add_argument("version", type=int)
    assess.add_argument("--sonar-issues", type=Path, help="JSON hasil api/issues/search (impor manual)")
    assess.add_argument("--sonar-measures", type=Path, help="JSON hasil api/measures/component (impor manual)")
    assess.set_defaults(func=cmd_assess)

    approve = sub.add_parser("approve", help="persetujuan manusia untuk versi terpilih, lalu ekspor")
    approve.add_argument("name")
    approve.add_argument("version", type=int)
    approve.set_defaults(func=cmd_approve)

    rep = sub.add_parser("report", help="tulis ulang REPORT.md dan tampilkan status")
    rep.add_argument("name")
    rep.set_defaults(func=cmd_report)
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except LLMError as error:
        raise SystemExit(f"Error LLM: {error}") from None
