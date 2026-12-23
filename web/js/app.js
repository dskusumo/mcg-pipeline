/* Kerangka aplikasi: navigasi langkah, status sibuk/error, dan render. */
(function () {
  'use strict';
  const MCG = window.MCG;
  const { h } = MCG;

  const STEPS = [
    ['kebutuhan', '1', 'Kebutuhan', () => true, () => MCG.viewKebutuhan()],
    ['spec', '2', 'Spesifikasi', () => Boolean(MCG.state.spec), () => MCG.viewSpec()],
    ['prompt', '3', 'Prompt', () => Boolean(MCG.state.prompt), () => MCG.viewPrompt()],
    ['versi', '4', 'Kode', () => MCG.state.versions.length > 0, () => MCG.viewVersi()],
    ['nilai', '5', 'Penilaian', () => MCG.state.versions.some((v) => v.gate), () => MCG.viewNilai()],
    ['seleksi', '6', 'Seleksi akhir', () => MCG.state.versions.some((v) => v.gate), () => MCG.viewSeleksi()],
  ];

  const isDone = (key) => {
    const s = MCG.state;
    return { kebutuhan: Boolean(s.spec), spec: s.specApproved, prompt: s.versions.length > 0, versi: s.versions.some((v) => v.gate),
      nilai: s.versions.some((v) => v.gate && v.gate.passed), seleksi: s.approved !== null }[key];
  };

  function nav() {
    return h('nav', { class: 'steps', 'aria-label': 'Langkah' }, ...STEPS.map(([key, num, label, enabled]) => {
      const on = MCG.state.view === key;
      return h('button', { class: 'step' + (on ? ' on' : '') + (isDone(key) ? ' done' : ''), disabled: !enabled(), 'aria-current': on ? 'step' : null,
        onclick: () => { MCG.state.view = key; MCG.commit(); } }, h('span', { class: 'num' }, isDone(key) ? '✓' : num), label);
    }));
  }

  function llmLogBar() {
    const count = (MCG.state.llmLog || []).length;
    if (!count) return null;
    return h('div', { class: 'logbar' }, h('span', null, 'Keluaran LLM tersimpan: ' + count + ' jawaban'),
      h('button', { class: 'btn small', onclick: () => MCG.run('Menyimpan keluaran LLM...', () => MCG.exportLlmLog()) }, 'Unduh keluaran LLM (.txt)'),
      h('button', { class: 'btn small', onclick: async (e) => { e.target.textContent = (await MCG.copyText(MCG.llmLogText())) ? 'Tersalin' : 'Gagal menyalin'; } }, 'Salin'));
  }

  function statusBar() {
    const { busy, error } = MCG.ui;
    return h('div', { class: 'status-area', role: 'status', 'aria-live': 'polite' },
      busy ? h('div', { class: 'busy' }, h('span', { class: 'spin' }), busy) : null,
      llmLogBar(),
      error ? h('div', { class: 'error' }, error, h('button', { class: 'btn small', onclick: () => { MCG.ui.error = null; MCG.ui.onChange(); } }, 'Tutup')) : null);
  }

  function render() {
    const root = document.getElementById('app');
    const scroll = window.scrollY;
    const step = STEPS.find((s) => s[0] === MCG.state.view) || STEPS[0];
    root.replaceChildren(
      h('header', { class: 'top' }, h('h1', null, 'MCG: pembuat kode maintainable'),
        h('p', null, 'Kebutuhan → spec → prompt maintainability-aware → kode → tes + review AI + analisis statis → refactor → gate seleksi akhir')),
      h('div', { class: 'layout' }, nav(), h('main', null, statusBar(), step[4]())));
    window.scrollTo(0, scroll);
  }

  MCG.ui.onChange = render;

  function start(hotData) {
    MCG.restore(hotData);
    render();
  }

  const hot = window.claude && window.claude.hot;
  if (hot && hot.snapshot) hot.snapshot(() => JSON.parse(JSON.stringify(MCG.state)));
  if (hot && hot.ready) hot.ready(start);
  else start(hot && hot.data);
})();
