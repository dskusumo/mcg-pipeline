/* Mode salin-tempel: untuk model non-Claude. Menampilkan prompt, lalu menunggu jawaban yang ditempel pengguna. */
(function () {
  'use strict';
  const MCG = window.MCG;
  const { h } = MCG;

  const PURPOSE_LABEL = {
    spec: 'Menyusun spesifikasi', prompt: 'Menulis prompt', codegen: 'Generate kode', 'functional-tests': 'Menulis tes fungsional',
    review: 'Review kode', refactor: 'Refactor kode',
  };

  const countMatches = (text, re) => (text.match(re) || []).length;

  /** Blok '=== FILE:' yang lebih banyak daripada '=== END FILE ===' berarti jawaban terpotong. */
  MCG.hasUnclosedFile = (text) => countMatches(text, /^=== FILE:/gm) > countMatches(text, /^=== END FILE ===/gm);

  /** Tampilkan dialog dan kembalikan { text, truncated } dari jawaban yang ditempel pengguna. */
  MCG.manualAsk = function ({ purpose, model, input }) {
    return new Promise((resolve, reject) => {
      const host = document.getElementById('modal');
      const promptBox = h('textarea', { class: 'mono', rows: 9, readonly: true });
      promptBox.value = input;
      const answer = h('textarea', { class: 'mono answer', rows: 10, placeholder: 'Tempel jawaban ' + model.label + ' di sini...' });
      const truncatedBox = h('input', { type: 'checkbox', id: 'manual-truncated' });
      const note = h('div', { class: 'hint' }, 'Ukuran prompt: ' + input.length.toLocaleString('id-ID') + ' karakter.');
      const close = () => host.replaceChildren();
      const copy = h('button', { class: 'btn', onclick: async () => {
        const ok = await MCG.copyText(input);
        if (!ok) promptBox.select();
        note.textContent = ok ? 'Prompt tersalin.' : 'Salin otomatis gagal: teks sudah dipilih, tekan Ctrl/Cmd+C.';
      } }, 'Salin prompt');
      const submit = h('button', { class: 'btn primary', onclick: () => {
        const text = answer.value;
        if (!text.trim()) { note.textContent = 'Tempel jawaban dulu.'; return; }
        close();
        resolve({ text, truncated: truncatedBox.checked || MCG.hasUnclosedFile(text) });
      } }, 'Kirim jawaban');
      const cancel = h('button', { class: 'btn', onclick: () => { close(); reject(new Error('Dibatalkan oleh pengguna pada langkah ' + purpose + '.')); } }, 'Batal');
      host.replaceChildren(h('div', { class: 'modal-backdrop' }, h('div', { class: 'modal-card', role: 'dialog', 'aria-modal': 'true', 'aria-label': 'Salin-tempel ke ' + model.label },
        h('h2', null, (PURPOSE_LABEL[purpose] || purpose) + ' dengan ' + model.label),
        h('ol', { class: 'manual-steps' },
          h('li', null, 'Salin prompt di bawah.'), h('li', null, 'Tempel ke chat ' + model.label + ' (percakapan baru) lalu kirim.'),
          h('li', null, 'Salin seluruh jawabannya dan tempel di kotak jawaban.')),
        promptBox, h('div', { class: 'actions' }, copy), note,
        answer,
        h('label', { class: 'check' }, truncatedBox, ' Jawaban terpotong/belum lengkap (otomatis terdeteksi bila ada berkas yang belum ditutup)'),
        h('div', { class: 'actions' }, submit, cancel))));
      answer.focus();
    });
  };
})();
