"""Analisis statis bawaan (pengganti SonarQube) yang berjalan di browser lewat Pyodide.

Aturan dan rating meniru SonarQube: kompleksitas kognitif > 15, parameter > 7, fungsi panjang, except kosong,
import tak terpakai, duplikasi blok, default argumen mutable. Rating dihitung dari rasio technical debt terhadap
biaya pengembangan (30 menit per baris kode), seperti SonarQube. Ini BUKAN hasil SonarQube asli.
"""
import ast
import json

COGNITIVE_LIMIT = 15
MAX_PARAMS = 7
MAX_FUNCTION_LINES = 40
DUPLICATE_WINDOW = 6
DEV_COST_MINUTES_PER_LINE = 30
RATING_BOUNDS = ((0.05, "A"), (0.10, "B"), (0.20, "C"), (0.50, "D"))
FUNCTION_TYPES = (ast.FunctionDef, ast.AsyncFunctionDef)


def _issue(path, line, rule, severity, title, debt):
    return {"file": path, "line": line, "rule": rule, "severity": severity, "title": title, "debt": debt}


# ---------- kompleksitas kognitif ----------
class CognitiveVisitor(ast.NodeVisitor):
    """Skor kompleksitas kognitif: +1 per struktur kontrol, ditambah kedalaman nesting."""

    def __init__(self):
        self.score = 0
        self.nesting = 0

    def _nested(self, nodes):
        self.nesting += 1
        for child in nodes:
            self.visit(child)
        self.nesting -= 1

    def _control(self, header_nodes, bodies):
        self.score += 1 + self.nesting
        for header in header_nodes:
            self.visit(header)
        for body in bodies:
            self._nested(body)

    def visit_If(self, node, is_elif=False):
        self.score += 1 if is_elif else 1 + self.nesting
        self.visit(node.test)
        self._nested(node.body)
        self._visit_else(node.orelse)

    def _visit_else(self, orelse):
        if len(orelse) == 1 and isinstance(orelse[0], ast.If):
            self.visit_If(orelse[0], is_elif=True)
        elif orelse:
            self.score += 1
            self._nested(orelse)

    def visit_For(self, node):
        self._control([node.iter], [node.body])
        self._visit_else_loop(node)

    visit_AsyncFor = visit_For

    def visit_While(self, node):
        self._control([node.test], [node.body])
        self._visit_else_loop(node)

    def _visit_else_loop(self, node):
        if node.orelse:
            self.score += 1
            self._nested(node.orelse)

    def visit_Try(self, node):
        self._nested(node.body)
        for handler in node.handlers:
            self.score += 1 + self.nesting
            self._nested(handler.body)
        self._nested(node.orelse)
        self._nested(node.finalbody)

    visit_TryStar = visit_Try

    def visit_BoolOp(self, node):
        self.score += 1
        self.generic_visit(node)

    def visit_IfExp(self, node):
        self.score += 1 + self.nesting
        self.generic_visit(node)

    def visit_Match(self, node):
        self.score += 1 + self.nesting
        self.visit(node.subject)
        for case in node.cases:
            self._nested(case.body)

    def visit_Lambda(self, node):
        self._nested([node.body])

    def visit_FunctionDef(self, node):
        self._nested(node.body)

    visit_AsyncFunctionDef = visit_FunctionDef


def cognitive_complexity(func):
    visitor = CognitiveVisitor()
    for statement in func.body:
        visitor.visit(statement)
    return visitor.score


def cyclomatic_complexity(func):
    branches = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp, ast.BoolOp, ast.comprehension)
    return 1 + sum(isinstance(node, branches) for node in ast.walk(func))


def iter_functions(tree):
    """Fungsi dan method tingkat atas (fungsi bersarang dihitung di dalam induknya)."""
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            yield from (n for n in node.body if isinstance(n, FUNCTION_TYPES))
    yield from (n for n in tree.body if isinstance(n, FUNCTION_TYPES))


# ---------- aturan per fungsi ----------
def _function_issues(path, func):
    issues = []
    cognitive = cognitive_complexity(func)
    if cognitive > COGNITIVE_LIMIT:
        issues.append(_issue(path, func.lineno, "builtin:cognitive-complexity", "critical",
                             f"Fungsi '{func.name}' memiliki kompleksitas kognitif {cognitive} (batas {COGNITIVE_LIMIT})",
                             cognitive - COGNITIVE_LIMIT))
    params = len(func.args.args) + len(func.args.kwonlyargs)
    if params > MAX_PARAMS:
        issues.append(_issue(path, func.lineno, "builtin:too-many-parameters", "major",
                             f"Fungsi '{func.name}' memiliki {params} parameter (batas {MAX_PARAMS})", 20))
    length = (func.end_lineno or func.lineno) - func.lineno + 1
    if length > MAX_FUNCTION_LINES:
        issues.append(_issue(path, func.lineno, "builtin:function-too-long", "major",
                             f"Fungsi '{func.name}' sepanjang {length} baris (batas {MAX_FUNCTION_LINES})", 15))
    for default in func.args.defaults + func.args.kw_defaults:
        if isinstance(default, (ast.List, ast.Dict, ast.Set)):
            issues.append(_issue(path, func.lineno, "builtin:mutable-default", "major",
                                 f"Fungsi '{func.name}' memakai default argumen yang dapat berubah", 10))
    return issues, cognitive, cyclomatic_complexity(func)


# ---------- aturan per modul ----------
def _bare_except_issues(path, tree):
    return [_issue(path, n.lineno, "builtin:bare-except", "critical", "Jangan memakai 'except:' kosong", 5)
            for n in ast.walk(tree) if isinstance(n, ast.ExceptHandler) and n.type is None]


def _imported_names(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield (alias.asname or alias.name).split(".")[0], node.lineno
        elif isinstance(node, ast.ImportFrom) and node.module != "__future__":
            for alias in node.names:
                yield alias.asname or alias.name, node.lineno


def _unused_import_issues(path, tree, source):
    if path.endswith("__init__.py"):
        return []  # re-export lazim di __init__
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {
        n.value.id for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)}
    exported = source.count("__all__")
    return [_issue(path, line, "builtin:unused-import", "minor", f"Import '{name}' tidak dipakai", 5)
            for name, line in _imported_names(tree) if name not in used and name != "*" and not exported]


# ---------- duplikasi ----------
def _code_lines(source):
    lines = []
    for number, text in enumerate(source.split("\n"), 1):
        stripped = text.strip()
        if stripped and not stripped.startswith("#"):
            lines.append((number, stripped))
    return lines


def _duplicate_blocks(sources):
    """Kembalikan {(path, nomor_baris)} untuk baris yang menjadi bagian blok >= DUPLICATE_WINDOW baris identik."""
    seen, duplicated = {}, set()
    for path, source in sources.items():
        lines = _code_lines(source)
        for i in range(len(lines) - DUPLICATE_WINDOW + 1):
            window = lines[i:i + DUPLICATE_WINDOW]
            key = tuple(text for _, text in window)
            if len(set(key)) <= 2:
                continue  # blok nyaris kosong makna (mis. kurung berulang)
            if key in seen and seen[key] != (path, window[0][0]):
                duplicated.update((path, n) for n, _ in window)
                duplicated.update((seen[key][0], n) for n in range(seen[key][1], seen[key][1] + DUPLICATE_WINDOW))
            else:
                seen.setdefault(key, (path, window[0][0]))
    return duplicated


# ---------- rating ----------
def rating_letter(debt_minutes, ncloc):
    ratio = debt_minutes / (ncloc * DEV_COST_MINUTES_PER_LINE) if ncloc else 0.0
    return next((letter for bound, letter in RATING_BOUNDS if ratio <= bound), "E")


def _analyze_module(path, source):
    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        return [_issue(path, error.lineno or 1, "builtin:syntax-error", "blocker", f"Sintaks tidak valid: {error.msg}", 30)], 0, 0
    issues = _bare_except_issues(path, tree) + _unused_import_issues(path, tree, source)
    cognitive_total = complexity_total = 0
    for func in iter_functions(tree):
        found, cognitive, cyclomatic = _function_issues(path, func)
        issues += found
        cognitive_total += cognitive
        complexity_total += cyclomatic
    return issues, cognitive_total, complexity_total


def analyze(files_json):
    """Masukan: JSON {path: isi} (hanya berkas sumber). Keluaran: JSON {metrics, findings}."""
    sources = {p: s for p, s in json.loads(files_json).items() if p.endswith(".py")}
    issues, cognitive, complexity = [], 0, 0
    for path, source in sources.items():
        found, cog, cyc = _analyze_module(path, source)
        issues += found
        cognitive, complexity = cognitive + cog, complexity + cyc
    ncloc = sum(len(_code_lines(s)) for s in sources.values())
    duplicated = _duplicate_blocks(sources)
    by_file = {}
    for path, line in duplicated:
        by_file.setdefault(path, []).append(line)
    for path, lines in by_file.items():
        issues.append(_issue(path, min(lines), "builtin:duplicated-block", "major",
                             f"{len(lines)} baris duplikat pada berkas ini", 10 * max(1, len(lines) // DUPLICATE_WINDOW)))
    debt = sum(i["debt"] for i in issues)
    metrics = {
        "ncloc": str(ncloc), "sqale_index": str(debt), "maintainability_letter": rating_letter(debt, ncloc),
        "duplicated_lines_density": str(round(100 * len(duplicated) / ncloc, 1) if ncloc else 0.0),
        "cognitive_complexity": str(cognitive), "complexity": str(complexity), "code_smells": str(len(issues)),
    }
    return json.dumps({"metrics": metrics, "findings": issues})
