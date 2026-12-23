/* Refactor: gabungkan umpan balik review AI, analisis statis/Sonar, dan tes gagal, lalu terapkan patch. */
(function () {
  'use strict';
  const MCG = window.MCG;

  const bySeverity = (findings) => [...findings].sort((a, b) => (MCG.SEVERITY_RANK[b.severity] || 0) - (MCG.SEVERITY_RANK[a.severity] || 0));

  function formatFinding(f) {
    const where = f.file ? ' [' + f.file + (f.line ? ':' + f.line : '') + ']' : '';
    const rule = f.rule ? ', ' + f.rule : '';
    return '- (' + f.severity + rule + ')' + where + ' ' + f.title + (f.description ? ': ' + f.description : '') +
      (f.recommendation ? ' -> Perbaikan: ' + f.recommendation : '') + (f.evidence ? ' | kode: ' + f.evidence : '');
  }

  function reviewSection(review) {
    const scores = Object.entries(review.scores).map(([c, s]) => c + ' ' + s + '/5').join(', ');
    return ['## Umpan balik review AI', 'Skor: ' + scores + '. ' + review.summary,
      ...bySeverity(review.findings.filter((f) => f.valid)).map(formatFinding),
      ...review.recommendations.map((r) => '- Prioritas ' + (r.priority || '') + ': ' + (r.action || ''))];
  }

  function sonarSection(report) {
    const metrics = Object.entries(report.metrics).map(([k, v]) => k + '=' + v).join(', ');
    const ordered = bySeverity(report.findings);
    const lines = ['## Laporan analisis statis (' + report.label + ')', 'Metrik: ' + metrics, ...ordered.slice(0, MCG.MAX_FEEDBACK_ITEMS).map(formatFinding)];
    if (ordered.length > MCG.MAX_FEEDBACK_ITEMS) lines.push('- ... dan ' + (ordered.length - MCG.MAX_FEEDBACK_ITEMS) + ' temuan lain dengan severity lebih rendah.');
    return lines;
  }

  function testsSection(tests) {
    if (tests.total && tests.passed === tests.total && !tests.errors) return [];
    return ['## Tes yang gagal (WAJIB diperbaiki tanpa mengubah perilaku yang diminta spesifikasi)', tests.output];
  }

  MCG.buildFeedback = function (version) {
    const failed = version.gate.checks.filter((c) => !c.passed).map((c) => '- ' + c.name + ': diharapkan ' + c.expected + ', aktual ' + c.actual);
    const sections = [['## Kriteria gate yang belum terpenuhi', ...failed], testsSection(version.tests), sonarSection(version.sonar), reviewSection(version.review)];
    return sections.filter((s) => s.length).map((s) => s.join('\n')).join('\n');
  };

  /** Hasilkan berkas versi baru dari `base` (tanpa mengubah `base`). */
  MCG.refactorFiles = async function (base, feedback, originalPrompt) {
    const codeFiles = Object.fromEntries(Object.entries(base.files).filter(([p]) => !p.startsWith('functional_tests/')));
    const prompt = 'Prompt asli pembuat kode (konteks):\n' + originalPrompt + '\n\nKode saat ini:\n' + MCG.plainListing(codeFiles) +
      '\n\n' + feedback + '\n\nTerapkan perbaikan sekarang.';
    const { files, deletes } = await MCG.llmFiles('refactor', MCG.PATCH_SYSTEM, prompt);
    const next = { ...base.files };
    for (const d of deletes) delete next[d];
    return Object.assign(next, files);
  };
})();
