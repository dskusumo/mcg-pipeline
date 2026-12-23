/* Ekspor: ZIP versi terpilih dan laporan, lewat kemampuan `downloads`. */
(function () {
  'use strict';
  const MCG = window.MCG;

  async function save(filename, data) {
    const downloads = await window.claude.use('downloads');
    if (!downloads) throw new Error('Unduhan tidak tersedia di tampilan ini. Gunakan tombol Salin.');
    try {
      await downloads.save({ filename, data });
    } catch (e) {
      if (e && e.code === 'declined') return;
      throw new Error('Gagal menyimpan: ' + (e && e.message ? e.message : 'tidak diketahui'));
    }
  }

  MCG.exportZip = async function (n) {
    const v = MCG.getVersion(n);
    const zip = new window.JSZip();
    for (const [path, content] of Object.entries(v.files)) zip.file(path, content);
    zip.file('REPORT.md', MCG.reportMarkdown());
    await save('mcg-v' + n + '.zip', await zip.generateAsync({ type: 'blob' }));
  };

  MCG.exportLlmLog = () => save('mcg-llm-output.txt', MCG.llmLogText());

  MCG.exportReport = (text) => save('mcg-report.md', text);

  MCG.copyText = async function (text) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch (_) {
      return false;
    }
  };
})();
