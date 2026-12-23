"""Konstanta bersama dan konfigurasi gate yang dibaca dari berkas TOML."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, fields
from pathlib import Path

CHARACTERISTICS = ("modularity", "reusability", "analysability", "modifiability", "testability")
SEVERITY_RANK = {"blocker": 5, "critical": 4, "major": 3, "minor": 2, "info": 1}
RATING_ORDER = "ABCDE"
MAX_FEEDBACK_ITEMS = 80
COGNITIVE_COMPLEXITY_RULE = "python:S3776"
DEFAULT_GATE_PATH = Path(__file__).resolve().parent.parent / "gate.toml"


@dataclass(frozen=True)
class TestsGate:
    min_pass_rate: float = 1.0
    min_tests: int = 1


@dataclass(frozen=True)
class SonarGate:
    max_blocker: int = 0
    max_critical: int = 0
    max_maintainability_rating: str = "B"
    max_duplication_pct: float = 3.0
    max_cognitive_complexity: int = 15


@dataclass(frozen=True)
class AIReviewGate:
    min_average: float = 4.0
    min_each: int = 3
    max_blocker_findings: int = 0


@dataclass(frozen=True)
class Gate:
    tests: TestsGate = TestsGate()
    sonar: SonarGate = SonarGate()
    ai_review: AIReviewGate = AIReviewGate()
    require_human_approval: bool = True
    max_iterations: int = 3


def _section(cls, raw: dict):
    """Bangun dataclass section dari dict, abaikan kunci yang tidak dikenal."""
    known = {f.name for f in fields(cls)}
    return cls(**{k: v for k, v in raw.items() if k in known})


def load_gate(path: Path | None = None) -> Gate:
    data = tomllib.loads(Path(path or DEFAULT_GATE_PATH).read_text(encoding="utf-8"))
    return Gate(
        tests=_section(TestsGate, data.get("tests", {})),
        sonar=_section(SonarGate, data.get("sonar", {})),
        ai_review=_section(AIReviewGate, data.get("ai_review", {})),
        require_human_approval=bool(data.get("human", {}).get("require_approval", True)),
        max_iterations=int(data.get("loop", {}).get("max_iterations", 3)),
    )
