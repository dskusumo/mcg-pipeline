import json

import pytest

from mcg import gate as gate_mod, review, sonar
from mcg.config import Gate, load_gate
from mcg.gate import VersionEvidence
from mcg.models import AIReview, Finding, SonarReport, TestResult
from mcg.parsing import ParseError, extract_json, parse_files, safe_path


def test_parse_files_and_deletes():
    text = "=== FILE: a/b.py ===\nx = 1\n=== END FILE ===\n=== DELETE: old.py ===\n"
    files, deletes = parse_files(text)
    assert files == {"a/b.py": "x = 1\n"} and deletes == ["old.py"]


def test_parse_files_strips_markdown_fence():
    files, _ = parse_files("=== FILE: m.py ===\n```python\nx = 1\n```\n=== END FILE ===")
    assert files["m.py"] == "x = 1\n"


@pytest.mark.parametrize("bad", ["../x.py", "/etc/passwd", ""])
def test_safe_path_rejects_escape(bad):
    with pytest.raises(ParseError):
        safe_path(bad)


def test_extract_json_tolerates_fences():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}


def test_validate_finding_detects_fabricated_evidence():
    files = {"src/m.py": "def f():\n    return 1\n"}
    ok = {"file": "src/m.py", "line_start": 2, "evidence": "return 1"}
    assert review.validate_finding(ok, files)[0]
    assert not review.validate_finding({**ok, "evidence": "return 2"}, files)[0]
    assert not review.validate_finding({**ok, "line_start": 99}, files)[0]
    assert not review.validate_finding({"file": "nope.py"}, files)[0]


def test_build_review_clamps_scores():
    data = {"scores": {c: {"score": 9} for c in ("modularity", "testability")}}
    built = review.build_review(data, {})
    assert built.scores == {"modularity": 5, "testability": 5}


def test_sonar_parsing_maps_severity_and_rating():
    issues = {"issues": [{"component": "k:src/a.py", "severity": "CRITICAL", "line": 3, "rule": "python:S3776", "message": "m"}]}
    measures = {"component": {"measures": [{"metric": "sqale_rating", "value": "2.0"}, {"metric": "sqale_index", "value": "15"}]}}
    report = sonar.import_report(issues, measures)
    assert report.findings[0].severity == "critical" and report.findings[0].file == "src/a.py"
    assert report.metrics["maintainability_letter"] == "B"


def _evidence(number=1, passed=10, total=10, scores=4, debt="10", letter="1.0", findings=()):
    review_ = AIReview(scores={c: scores for c in ("modularity", "reusability", "analysability", "modifiability", "testability")})
    report = SonarReport(metrics={"sqale_index": debt, "sqale_rating": letter, "maintainability_letter": {"1.0": "A", "3.0": "C"}[letter],
                                  "duplicated_lines_density": "0.0"}, findings=list(findings))
    return VersionEvidence(number, TestResult(total=total, passed=passed), review_, report)


def test_gate_passes_clean_version():
    assert gate_mod.evaluate(load_gate(), _evidence()).passed


@pytest.mark.parametrize("kwargs", [{"passed": 9}, {"scores": 3}, {"letter": "3.0"},
                                    {"findings": [Finding(source="sonar", severity="critical")]},
                                    {"findings": [Finding(source="sonar", severity="major", rule="python:S3776")]}])
def test_gate_fails_each_criterion(kwargs):
    assert not gate_mod.evaluate(load_gate(), _evidence(**kwargs)).passed


def test_select_best_prefers_lowest_debt_and_human_approval_required():
    gate = Gate()
    a, b = _evidence(1, debt="60"), _evidence(2, debt="20")
    result = gate_mod.evaluate(gate, a)
    best = gate_mod.select_best([(a, result), (b, result)])
    assert best.number == 2
    assert gate_mod.final_status(gate, best, None) == "MENUNGGU_PERSETUJUAN"
    assert gate_mod.final_status(gate, best, 2) == "APPROVED"
    assert gate_mod.final_status(gate, None, None) == "REJECTED"
