/* Laporan analisis statis: impor JSON SonarQube asli, atau hasil analyzer bawaan (Pyodide). */
(function () {
  'use strict';
  const MCG = window.MCG;
  const RATING_LETTERS = { '1.0': 'A', '2.0': 'B', '3.0': 'C', '4.0': 'D', '5.0': 'E' };

  MCG.parseSonarIssues = (payload) =>
    (payload.issues || []).map((issue) => {
      const component = issue.component || '';
      return {
        source: 'sonar', severity: String(issue.severity || 'MINOR').toLowerCase(), title: issue.message || '',
        file: component.includes(':') ? component.split(':').slice(1).join(':') : null, line: issue.line ?? null,
        rule: issue.rule || null, characteristic: String(issue.type || '').toLowerCase(), description: '', recommendation: '', evidence: '', valid: true, note: '',
      };
    });

  MCG.parseSonarMeasures = function (payload) {
    const measures = (payload.component || {}).measures || [];
    const metrics = {};
    for (const m of measures) if ('value' in m) metrics[m.metric] = String(m.value);
    if (metrics.sqale_rating) metrics.maintainability_letter = RATING_LETTERS[metrics.sqale_rating] || '?';
    return metrics;
  };

  /** Impor dari dua teks JSON hasil api/issues/search dan api/measures/component. */
  MCG.importSonar = function (issuesText, measuresText) {
    const issues = issuesText.trim() ? JSON.parse(issuesText) : { issues: [] };
    const measures = measuresText.trim() ? JSON.parse(measuresText) : {};
    return { origin: 'sonarqube', label: 'SonarQube (impor)', metrics: MCG.parseSonarMeasures(measures), findings: MCG.parseSonarIssues(issues), qualityGate: 'UNKNOWN' };
  };

  /** Ubah keluaran analyzer.py menjadi laporan dengan bentuk yang sama. */
  MCG.fromBuiltin = (result) => ({
    origin: 'builtin', label: 'Analisis statis bawaan (bukan SonarQube)', metrics: result.metrics, qualityGate: 'N/A',
    findings: result.findings.map((f) => ({
      source: 'sonar', severity: f.severity, title: f.title, file: f.file, line: f.line, rule: f.rule, characteristic: 'code_smell',
      description: '', recommendation: '', evidence: '', valid: true, note: '', debt: f.debt,
    })),
  });

  MCG.metricNumber = (report, name) => {
    const n = parseFloat((report.metrics || {})[name]);
    return Number.isFinite(n) ? n : 0;
  };

  MCG.countSeverity = (report, severity) => report.findings.filter((f) => f.severity === severity).length;
})();
