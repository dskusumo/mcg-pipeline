"""Menjalankan pytest (+ coverage) pada satu versi kode dan membaca hasilnya dari JUnit XML."""
from __future__ import annotations

import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from .models import TestResult

PYTEST_TIMEOUT_SECONDS = 300
OUTPUT_TAIL_CHARS = 4000
TEST_DIRS = ("tests", "functional_tests")


def _parse_junit(path: Path) -> tuple[int, int, int, int]:
    """Kembalikan (total, passed, failed, errors)."""
    if not path.exists():
        return 0, 0, 0, 0
    suite = ET.parse(path).getroot()
    suite = suite if suite.tag == "testsuite" else suite.find("testsuite")
    total, failed = int(suite.get("tests", 0)), int(suite.get("failures", 0))
    errors, skipped = int(suite.get("errors", 0)), int(suite.get("skipped", 0))
    return total, total - failed - errors - skipped, failed, errors


def _coverage_percent(path: Path) -> float | None:
    if not path.exists():
        return None
    rate = ET.parse(path).getroot().get("line-rate")
    return round(float(rate) * 100, 1) if rate is not None else None


def _command(report_dir: Path, targets: list[str]) -> list[str]:
    return [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--cov=src",
            f"--cov-report=xml:{report_dir / 'coverage.xml'}", f"--junitxml={report_dir / 'junit.xml'}", *targets]


def run_tests(code_dir: Path, report_dir: Path) -> TestResult:
    code_dir, report_dir = code_dir.resolve(), report_dir.resolve()  # cwd pytest = code_dir; path relatif akan salah arah
    targets = [d for d in TEST_DIRS if (code_dir / d).is_dir()]
    if not targets:
        return TestResult(output="tidak ada folder tes")
    rc_file = report_dir / ".coveragerc"
    rc_file.write_text("[run]\nrelative_files = True\n", encoding="utf-8")  # path relatif agar cocok dengan Sonar
    env = {**os.environ, "COVERAGE_RCFILE": str(rc_file), "PYTHONPATH": str(code_dir / "src"), "PYTHONDONTWRITEBYTECODE": "1",
           "COVERAGE_FILE": str(report_dir / ".coverage")}
    for stale in ("junit.xml", "coverage.xml"):
        (report_dir / stale).unlink(missing_ok=True)
    try:
        done = subprocess.run(_command(report_dir, targets), cwd=code_dir, env=env, text=True, capture_output=True,
                              timeout=PYTEST_TIMEOUT_SECONDS, check=False)
        output = (done.stdout + done.stderr)[-OUTPUT_TAIL_CHARS:]
    except subprocess.TimeoutExpired:
        return TestResult(errors=1, output=f"pytest melewati batas waktu {PYTEST_TIMEOUT_SECONDS}s")
    total, passed, failed, errors = _parse_junit(report_dir / "junit.xml")
    if total == 0 and done.returncode != 0:
        errors = 1  # gagal sebelum tes terkumpul (mis. import error)
    return TestResult(total, passed, failed, errors, _coverage_percent(report_dir / "coverage.xml"), output)
