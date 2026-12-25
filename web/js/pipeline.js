/* State aplikasi dan langkah-langkah pipeline. UI hanya memanggil fungsi di sini. */
(function () {
  'use strict';
  const MCG = window.MCG;
  const STORAGE_KEY = 'mcg-web-state-v1';

  const freshState = () => ({
    requirement: '', language: 'Python', gate: MCG.defaultGate(), spec: null, specApproved: false, prompt: '',
    functionalTests: {}, versions: [], approved: null, llmLog: [], models: MCG.defaultModels(), view: 'kebutuhan', selectedVersion: null,
  });

  MCG.state = freshState();
  MCG.ui = { busy: null, error: null, onChange: () => {} };

  // ---------- persistensi ----------
  function persist() {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(MCG.state)); } catch (_) { /* penyimpanan tidak tersedia: lanjut tanpa */ }
  }

  MCG.restore = function (hotData) {
    let saved = hotData && hotData.requirement !== undefined ? hotData : null;
    try { saved = saved || JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null'); } catch (_) { saved = null; }
    if (saved) MCG.state = Object.assign(freshState(), saved, { gate: Object.assign(MCG.defaultGate(), saved.gate || {}), models: Object.assign(MCG.defaultModels(), saved.models || {}) });
  };

  MCG.commit = function () {
    persist();
    MCG.ui.onChange();
  };

  MCG.resetAll = function () {
    MCG.state = freshState();
    MCG.commit();
  };

  // ---------- eksekusi dengan status sibuk/error ----------
  MCG.run = async function (label, task) {
    if (MCG.ui.busy) return;
    MCG.ui.busy = label;
    MCG.ui.error = null;
    MCG.ui.onChange();
    try {
      await task((text) => { MCG.ui.busy = text; MCG.ui.onChange(); });
    } catch (e) {
      MCG.ui.error = e && e.message ? e.message : String(e);
    } finally {
      MCG.ui.busy = null;
      MCG.commit();
    }
  };

  const version = (n) => MCG.state.versions.find((v) => v.n === n);
  MCG.getVersion = version;
  MCG.codeFiles = (v) => Object.fromEntries(Object.entries(v.files).filter(([p]) => !p.startsWith('functional_tests/')));

  // ---------- langkah 1-4 ----------
  const asList = (v) => (Array.isArray(v) ? v.map(String) : []);

  MCG.makeSpec = async function () {
    const s = MCG.state;
    const text = await MCG.llm('spec', MCG.SPEC_SYSTEM, 'Bahasa pemrograman target: ' + s.language + '\n\nDeskripsi pengguna:\n' + s.requirement, { tier: 'default' });
    const d = MCG.extractJSON(text);
    s.spec = { title: String(d.title || ''), summary: String(d.summary || ''), requirements: asList(d.requirements), constraints: asList(d.constraints),
      quality_goals: asList(d.quality_goals), assumptions: asList(d.assumptions), open_questions: asList(d.open_questions) };
    s.specApproved = false;
    s.view = 'spec';
  };

  MCG.makePrompt = async function () {
    const s = MCG.state;
    const writer = await MCG.llm('prompt', MCG.PROMPT_WRITER_SYSTEM, MCG.metaPrompt(s.spec, s.language), { tier: 'default' });
    s.prompt = MCG.assemblePrompt(writer, s.gate);
    s.specApproved = true;
    s.view = 'prompt';
  };

  function addVersion(files, label, parent) {
    const s = MCG.state;
    const n = (s.versions[s.versions.length - 1] || { n: 0 }).n + 1;
    const withTests = Object.assign({}, files);
    for (const [p, c] of Object.entries(s.functionalTests)) withTests[p] = c;
    s.versions.push({ n, parent, label, files: withTests, feedback: null, tests: null, review: null, sonar: null, gate: null });
    s.selectedVersion = n;
    return n;
  }

  MCG.generate = async function () {
    const s = MCG.state;
    const { files } = await MCG.llmFiles('codegen', MCG.CODEGEN_SYSTEM, s.prompt);
    const listing = MCG.plainListing(files);
    const testPrompt = 'Spesifikasi:\n' + MCG.specText(s.spec) + '\n\nDeskripsi asli pengguna:\n' + s.requirement + '\n\nKode (hanya untuk mengetahui API publik):\n' + listing;
    const tests = (await MCG.llmFiles('functional-tests', MCG.TEST_WRITER_SYSTEM, testPrompt)).files;
    s.functionalTests = {};
    for (const [p, c] of Object.entries(tests)) s.functionalTests['functional_tests/' + p.split('functional_tests/').pop()] = c;
    addVersion(files, 'generate awal', null);
    s.view = 'versi';
  };

  // ---------- langkah 5-7 ----------
  MCG.assess = async function (n, importedSonar, onStatus = () => {}) {
    const v = version(n);
    onStatus('v' + n + ': menjalankan tes...');
    v.tests = await MCG.runTests(n, v.files, onStatus);
    onStatus('v' + n + ': review AI...');
    v.review = await MCG.reviewCode(MCG.codeFiles(v));
    onStatus('v' + n + ': analisis statis...');
    v.sonar = importedSonar || (await MCG.analyzeBuiltin(v.files, onStatus));
    v.gate = MCG.evaluateGate(MCG.state.gate, v);
    MCG.commit();
    return v;
  };

  MCG.improve = async function (n, onStatus = () => {}) {
    const base = version(n);
    onStatus('v' + n + ': refactor memakai umpan balik review AI + analisis statis...');
    const feedback = MCG.buildFeedback(base);
    const files = await MCG.refactorFiles(base, feedback, MCG.state.prompt);
    const codeOnly = Object.fromEntries(Object.entries(files).filter(([p]) => !p.startsWith('functional_tests/')));
    const next = addVersion(codeOnly, 'refactor dari v' + n, n);
    version(next).feedback = feedback;
    return next;
  };

  /** Nilai-perbaiki sampai gate otomatis lolos atau batas iterasi tercapai. */
  MCG.runLoop = async function (startVersion, onStatus) {
    let n = startVersion;
    for (let attempt = 1; attempt <= MCG.state.gate.maxIterations; attempt++) {
      const v = await MCG.assess(n, null, onStatus);
      if (v.gate.passed || attempt === MCG.state.gate.maxIterations) break;
      n = await MCG.improve(n, onStatus);
    }
    MCG.state.selectedVersion = n;
    MCG.state.view = 'seleksi';
  };

  // ---------- seleksi akhir ----------
  MCG.finalResult = function () {
    const selected = MCG.selectBest(MCG.state.versions);
    return { selected, status: MCG.finalStatus(MCG.state.gate, selected, MCG.state.approved) };
  };

  MCG.approve = function (n) {
    const v = version(n);
    if (!v || !v.gate || !v.gate.passed) throw new Error('v' + n + ' belum dinilai atau tidak lolos gate otomatis.');
    MCG.state.approved = n;
    MCG.commit();
  };

  MCG.reportMarkdown = function () {
    const s = MCG.state;
    const { selected, status } = MCG.finalResult();
    const rows = s.versions.filter((v) => v.gate).map((v) => '| v' + v.n + ' | ' + v.tests.passed + '/' + v.tests.total + ' | ' + v.review.average + ' | ' + v.sonar.findings.length +
      ' | ' + (v.sonar.metrics.maintainability_letter || '?') + ' | ' + MCG.debtMinutes(v) + ' mnt | ' + (v.gate.passed ? 'LOLOS' : 'GAGAL') + ' |');
    const gates = s.versions.filter((v) => v.gate).map((v) => '\n## Gate v' + v.n + ' (' + v.sonar.label + ')\n| Kriteria | Ambang | Hasil | |\n|---|---|---|---|\n' +
      v.gate.checks.map((c) => '| ' + c.name + ' | ' + c.expected + ' | ' + c.actual + ' | ' + (c.passed ? 'OK' : 'GAGAL') + ' |').join('\n')).join('\n');
    return ['# Laporan MCG', '', '**Status akhir: ' + status + '**' + (selected ? ' (versi terpilih: v' + selected.n + ')' : ''), '',
      'Model LLM: penulis kode/spec = ' + MCG.resolveModel('codegen').label + '; review = ' + MCG.resolveModel('review').label, '', '## Kebutuhan', s.requirement, '',
      '## Spesifikasi', s.spec ? MCG.specText(s.spec) : '-', '', '## Prompt maintainability-aware', '```text', s.prompt, '```', '', '## Ringkasan versi',
      '| Versi | Tes | Skor AI | Issue | Rating | Tech debt | Gate |', '|---|---|---|---|---|---|---|', ...rows, gates].join('\n') + '\n';
  };
})();
