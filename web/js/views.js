/* Tampilan per langkah. Setiap fungsi mengembalikan node DOM. */
(function () {
  'use strict';
  const MCG = window.MCG;
  const { h, field, badge } = MCG;
  const S = () => MCG.state;
  const busy = () => Boolean(MCG.ui.busy);
  const go = (view) => { S().view = view; MCG.commit(); };

  const button = (label, onclick, { primary = false, disabled = false } = {}) =>
    h('button', { class: primary ? 'btn primary' : 'btn', onclick, disabled: disabled || busy() }, label);

  const numberInput = (value, onChange, { step = 1, min = 0 } = {}) => {
    const el = h('input', { type: 'number', step, min });
    el.value = value;
    el.addEventListener('change', () => { onChange(Number(el.value)); MCG.persistQuiet(); });
    return el;
  };

  const section = (title, ...body) => h('section', { class: 'card' }, h('h2', null, title), ...body);

  // ---------- 1. Kebutuhan + gate ----------
  function gateEditor() {
    const g = S().gate;
    const row = (label, input) => h('label', { class: 'gate-row' }, h('span', null, label), input);
    const rating = h('select', { onchange: (e) => { g.sonar.maxRating = e.target.value; MCG.persistQuiet(); } },
      ...[...'ABCDE'].map((r) => h('option', { value: r, selected: r === g.sonar.maxRating }, r)));
    return h('details', { class: 'gate-editor' }, h('summary', null, 'Gate seleksi akhir (dapat diubah)'),
      h('div', { class: 'gate-grid' },
        row('Tes lulus minimal (0-1)', numberInput(g.tests.minPassRate, (v) => (g.tests.minPassRate = v), { step: 0.05 })),
        row('Issue Blocker maks', numberInput(g.sonar.maxBlocker, (v) => (g.sonar.maxBlocker = v))),
        row('Issue Critical maks', numberInput(g.sonar.maxCritical, (v) => (g.sonar.maxCritical = v))),
        row('Rating maintainability maks', rating),
        row('Duplikasi maks (%)', numberInput(g.sonar.maxDuplicationPct, (v) => (g.sonar.maxDuplicationPct = v), { step: 0.5 })),
        row('Kompleksitas kognitif maks', numberInput(g.sonar.maxCognitive, (v) => (g.sonar.maxCognitive = v))),
        row('Skor AI rata-rata min', numberInput(g.ai.minAverage, (v) => (g.ai.minAverage = v), { step: 0.1 })),
        row('Skor AI per karakteristik min', numberInput(g.ai.minEach, (v) => (g.ai.minEach = v))),
        row('Iterasi maks', numberInput(g.maxIterations, (v) => (g.maxIterations = v), { min: 1 }))),
      h('p', { class: 'hint' }, 'Ambang ini juga dimasukkan ke prompt maintainability-aware. Ubah sebelum membuat prompt.'));
  }

  function modelEditor() {
    const m = S().models;
    const options = (withSame) => [...(withSame ? [{ id: 'same', label: 'Sama dengan penulis kode' }] : []), ...MCG.PROVIDERS];
    const row = (label, key, withSame) => {
      const select = h('select', { onchange: (e) => { m[key].provider = e.target.value; MCG.commit(); } },
        ...options(withSame).map((p) => h('option', { value: p.id, selected: p.id === m[key].provider }, p.label + (p.auto || p.id === 'same' ? '' : ' (salin-tempel)'))));
      const name = h('input', { type: 'text', placeholder: 'nama model (opsional, mis. gpt-5)', 'aria-label': 'Nama model ' + label });
      name.value = m[key].name || '';
      name.addEventListener('input', () => { m[key].name = name.value; MCG.persistQuiet(); });
      return h('div', { class: 'model-row' }, h('span', null, label), select, m[key].provider === 'same' ? null : name);
    };
    return h('details', { class: 'gate-editor', open: true }, h('summary', null, 'Model LLM'),
      row('Penulis kode, spec, tes, refactor', 'main', false), row('Review AI', 'review', true),
      h('p', { class: 'hint' }, 'Claude berjalan otomatis. GPT, Gemini, DeepSeek, dan model lain dipakai lewat salin-tempel: aplikasi menampilkan prompt, Anda menempelkannya ke chat model itu, lalu menempel kembali jawabannya (artefak tidak boleh memanggil API lain). Disarankan review memakai model berbeda dari penulis kode.'));
  }

  MCG.viewKebutuhan = function () {
    const s = S();
    const input = field(s.requirement, (v) => (s.requirement = v), { rows: 9, placeholder: 'Tuliskan program yang ingin dibuat dalam bahasa natural...', id: 'requirement' });
    const empty = () => !s.requirement.trim();
    const needsText = [
      button('Buat spesifikasi', () => MCG.run('Membuat spesifikasi...', () => MCG.makeSpec()), { primary: true, disabled: empty() }),
      button('Jalankan otomatis sampai selesai', () => MCG.run('Menjalankan seluruh alur...', MCG.autoAll), { disabled: empty() }),
    ];
    input.addEventListener('input', () => needsText.forEach((b) => { b.disabled = busy() || empty(); }));
    return section('1. Kebutuhan program',
      h('p', { class: 'hint' }, 'Bahasa target: Python. Kode dijalankan dan dites di browser Anda (Pyodide), sehingga hanya pustaka standar yang didukung.'),
      input, modelEditor(), gateEditor(), h('div', { class: 'actions' }, ...needsText, button('Mulai ulang', () => MCG.resetAll())));
  };

  // ---------- 2. Spesifikasi ----------
  const SPEC_LISTS = [['requirements', 'Requirements'], ['constraints', 'Constraints'], ['quality_goals', 'Quality goals'], ['assumptions', 'Assumptions'], ['open_questions', 'Pertanyaan terbuka']];

  MCG.viewSpec = function () {
    const spec = S().spec;
    if (!spec) return section('2. Spesifikasi', h('p', { class: 'empty' }, 'Belum ada spesifikasi. Mulai dari langkah Kebutuhan.'));
    const text = (label, key, rows) => h('label', { class: 'stack' }, h('span', null, label), field(spec[key], (v) => (spec[key] = v), { rows }));
    const lists = SPEC_LISTS.map(([key, label]) =>
      h('label', { class: 'stack' }, h('span', null, label + ' (satu per baris)'),
        field(spec[key].join('\n'), (v) => (spec[key] = v.split('\n').map((x) => x.trim()).filter(Boolean)), { rows: Math.max(3, spec[key].length + 1) })));
    return section('2. Spesifikasi terstruktur', h('p', { class: 'hint' }, 'Periksa dan koreksi sebelum disetujui. Hal yang tidak jelas ada di Assumptions dan Pertanyaan terbuka.'),
      text('Judul', 'title', 1), text('Ringkasan', 'summary', 3), ...lists,
      h('div', { class: 'actions' }, button('Setujui spesifikasi dan buat prompt', () => MCG.run('Membuat prompt maintainability-aware...', () => MCG.makePrompt()), { primary: true })));
  };

  // ---------- 3. Prompt ----------
  MCG.viewPrompt = function () {
    const s = S();
    if (!s.prompt) return section('3. Prompt maintainability-aware', h('p', { class: 'empty' }, 'Setujui spesifikasi dulu.'));
    return section('3. Prompt maintainability-aware',
      h('p', { class: 'hint' }, 'Prompt = tulisan prompt engineer + aturan struktur proyek + 10 prinsip maintainability dengan ambang gate. Boleh Anda edit sebelum dipakai.'),
      field(s.prompt, (v) => (s.prompt = v), { rows: 22, mono: true }),
      h('div', { class: 'actions' }, button('Generate kode dan tes fungsional', () => MCG.run('Menghasilkan kode dan tes fungsional...', () => MCG.generate()), { primary: true })));
  };

  // ---------- 4. Versi kode ----------
  const fileViewer = (v) => {
    const names = Object.keys(v.files).sort();
    const view = h('pre', { class: 'code' });
    const pick = (name) => { view.textContent = v.files[name]; };
    const select = h('select', { onchange: (e) => pick(e.target.value) }, ...names.map((n) => h('option', { value: n }, n)));
    if (names.length) pick(names[0]);
    return h('div', null, select, view);
  };

  MCG.versionPicker = function () {
    const s = S();
    return h('div', { class: 'vpick' }, ...s.versions.map((v) =>
      h('button', { class: 'chip' + (v.n === s.selectedVersion ? ' on' : ''), onclick: () => { s.selectedVersion = v.n; MCG.commit(); } },
        'v' + v.n, v.gate ? badge(v.gate.passed ? 'lolos' : 'gagal', v.gate.passed ? 'good' : 'bad') : null)));
  };

  MCG.viewVersi = function () {
    const s = S();
    const v = MCG.getVersion(s.selectedVersion);
    if (!v) return section('4. Kode', h('p', { class: 'empty' }, 'Belum ada kode. Generate dari langkah Prompt.'));
    return section('4. Versi kode', MCG.versionPicker(), h('p', { class: 'hint' }, v.label + '. Berkas functional_tests/ adalah tes beku dari spesifikasi.'), fileViewer(v),
      v.feedback ? h('details', null, h('summary', null, 'Umpan balik yang dipakai untuk membuat versi ini'), h('pre', { class: 'code' }, v.feedback)) : null,
      h('div', { class: 'actions' },
        button('Nilai versi ini', () => MCG.run('Menilai v' + v.n + '...', (st) => MCG.assess(v.n, null, st)), { primary: true }),
        button('Jalankan loop otomatis dari versi ini', () => MCG.run('Menjalankan loop...', (st) => MCG.runLoop(v.n, st)))));
  };

  // ---------- 5. Penilaian ----------
  const gateTable = (g) => h('table', { class: 'tbl' }, h('thead', null, h('tr', null, ...['Kriteria', 'Ambang', 'Hasil', ''].map((t) => h('th', null, t)))),
    h('tbody', null, ...g.checks.map((c) => h('tr', null, h('td', null, c.name), h('td', null, c.expected), h('td', null, c.actual), h('td', null, badge(c.passed ? 'OK' : 'GAGAL', c.passed ? 'good' : 'bad'))))));

  const findingList = (findings, limit = 40) => h('ul', { class: 'findings' }, ...findings.slice(0, limit).map((f) =>
    h('li', { class: f.valid ? '' : 'invalid' }, badge(f.severity, 'sev-' + f.severity), ' ', h('strong', null, f.title),
      f.file ? h('code', null, ' ' + f.file + (f.line ? ':' + f.line : '')) : null, f.rule ? h('em', null, ' ' + f.rule) : null,
      f.valid ? null : h('div', { class: 'note' }, 'Ditolak validasi: ' + f.note), f.recommendation ? h('div', { class: 'note' }, 'Saran: ' + f.recommendation) : null)),
    findings.length > limit ? h('li', null, '... dan ' + (findings.length - limit) + ' lainnya') : null);

  function importBox(v) {
    let issues = '';
    let measures = '';
    const box = h('details', null, h('summary', null, 'Impor hasil SonarQube asli (menggantikan analisis bawaan)'),
      h('p', { class: 'hint' }, 'Unduh kode versi ini (tab Seleksi), scan dengan SonarQube Anda, lalu tempel JSON dari api/issues/search dan api/measures/component.'),
      h('label', { class: 'stack' }, h('span', null, 'JSON issues'), field('', (t) => (issues = t), { rows: 4, mono: true })),
      h('label', { class: 'stack' }, h('span', null, 'JSON measures'), field('', (t) => (measures = t), { rows: 4, mono: true })),
      button('Nilai ulang dengan laporan SonarQube ini', () => MCG.run('Menilai v' + v.n + ' dengan SonarQube...', (st) => MCG.assess(v.n, MCG.importSonar(issues, measures), st))));
    return box;
  }

  MCG.viewNilai = function () {
    const s = S();
    const v = MCG.getVersion(s.selectedVersion);
    if (!v) return section('5. Penilaian', h('p', { class: 'empty' }, 'Belum ada versi.'));
    if (!v.gate) return section('5. Penilaian', MCG.versionPicker(), h('p', { class: 'empty' }, 'v' + v.n + ' belum dinilai.'),
      h('div', { class: 'actions' }, button('Nilai versi ini', () => MCG.run('Menilai v' + v.n + '...', (st) => MCG.assess(v.n, null, st)), { primary: true })));
    const metrics = Object.entries(v.sonar.metrics).map(([k, val]) => h('span', { class: 'metric' }, h('b', null, val), ' ', k));
    return section('5. Penilaian v' + v.n, MCG.versionPicker(),
      h('h3', null, 'Gate otomatis ', badge(v.gate.passed ? 'LOLOS' : 'GAGAL', v.gate.passed ? 'good' : 'bad')), gateTable(v.gate),
      h('h3', null, 'Tes'), h('p', null, v.tests.passed + ' lulus dari ' + v.tests.total + ' tes' + (v.tests.errors ? ', ' + v.tests.errors + ' error' : '')),
      v.tests.passed === v.tests.total && !v.tests.errors ? null : h('pre', { class: 'code' }, v.tests.output),
      h('h3', null, 'Review AI (rata-rata ' + v.review.average + ')'), h('p', null, v.review.summary),
      h('div', { class: 'scores' }, ...Object.entries(v.review.scores).map(([c, sc]) => h('span', { class: 'metric' }, h('b', null, sc + '/5'), ' ' + c))),
      findingList(v.review.findings),
      h('h3', null, v.sonar.label), v.sonar.origin === 'builtin' ? h('p', { class: 'hint' }, 'Ini pengganti analisis SonarQube yang berjalan di browser dengan aturan dan rating serupa. Untuk hasil SonarQube asli, impor laporannya di bawah.') : null,
      h('div', { class: 'scores' }, ...metrics), findingList(v.sonar.findings), importBox(v),
      h('div', { class: 'actions' }, v.gate.passed ? null : button('Refactor dengan umpan balik ini', () => MCG.run('Refactor v' + v.n + '...', (st) => MCG.improve(v.n, st).then((n) => MCG.assess(n, null, st))), { primary: true })));
  };

  // ---------- 6. Seleksi akhir ----------
  const STATUS_TEXT = { APPROVED: 'APPROVED', REJECTED: 'REJECTED', MENUNGGU_PERSETUJUAN: 'Lolos gate, menunggu persetujuan Anda' };

  MCG.viewSeleksi = function () {
    const s = S();
    const assessed = s.versions.filter((v) => v.gate);
    if (!assessed.length) return section('6. Seleksi akhir', h('p', { class: 'empty' }, 'Belum ada versi yang dinilai.'));
    const { selected, status } = MCG.finalResult();
    const rows = assessed.map((v) => h('tr', { class: selected && selected.n === v.n ? 'win' : '' }, h('td', null, 'v' + v.n), h('td', null, v.tests.passed + '/' + v.tests.total),
      h('td', null, String(v.review.average)), h('td', null, String(v.sonar.findings.length)), h('td', null, v.sonar.metrics.maintainability_letter || '?'),
      h('td', null, MCG.debtMinutes(v) + ' mnt'), h('td', null, badge(v.gate.passed ? 'LOLOS' : 'GAGAL', v.gate.passed ? 'good' : 'bad'))));
    const report = MCG.reportMarkdown();
    return section('6. Seleksi akhir',
      h('p', { class: 'status' }, 'Status: ', badge(STATUS_TEXT[status], status === 'APPROVED' ? 'good' : status === 'REJECTED' ? 'bad' : 'warn'), selected ? ' versi terpilih v' + selected.n + ' (technical debt terendah di antara yang lolos)' : ''),
      h('table', { class: 'tbl' }, h('thead', null, h('tr', null, ...['Versi', 'Tes', 'Skor AI', 'Issue', 'Rating', 'Tech debt', 'Gate'].map((t) => h('th', null, t)))), h('tbody', null, ...rows)),
      status === 'REJECTED' ? h('p', { class: 'hint' }, 'Tidak ada versi yang lolos gate. Periksa kriteria yang gagal di langkah Penilaian, longgarkan gate, atau jalankan refactor lagi.') : null,
      h('div', { class: 'actions' },
        selected && status === 'MENUNGGU_PERSETUJUAN' ? button('Setujui v' + selected.n, () => { MCG.approve(selected.n); }, { primary: true }) : null,
        selected ? button('Unduh kode v' + selected.n + ' (ZIP)', () => MCG.run('Menyiapkan ZIP...', () => MCG.exportZip(selected.n))) : null,
        s.versions.length ? button('Unduh kode versi terbuka (ZIP)', () => MCG.run('Menyiapkan ZIP...', () => MCG.exportZip(s.selectedVersion))) : null,
        button('Unduh laporan', () => MCG.run('Menyimpan laporan...', () => MCG.exportReport(report))),
        button('Salin laporan', async (e) => { const ok = await MCG.copyText(report); e.target.textContent = ok ? 'Tersalin' : 'Gagal menyalin'; })),
      h('details', null, h('summary', null, 'Pratinjau laporan'), h('pre', { class: 'code' }, report)));
  };

  // ---------- otomatis ----------
  MCG.autoAll = async function (onStatus) {
    const s = S();
    onStatus('Membuat spesifikasi...');
    await MCG.makeSpec();
    onStatus('Menyetujui spesifikasi dan membuat prompt...');
    await MCG.makePrompt();
    onStatus('Menghasilkan kode dan tes fungsional...');
    await MCG.generate();
    await MCG.runLoop(s.versions[0].n, onStatus);
  };
})();
