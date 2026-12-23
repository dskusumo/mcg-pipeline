/* Review AI (ISO/IEC 25010): skor dan temuan yang divalidasi terhadap kode sebenarnya. */
(function () {
  'use strict';
  const MCG = window.MCG;

  const toInt = (v) => (Number.isFinite(Number(v)) && v !== null && v !== '' ? Math.trunc(Number(v)) : null);
  const clampScore = (v) => (Number.isFinite(Number(v)) && v !== null && v !== '' ? Math.max(1, Math.min(5, Math.round(Number(v)))) : null);

  MCG.matchFile = function (files, raw) {
    if (!raw) return null;
    const name = String(raw).trim().replace(/\\/g, '/').replace(/^\.\//, '');
    if (name in files) return name;
    const hits = Object.keys(files).filter((f) => f.endsWith('/' + name) || name.endsWith('/' + f));
    return hits.length === 1 ? hits[0] : null;
  };

  /** Temuan valid bila file ada, baris dalam jangkauan, dan kutipan benar-benar muncul pada file. */
  MCG.validateFinding = function (raw, files) {
    if (!raw.file) return { valid: true, note: 'temuan tingkat proyek', path: null };
    const path = MCG.matchFile(files, raw.file);
    if (!path) return { valid: false, note: 'file tidak ditemukan: ' + raw.file, path: null };
    const line = toInt(raw.line_start);
    const total = files[path].split('\n').length;
    if (line !== null && !(line >= 1 && line <= total)) return { valid: false, note: 'baris ' + line + ' di luar jangkauan (file ' + total + ' baris)', path };
    if (raw.evidence && !MCG.collapse(files[path]).includes(MCG.collapse(raw.evidence))) return { valid: false, note: 'kutipan evidence tidak ditemukan pada file', path };
    return { valid: true, note: '', path };
  };

  const oneOf = (v, list, fallback) => (list.includes(String(v || '').toLowerCase()) ? String(v).toLowerCase() : fallback);

  function buildFinding(index, raw, files) {
    const v = MCG.validateFinding(raw, files);
    return {
      source: 'ai', severity: oneOf(raw.severity, Object.keys(MCG.SEVERITY_RANK), 'minor'), title: String(raw.title || ''),
      description: String(raw.description || ''), file: v.path || (raw.file ? String(raw.file) : null), line: toInt(raw.line_start),
      rule: 'AI-' + index, characteristic: oneOf(raw.characteristic, MCG.CHARACTERISTICS, 'general'),
      recommendation: String(raw.recommendation || ''), evidence: String(raw.evidence || ''), valid: v.valid, note: v.note,
    };
  }

  MCG.buildReview = function (data, files) {
    const scores = {};
    const rationales = {};
    for (const c of MCG.CHARACTERISTICS) {
      const entry = (data.scores || {})[c] || {};
      const score = clampScore(entry.score);
      if (score !== null) scores[c] = score;
      rationales[c] = String(entry.rationale || '');
    }
    const findings = (data.findings || []).filter((f) => f && typeof f === 'object').map((f, i) => buildFinding(i + 1, f, files));
    const values = Object.values(scores);
    return {
      scores, rationales, summary: String(data.summary || ''), findings,
      recommendations: (data.recommendations || []).filter((r) => r && typeof r === 'object'),
      average: values.length ? Math.round((values.reduce((a, b) => a + b, 0) / values.length) * 100) / 100 : null,
    };
  };

  MCG.reviewCode = async function (files) {
    if (!Object.keys(files).length) throw new Error('versi ini belum punya kode');
    const text = await MCG.llm('review', MCG.REVIEW_SYSTEM, MCG.numberedListing(files));
    return MCG.buildReview(MCG.extractJSON(text), files);
  };
})();
