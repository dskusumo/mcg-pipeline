import json
from pathlib import Path

from mcg.config import load_gate
from mcg.llm import ScriptedLLM
from mcg.models import SonarReport
from mcg.pipeline import Pipeline
from mcg.workspace import Workspace

SPEC = json.dumps({"title": "T", "summary": "S", "requirements": ["r"]})
SCORES = lambda n: {"scores": {c: {"score": n, "rationale": "x"} for c in
                               ("modularity", "reusability", "analysability", "modifiability", "testability")}, "summary": "ok"}
BAD_CODE = "=== FILE: src/calc/__init__.py ===\n=== END FILE ===\n=== FILE: src/calc/core.py ===\ndef add(a, b):\n    return a + b\n=== END FILE ===\n=== FILE: tests/test_core.py ===\nfrom calc.core import add\n\ndef test_add():\n    assert add(1, 2) == 3\n=== END FILE ===\n"
FUNC = "=== FILE: functional_tests/test_func.py ===\nfrom calc.core import add\n\ndef test_func():\n    assert add(2, 2) == 4\n=== END FILE ===\n"
PATCH = "=== FILE: src/calc/core.py ===\ndef add(a: int, b: int) -> int:\n    return a + b\n=== END FILE ===\n"


def make_pipeline(tmp_path: Path, review_scores: list[int], sonar_by_version: dict[int, SonarReport]):
    reviews = iter(review_scores)

    def responder(purpose, system, prompt):
        if purpose == "review":
            return json.dumps(SCORES(next(reviews)))
        return {"spec": SPEC, "prompt": "Buat kalkulator.", "codegen": BAD_CODE, "functional-tests": FUNC,
                "refactor": PATCH}[purpose]

    def analyzer(iteration_dir, key):
        return sonar_by_version[int(iteration_dir.name[1:])]

    pipe = Pipeline(Workspace(tmp_path / "run"), ScriptedLLM(responder), load_gate(), analyzer, log=lambda _: None)
    pipe.start("kalkulator sederhana")
    return pipe


CLEAN = SonarReport(metrics={"sqale_index": "5", "maintainability_letter": "A", "duplicated_lines_density": "0"})
DIRTY = SonarReport(metrics={"sqale_index": "90", "maintainability_letter": "C", "duplicated_lines_density": "0"})


def test_loop_refactors_until_gate_passes_then_requires_approval(tmp_path):
    pipe = make_pipeline(tmp_path, [3, 5], {1: DIRTY, 2: CLEAN})
    pipe.make_spec()
    prompt = pipe.make_prompt()
    assert "PRINSIP MAINTAINABILITY" in prompt and "<= 15" in prompt
    assert pipe.generate() == 1
    assert pipe.run_loop() == 2
    assert [res.passed for _, res in pipe.assessed_versions()] == [False, True]
    assert "Kriteria gate yang belum terpenuhi" in pipe.ws.read_text("v2/feedback.md")
    status, selected = pipe.status()
    assert (status, selected.number) == ("MENUNGGU_PERSETUJUAN", 2)
    pipe.approve(2)
    assert pipe.status()[0] == "APPROVED"


def test_rejected_when_no_version_passes(tmp_path):
    pipe = make_pipeline(tmp_path, [3, 3, 3], {1: DIRTY, 2: DIRTY, 3: DIRTY})
    pipe.make_spec(); pipe.make_prompt(); pipe.generate()
    assert pipe.run_loop() == 3
    assert pipe.status() == ("REJECTED", None)


def test_cannot_approve_failing_version(tmp_path):
    pipe = make_pipeline(tmp_path, [3, 3, 3], {1: DIRTY, 2: DIRTY, 3: DIRTY})
    pipe.make_spec(); pipe.make_prompt(); pipe.generate(); pipe.run_loop()
    import pytest
    with pytest.raises(ValueError):
        pipe.approve(1)
