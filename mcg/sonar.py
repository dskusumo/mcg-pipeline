"""Integrasi SonarQube asli: scanner (Docker), API issues/measures, dan impor JSON manual."""
from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .models import Finding, SonarReport

DEFAULT_HOST = "http://localhost:9000"
DEFAULT_PASSWORD = "Mcg-Sonar-2026!x"
SCANNER_IMAGE = "sonarsource/sonar-scanner-cli"
TOKEN_NAME = "mcg-pipeline"
PAGE_SIZE = 500
HTTP_TIMEOUT_SECONDS = 60
STARTUP_TIMEOUT_SECONDS = 300
TASK_TIMEOUT_SECONDS = 300
POLL_SECONDS = 3
METRIC_KEYS = ("ncloc,sqale_index,sqale_rating,code_smells,bugs,vulnerabilities,duplicated_lines_density,"
               "cognitive_complexity,complexity,coverage,alert_status")
TEST_FOLDERS = ("tests", "functional_tests")
TASK_URL = re.compile(r"api/ce/task\?id=([\w-]+)")
RATING_LETTERS = {"1.0": "A", "2.0": "B", "3.0": "C", "4.0": "D", "5.0": "E"}


class SonarError(RuntimeError):
    """Kegagalan pada SonarQube atau scanner."""


# ---------- parsing murni (dipakai juga untuk impor JSON manual) ----------
def parse_issues(payload: dict) -> list[Finding]:
    findings = []
    for issue in payload.get("issues", []):
        component = issue.get("component", "")
        findings.append(Finding(
            source="sonar", severity=str(issue.get("severity", "MINOR")).lower(), title=issue.get("message", ""),
            file=component.split(":", 1)[1] if ":" in component else None, line=issue.get("line"),
            rule=issue.get("rule"), characteristic=str(issue.get("type", "")).lower(),
        ))
    return findings


def parse_measures(payload: dict) -> dict[str, str]:
    measures = payload.get("component", {}).get("measures", [])
    metrics = {m["metric"]: str(m.get("value", "")) for m in measures if "value" in m}
    if "sqale_rating" in metrics:
        metrics["maintainability_letter"] = RATING_LETTERS.get(metrics["sqale_rating"], "?")
    return metrics


def import_report(issues_payload: dict, measures_payload: dict, project_key: str = "imported") -> SonarReport:
    return SonarReport(project_key=project_key, origin="import", quality_gate="UNKNOWN",
                       metrics=parse_measures(measures_payload), findings=parse_issues(issues_payload))


def load_import_files(issues_path: Path, measures_path: Path) -> SonarReport:
    read = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))  # noqa: E731
    return import_report(read(issues_path), read(measures_path))


# ---------- klien HTTP ----------
class SonarClient:
    def __init__(self, host: str = DEFAULT_HOST, password: str | None = None, token: str | None = None):
        self.host = host.rstrip("/")
        self.password = password or os.environ.get("MCG_SONAR_PASSWORD", DEFAULT_PASSWORD)
        self.token = token or os.environ.get("MCG_SONAR_TOKEN")

    def _request(self, method: str, path: str, params: dict | None = None, user: str | None = None, secret: str = "") -> dict:
        query = urllib.parse.urlencode(params or {})
        data = query.encode() if method == "POST" else None
        url = f"{self.host}{path}" + (f"?{query}" if method == "GET" and query else "")
        request = urllib.request.Request(url, data=data, method=method)
        login = user if user is not None else (self.token or "admin")
        password = secret if user is not None else ("" if self.token else self.password)
        request.add_header("Authorization", "Basic " + base64.b64encode(f"{login}:{password}".encode()).decode())
        try:
            with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT_SECONDS) as response:
                body = response.read().decode()
        except urllib.error.HTTPError as exc:
            raise SonarError(f"{method} {path} -> HTTP {exc.code}: {exc.read().decode()[:300]}") from exc
        return json.loads(body) if body.strip() else {}

    def wait_until_up(self, timeout: int = STARTUP_TIMEOUT_SECONDS) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                if self._request("GET", "/api/system/status", user="", secret="").get("status") == "UP":
                    return
            except (SonarError, OSError):
                pass
            time.sleep(POLL_SECONDS)
        raise SonarError(f"SonarQube di {self.host} belum siap setelah {timeout}s")

    def ensure_token(self) -> str:
        """Ganti password bawaan (bila perlu) lalu buat token analisis baru."""
        if self.token:
            return self.token
        try:
            self._request("POST", "/api/users/change_password",
                          {"login": "admin", "previousPassword": "admin", "password": self.password},
                          user="admin", secret="admin")
        except SonarError:
            pass  # password sudah pernah diganti
        self._request("POST", "/api/user_tokens/revoke", {"name": TOKEN_NAME})
        self.token = self._request("POST", "/api/user_tokens/generate", {"name": TOKEN_NAME})["token"]
        return self.token

    def issues(self, project_key: str) -> list[Finding]:
        findings, page = [], 1
        while True:
            payload = self._request("GET", "/api/issues/search",
                                    {"componentKeys": project_key, "resolved": "false", "ps": PAGE_SIZE, "p": page})
            findings += parse_issues(payload)
            if page * PAGE_SIZE >= payload.get("paging", {}).get("total", 0):
                return findings
            page += 1

    def measures(self, project_key: str) -> dict[str, str]:
        return parse_measures(self._request("GET", "/api/measures/component",
                                            {"component": project_key, "metricKeys": METRIC_KEYS}))

    def quality_gate(self, project_key: str) -> str:
        return self._request("GET", "/api/qualitygates/project_status", {"projectKey": project_key}) \
            .get("projectStatus", {}).get("status", "NONE")

    def wait_for_task(self, task_id: str, timeout: int = TASK_TIMEOUT_SECONDS) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            status = self._request("GET", "/api/ce/task", {"id": task_id}).get("task", {}).get("status")
            if status == "SUCCESS":
                return
            if status in {"FAILED", "CANCELED"}:
                raise SonarError(f"analisis SonarQube {status}")
            time.sleep(POLL_SECONDS)
        raise SonarError("analisis SonarQube melewati batas waktu")


# ---------- scanner ----------
def scanner_command(iteration_dir: Path, host: str, token: str, project_key: str) -> list[str]:
    code = iteration_dir / "code"
    tests = ",".join(d for d in TEST_FOLDERS if (code / d).is_dir())
    props = {
        "sonar.projectKey": project_key, "sonar.projectBaseDir": "/usr/src/code", "sonar.sources": "src",
        "sonar.python.coverage.reportPaths": "/usr/src/coverage.xml", "sonar.working.directory": "/tmp/.scannerwork",
        "sonar.scm.disabled": "true", **({"sonar.tests": tests} if tests else {}),
    }
    return ["docker", "run", "--rm", "--network", "host", "-e", f"SONAR_HOST_URL={host}", "-e", f"SONAR_TOKEN={token}",
            "-v", f"{iteration_dir.resolve()}:/usr/src", SCANNER_IMAGE, *[f"-D{k}={v}" for k, v in props.items()]]


def run_scanner(iteration_dir: Path, host: str, token: str, project_key: str) -> str:
    done = subprocess.run(scanner_command(iteration_dir, host, token, project_key), text=True, capture_output=True, check=False)
    output = done.stdout + done.stderr
    if done.returncode != 0:
        raise SonarError("sonar-scanner gagal:\n" + output[-1500:])
    match = TASK_URL.search(output)
    if not match:
        raise SonarError("id task analisis tidak ditemukan pada keluaran scanner")
    return match.group(1)


def analyze(iteration_dir: Path, project_key: str, client: SonarClient | None = None) -> SonarReport:
    """Scan satu versi dengan SonarQube asli lalu baca issues dan metrik hasilnya."""
    client = client or SonarClient()
    client.wait_until_up()
    token = client.ensure_token()
    client.wait_for_task(run_scanner(iteration_dir, client.host, token, project_key))
    return SonarReport(project_key=project_key, origin="scanner", quality_gate=client.quality_gate(project_key),
                       metrics=client.measures(project_key), findings=client.issues(project_key))
