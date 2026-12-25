"""Orkestrasi alur: kebutuhan -> spec -> prompt -> kode -> (tes, review, Sonar, gate, refactor)* -> seleksi akhir."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Callable

from . import codegen, gate as gate_mod, refactor, review as review_mod, sonar, testrun
from .config import Gate
from .gate import VersionEvidence
from .llm import LLM, describe
from .models import AIReview, GateResult, SonarReport, Spec, TestResult
from .workspace import Workspace

SonarAnalyzer = Callable[[Path, str], SonarReport]
KEY_UNSAFE = re.compile(r"[^A-Za-z0-9_.:-]")


class Pipeline:
    def __init__(self, ws: Workspace, llm: LLM, gate: Gate, analyzer: SonarAnalyzer = sonar.analyze,
                 log: Callable[[str], None] = print):
        self.ws, self.llm, self.gate, self.analyzer, self.log = ws, llm, gate, analyzer, log

    # ---------- state ----------
    def _state(self) -> dict:
        return self.ws.load_json("state.json") if self.ws.exists("state.json") else {}

    def _update_state(self, **changes) -> None:
        self.ws.save_json("state.json", {**self._state(), **changes})

    # ---------- langkah 0-4 ----------
    def start(self, requirement: str, language: str = "Python") -> None:
        self.ws.create()
        self.ws.write_text("requirement.txt", requirement)
        self._update_state(language=language, approved_version=None)

    def make_spec(self) -> Spec:
        state, requirement = self._state(), self.ws.read_text("requirement.txt")
        spec = codegen.build_spec(self.llm, requirement, state["language"])
        self.ws.save_json("spec.json", spec.to_dict())
        return spec

    def load_spec(self) -> Spec:
        return Spec.from_dict(self.ws.load_json("spec.json"))

    def make_prompt(self) -> str:
        text = codegen.build_maintainability_prompt(self.llm, self.load_spec(), self._state()["language"], self.gate)
        self.ws.write_text("prompt.txt", text)
        return text

    def generate(self) -> int:
        number = codegen.generate_initial_code(self.llm, self.ws, self.ws.read_text("prompt.txt"))
        spec, requirement = self.load_spec(), self.ws.read_text("requirement.txt")
        codegen.generate_functional_tests(self.llm, self.ws, spec, requirement, number)
        self.ws.install_functional_tests(number)
        return number

    # ---------- langkah 5-7: nilai satu versi ----------
    def _project_key(self, number: int) -> str:
        return KEY_UNSAFE.sub("-", f"mcg-{self.ws.root.name}-v{number}")

    def assess(self, number: int, sonar_report: SonarReport | None = None) -> tuple[VersionEvidence, GateResult]:
        """Jalankan tes, review AI, SonarQube (atau pakai laporan impor), lalu evaluasi gate."""
        self.ws.install_functional_tests(number)
        self._update_state(models=describe(self.llm))
        iteration = self.ws.iteration_dir(number)
        self.log(f"[v{number}] menjalankan tes...")
        tests = testrun.run_tests(self.ws.code_dir(number), iteration)
        self.log(f"[v{number}] review AI...")
        review = review_mod.review_code(self.llm, self.ws.read_code(number))
        self.log(f"[v{number}] analisis SonarQube...")
        report = sonar_report or self.analyzer(iteration, self._project_key(number))
        evidence = VersionEvidence(number, tests, review, report)
        result = gate_mod.evaluate(self.gate, evidence)
        self._save_evidence(evidence, result)
        return evidence, result

    def _save_evidence(self, ev: VersionEvidence, result: GateResult) -> None:
        folder = f"v{ev.number}"
        self.ws.save_json(f"{folder}/tests.json", ev.tests.to_dict())
        self.ws.save_json(f"{folder}/review.json", ev.review.to_dict())
        self.ws.save_json(f"{folder}/sonar.json", ev.sonar.to_dict())
        self.ws.save_json(f"{folder}/gate.json", result.to_dict())

    def load_evidence(self, number: int) -> tuple[VersionEvidence, GateResult] | None:
        folder = f"v{number}"
        if not self.ws.exists(f"{folder}/gate.json"):
            return None
        ev = VersionEvidence(
            number, TestResult.from_dict(self.ws.load_json(f"{folder}/tests.json")),
            AIReview.from_dict(self.ws.load_json(f"{folder}/review.json")),
            SonarReport.from_dict(self.ws.load_json(f"{folder}/sonar.json")))
        return ev, GateResult.from_dict(self.ws.load_json(f"{folder}/gate.json"))

    def improve(self, number: int, evidence: VersionEvidence, result: GateResult) -> int:
        feedback = refactor.build_feedback(evidence.review, evidence.sonar, evidence.tests, result)
        self.log(f"[v{number}] refactor memakai umpan balik review AI + SonarQube...")
        new = refactor.refactor_iteration(self.llm, self.ws, number, feedback, self.ws.read_text("prompt.txt"))
        self.ws.write_text(f"v{new}/feedback.md", feedback)
        return new

    # ---------- loop dan seleksi akhir ----------
    def run_loop(self, start_version: int = 1) -> int:
        """Nilai-perbaiki sampai gate otomatis lolos atau batas iterasi tercapai; kembalikan versi terakhir."""
        number = start_version
        for attempt in range(1, self.gate.max_iterations + 1):
            evidence, result = self.assess(number)
            self.log(f"[v{number}] gate otomatis: {'LOLOS' if result.passed else 'GAGAL'}")
            if result.passed or attempt == self.gate.max_iterations:
                break
            number = self.improve(number, evidence, result)
        return number

    def resume(self) -> int:
        """Lanjutkan loop dari versi terakhir (mis. setelah proses terhenti)."""
        return self.run_loop(self.ws.iterations()[-1])

    def assessed_versions(self) -> list[tuple[VersionEvidence, GateResult]]:
        return [x for n in self.ws.iterations() if (x := self.load_evidence(n))]

    def select_final(self) -> VersionEvidence | None:
        passing = [(ev, res) for ev, res in self.assessed_versions() if res.passed]
        return gate_mod.select_best(passing)

    def approve(self, number: int) -> None:
        loaded = self.load_evidence(number)
        if loaded is None or not loaded[1].passed:
            raise ValueError(f"v{number} belum dinilai atau tidak lolos gate otomatis; tidak bisa disetujui")
        self._update_state(approved_version=number)

    def status(self) -> tuple[str, VersionEvidence | None]:
        selected = self.select_final()
        return gate_mod.final_status(self.gate, selected, self._state().get("approved_version")), selected
