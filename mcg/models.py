"""Model data pipeline. Semua dapat diserialisasi ke JSON lewat to_dict/from_dict."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields

from .config import CHARACTERISTICS


class Serializable:
    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict):
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})


@dataclass
class Spec(Serializable):
    title: str = ""
    summary: str = ""
    requirements: list[str] = field(default_factory=list)
    constraints: list[str] = field(default_factory=list)
    quality_goals: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)

    def to_text(self) -> str:
        parts = [f"Judul: {self.title}", f"Ringkasan: {self.summary}"]
        for label, items in (("Requirements", self.requirements), ("Constraints", self.constraints),
                             ("Quality goals", self.quality_goals), ("Assumptions", self.assumptions)):
            if items:
                parts.append(label + ":\n" + "\n".join(f"- {item}" for item in items))
        return "\n\n".join(parts)


@dataclass
class Finding(Serializable):
    source: str = "ai"            # "ai" | "sonar"
    severity: str = "minor"
    title: str = ""
    description: str = ""
    file: str | None = None
    line: int | None = None
    rule: str | None = None
    characteristic: str = "general"
    recommendation: str = ""
    evidence: str = ""
    valid: bool = True
    note: str = ""


@dataclass
class AIReview(Serializable):
    scores: dict[str, int] = field(default_factory=dict)
    rationales: dict[str, str] = field(default_factory=dict)
    summary: str = ""
    findings: list[Finding] = field(default_factory=list)
    recommendations: list[dict] = field(default_factory=list)

    @property
    def average(self) -> float | None:
        values = [self.scores[c] for c in CHARACTERISTICS if c in self.scores]
        return round(sum(values) / len(values), 2) if values else None

    @property
    def valid_findings(self) -> list[Finding]:
        return [f for f in self.findings if f.valid]

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "AIReview":
        review = super().from_dict(data)
        review.findings = [Finding.from_dict(f) for f in data.get("findings", [])]
        return review


@dataclass
class SonarReport(Serializable):
    project_key: str = ""
    origin: str = "scanner"       # "scanner" | "import"
    quality_gate: str = "NONE"
    metrics: dict[str, str] = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)

    def metric_float(self, name: str, default: float = 0.0) -> float:
        try:
            return float(self.metrics.get(name, default))
        except (TypeError, ValueError):
            return default

    def count_severity(self, severity: str) -> int:
        return sum(1 for f in self.findings if f.severity == severity)

    @classmethod
    def from_dict(cls, data: dict) -> "SonarReport":
        report = super().from_dict(data)
        report.findings = [Finding.from_dict(f) for f in data.get("findings", [])]
        return report


@dataclass
class TestResult(Serializable):
    __test__ = False  # bukan kelas tes pytest
    total: int = 0
    passed: int = 0
    failed: int = 0
    errors: int = 0
    coverage: float | None = None
    output: str = ""

    @property
    def pass_rate(self) -> float:
        return self.passed / self.total if self.total else 0.0


@dataclass
class CheckResult(Serializable):
    name: str = ""
    expected: str = ""
    actual: str = ""
    passed: bool = False


@dataclass
class GateResult(Serializable):
    checks: list[CheckResult] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.checks)

    @property
    def failed_checks(self) -> list[CheckResult]:
        return [c for c in self.checks if not c.passed]

    @classmethod
    def from_dict(cls, data: dict) -> "GateResult":
        return cls(checks=[CheckResult.from_dict(c) for c in data.get("checks", [])])

    def to_dict(self) -> dict:
        return {"passed": self.passed, "checks": [c.to_dict() for c in self.checks]}
