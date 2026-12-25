/* LLM lewat kemampuan `sample` artefak (Claude). Semua keluaran dicatat agar bisa diunduh sebagai teks. */
(function () {
  'use strict';
  const MCG = window.MCG;
  const MAX_LOG_ENTRIES = 12;
  const MAX_CONTINUATIONS = 4;
  let samplePromise = null;

  const getSample = () => (samplePromise = samplePromise || window.claude.use('sample'));

  /** Model untuk satu langkah: review memakai model reviewer (bila dipilih), selain itu model utama. */
  MCG.resolveModel = function (purpose) {
    const models = MCG.state.models || MCG.defaultModels();
    const choice = purpose === 'review' && models.review.provider !== 'same' ? models.review : models.main;
    const base = MCG.PROVIDERS.find((p) => p.id === choice.provider) || MCG.PROVIDERS[0];
    return { provider: base.id, auto: Boolean(base.auto), label: base.label + (choice.name ? ' ' + choice.name : '') };
  };

  function record(purpose, text, truncated) {
    const log = (MCG.state.llmLog = MCG.state.llmLog || []);
    log.push({ ts: MCG.now(), purpose, truncated, text });
    if (log.length > MAX_LOG_ENTRIES) log.shift();
  }

  /** Panggil Claude; kembalikan { text, truncated } dan catat keluarannya. `tier`: 'default' | 'complex'. */
  MCG.llmRaw = async function (purpose, system, prompt, { tier = 'complex', signal, onText } = {}) {
    const input = 'INSTRUKSI SISTEM:\n' + system + '\n\n---\nPERMINTAAN:\n' + prompt;
    const model = MCG.resolveModel(purpose);
    if (!model.auto) {
      const answer = await MCG.manualAsk({ purpose, model, input });
      record(purpose + ' [' + model.label + ']', answer.text, answer.truncated);
      return answer;
    }
    if (!window.claude) throw new Error('Claude otomatis hanya tersedia saat halaman dibuka sebagai artefak di claude.ai. Pilih model lain (salin-tempel) di langkah Kebutuhan.');
    const sample = await getSample();
    if (!sample) throw new Error('Kemampuan "Tanya Claude" tidak tersedia di tampilan ini.');
    let result;
    try {
      result = await sample(input, { modelTier: tier, cache: false, signal, onText });
    } catch (e) {
      if (e && e.text) record(purpose + ' [' + model.label + ']', e.text, true);
      throw new Error('[' + purpose + '] ' + (e && e.message ? e.message : 'LLM gagal') + (e && e.code ? ' (' + e.code + ')' : ''));
    }
    record(purpose + ' [' + model.label + ']', result.text, Boolean(result.truncated));
    return { text: result.text, truncated: Boolean(result.truncated) };
  };

  /** Untuk keluaran yang harus utuh (JSON/teks): jawaban terpotong dianggap error, teksnya tetap tersimpan di log. */
  MCG.llm = async function (purpose, system, prompt, options) {
    const { text, truncated } = await MCG.llmRaw(purpose, system, prompt, options);
    if (truncated) throw new Error('[' + purpose + '] jawaban terpotong karena terlalu panjang. Keluaran parsial tersimpan; unduh lewat tombol "Unduh keluaran LLM (.txt)".');
    return text;
  };

  const tryParse = (text) => {
    try { return MCG.parseFiles(text); } catch (_) { return { files: {}, deletes: [] }; }
  };

  /**
   * Untuk keluaran berupa blok berkas. Bila jawaban terpotong, berkas yang sudah selesai dipertahankan
   * lalu Claude diminta melanjutkan sisanya (maksimal MAX_CONTINUATIONS kali).
   */
  MCG.llmFiles = async function (purpose, system, prompt, options) {
    const files = {};
    const deletes = [];
    let request = prompt;
    for (let round = 0; round <= MAX_CONTINUATIONS; round++) {
      const { text, truncated } = await MCG.llmRaw(purpose, system, request, options);
      const parsed = tryParse(text);
      const before = Object.keys(files).length + deletes.length;
      Object.assign(files, parsed.files);
      deletes.push(...parsed.deletes.filter((d) => !deletes.includes(d)));
      if (!truncated) {
        if (!Object.keys(files).length && !deletes.length) throw new Error("[" + purpose + "] tidak ada blok '=== FILE: ... ===' pada keluaran LLM");
        return { files, deletes };
      }
      if (Object.keys(files).length + deletes.length === before) {
        throw new Error('[' + purpose + '] jawaban terpotong sebelum ada berkas yang selesai. Keluaran parsial tersimpan; unduh lewat "Unduh keluaran LLM (.txt)" atau sederhanakan kebutuhan.');
      }
      request = prompt + '\n\nJawaban sebelumnya terpotong. Berkas yang SUDAH selesai (jangan ditulis ulang): ' + Object.keys(files).join(', ') +
        '.\nTulis HANYA berkas yang belum ada (termasuk berkas yang terpotong) dengan format yang sama.';
    }
    throw new Error('[' + purpose + '] masih terpotong setelah ' + MAX_CONTINUATIONS + ' kali lanjutan. Keluaran tersimpan; unduh lewat "Unduh keluaran LLM (.txt)".');
  };

  MCG.llmLogText = () =>
    (MCG.state.llmLog || []).map((e, i) => '##### ' + (i + 1) + '. ' + e.purpose + ' | ' + e.ts + (e.truncated ? ' | TERPOTONG' : '') + '\n' + e.text).join('\n\n');
})();
