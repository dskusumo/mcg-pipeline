"""Gate seleksi akhir: evaluasi satu versi dan pemilihan versi terbaik yang lolos."""
from __future__ import annotations

from dataclasses import dataclass

from .config import COGNITIVE_COMPLEXITY_RULE, RATING_ORDER, Gate
from .models import AIReview, CheckResult, GateResult, SonarReport, TestResult


@dataclass
class VersionEvidence:
    """Bukti lengkap satu versi: semua masukan yang dibutuhkan gate."""
    number: int
    tests: TestResult
    review: AIReview
    sonar: SonarReport


def _check(name: str, expected: str, actual: str, passed: bool) -> CheckResult:
    return CheckResult(name=name, expected=expected, actual=actual, passed=bool(passed))


def _rating_rank(letter: str) -> int:
    return RATING_ORDER.index(letter) if letter in RATING_ORDER else len(RATING_ORDER)


def _test_checks(gate: Gate, tests: TestResult) -> list[CheckResult]:
    return [
        _check("Tes lulus", f"{gate.tests.min_pass_rate:.0%}", f"{tests.passed}/{tests.total} ({tests.pass_rate:.0%})",
               tests.pass_rate >= gate.tests.min_pass_rate and tests.errors == 0),
        _check("Jumlah tes", f">= {gate.tests.min_tests}", str(tests.total), tests.total >= gate.tests.min_tests),
    ]


def _sonar_checks(gate: Gate, sonar: SonarReport) -> list[CheckResult]:
    letter = sonar.metrics.get("maintainability_letter", "?")
    cognitive = sum(1 for f in sonar.findings if f.rule == COGNITIVE_COMPLEXITY_RULE)
    duplication = sonar.metric_float("duplicated_lines_density")
    return [
        _check("Sonar: issue Blocker", f"<= {gate.sonar.max_blocker}", str(sonar.count_severity("blocker")),
               sonar.count_severity("blocker") <= gate.sonar.max_blocker),
        _check("Sonar: issue Critical", f"<= {gate.sonar.max_critical}", str(sonar.count_severity("critical")),
               sonar.count_severity("critical") <= gate.sonar.max_critical),
        _check("Sonar: rating maintainability", f"<= {gate.sonar.max_maintainability_rating}", letter,
               _rating_rank(letter) <= _rating_rank(gate.sonar.max_maintainability_rating)),
        _check("Sonar: duplikasi", f"<= {gate.sonar.max_duplication_pct}%", f"{duplication}%",
               duplication <= gate.sonar.max_duplication_pct),
        _check("Sonar: kompleksitas kognitif", f"0 fungsi > {gate.sonar.max_cognitive_complexity}", f"{cognitive} fungsi",
               cognitive == 0),
    ]


def _review_checks(gate: Gate, review: AIReview) -> list[CheckResult]:
    average = review.average
    lowest = min(review.scores.values()) if review.scores else None
    blockers = sum(1 for f in review.valid_findings if f.severity == "blocker")
    return [
        _check("Review AI: rata-rata skor", f">= {gate.ai_review.min_average}", str(average),
               average is not None and average >= gate.ai_review.min_average),
        _check("Review AI: skor terendah", f">= {gate.ai_review.min_each}", str(lowest),
               lowest is not None and lowest >= gate.ai_review.min_each),
        _check("Review AI: temuan blocker valid", f"<= {gate.ai_review.max_blocker_findings}", str(blockers),
               blockers <= gate.ai_review.max_blocker_findings),
    ]


def evaluate(gate: Gate, evidence: VersionEvidence) -> GateResult:
    """Evaluasi otomatis. Persetujuan manusia ditangani terpisah (lihat `final_status`)."""
    checks = _test_checks(gate, evidence.tests) + _sonar_checks(gate, evidence.sonar) + _review_checks(gate, evidence.review)
    return GateResult(checks=checks)


def technical_debt_minutes(evidence: VersionEvidence) -> float:
    return evidence.sonar.metric_float("sqale_index")


def select_best(passing: list[tuple[VersionEvidence, GateResult]]) -> VersionEvidence | None:
    """Pemenang: technical debt Sonar terendah; seri dipecahkan skor review lebih tinggi lalu versi lebih baru."""
    if not passing:
        return None
    best = min(passing, key=lambda p: (technical_debt_minutes(p[0]), -(p[0].review.average or 0), -p[0].number))
    return best[0]


def final_status(gate: Gate, selected: VersionEvidence | None, approved_version: int | None) -> str:
    if selected is None:
        return "REJECTED"
    if not gate.require_human_approval or approved_version == selected.number:
        return "APPROVED"
    return "MENUNGGU_PERSETUJUAN"
