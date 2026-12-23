"""Langkah 0-4: spec, prompt, kode awal, dan tes fungsional beku."""
from __future__ import annotations

from . import prompts
from .config import Gate
from .llm import LLM
from .models import Spec
from .parsing import extract_json, parse_files, plain_listing
from .workspace import Workspace


def _string_list(value) -> list[str]:
    return [str(item) for item in value] if isinstance(value, list) else []


def build_spec(llm: LLM, requirement: str, language: str) -> Spec:
    text = llm.complete("spec", prompts.SPEC_SYSTEM, f"Bahasa pemrograman target: {language}\n\nDeskripsi pengguna:\n{requirement}")
    data = extract_json(text)
    return Spec(
        title=str(data.get("title", "")), summary=str(data.get("summary", "")),
        requirements=_string_list(data.get("requirements")), constraints=_string_list(data.get("constraints")),
        quality_goals=_string_list(data.get("quality_goals")), assumptions=_string_list(data.get("assumptions")),
        open_questions=_string_list(data.get("open_questions")),
    )


def build_maintainability_prompt(llm: LLM, spec: Spec, language: str, gate: Gate) -> str:
    writer = llm.complete("prompt", prompts.PROMPT_WRITER_SYSTEM, prompts.meta_prompt(spec, language))
    return prompts.assemble_codegen_prompt(writer, gate)


def generate_initial_code(llm: LLM, ws: Workspace, prompt_text: str) -> int:
    files, _ = parse_files(llm.complete("codegen", prompts.CODEGEN_SYSTEM, prompt_text))
    number = ws.next_iteration()
    ws.write_code(number, files)
    ws.save_json(f"v{number}/meta.json", {"label": "generate awal", "parent": None})
    return number


def generate_functional_tests(llm: LLM, ws: Workspace, spec: Spec, requirement: str, iteration: int) -> list[str]:
    """Buat tes dari spec + API publik versi `iteration`, lalu bekukan di `functional_tests/` milik run."""
    prompt = (f"Spesifikasi:\n{spec.to_text()}\n\nDeskripsi asli pengguna:\n{requirement}\n\n"
              f"Kode (hanya untuk mengetahui API publik):\n{plain_listing(ws.read_code(iteration))}")
    files, _ = parse_files(llm.complete("functional-tests", prompts.TEST_WRITER_SYSTEM, prompt))
    for rel, content in files.items():
        ws.write_text(f"functional_tests/{rel.split('functional_tests/')[-1]}", content)
    return sorted(files)
