"""Menjalankan pytest di Pyodide terhadap folder satu versi kode dan mengembalikan ringkasan JSON."""
import contextlib
import importlib
import io
import json
import sys

MAX_OUTPUT_CHARS = 4000


class Collector:
    """Plugin pytest yang menghitung hasil tes tanpa bergantung pada format teks."""

    def __init__(self):
        self.passed = self.failed = self.errors = 0

    def pytest_runtest_logreport(self, report):
        if report.when == "call":
            self.passed += report.passed
            self.failed += report.failed
        elif report.failed:
            self.errors += 1

    def pytest_collectreport(self, report):
        self.errors += report.failed


def _purge_modules(root):
    """Buang modul milik versi sebelumnya agar import selalu memakai kode terbaru."""
    for name, module in list(sys.modules.items()):
        if (getattr(module, "__file__", None) or "").startswith(root):
            del sys.modules[name]
    importlib.invalidate_caches()


def run_pytest(root):
    import pytest

    _purge_modules(root)
    sys.path[:] = [p for p in sys.path if not p.startswith("/work/")] + [f"{root}/src"]
    collector, buffer = Collector(), io.StringIO()
    args = ["-q", "--tb=short", "-p", "no:cacheprovider", "--import-mode=importlib", "-o", "addopts=", f"--rootdir={root}"]
    targets = [f"{root}/{d}" for d in ("tests", "functional_tests") if __import__("os").path.isdir(f"{root}/{d}")]
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        pytest.main(args + targets, plugins=[collector])
    total = collector.passed + collector.failed
    return json.dumps({"total": total, "passed": collector.passed, "failed": collector.failed,
                       "errors": collector.errors, "output": buffer.getvalue()[-MAX_OUTPUT_CHARS:]})
