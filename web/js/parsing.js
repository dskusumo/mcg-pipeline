/* Parsing keluaran LLM: blok file, JSON, listing bernomor baris. */
(function () {
  'use strict';
  const MCG = window.MCG;

  const FILE_BLOCK = /^=== FILE: (.+?) ===\n([\s\S]*?)\n?^=== END FILE ===/gm;
  const DELETE_LINE = /^=== DELETE: (.+?) ===\s*$/gm;
  const FENCE = /^```[\w-]*\n([\s\S]*?)\n```\s*$/;

  MCG.safePath = function (raw) {
    const path = String(raw).trim().replace(/\\/g, '/').replace(/^\.\//, '');
    const parts = path.split('/');
    if (!path || path.startsWith('/') || parts.includes('..')) throw new Error('path tidak aman: ' + raw);
    return path;
  };

  const stripFence = (body) => {
    const m = FENCE.exec(body.replace(/^\n+|\n+$/g, ''));
    return m ? m[1] : body;
  };

  /** Kembalikan { files: {path: isi}, deletes: [path] }. */
  MCG.parseFiles = function (text) {
    const files = {};
    const deletes = [];
    for (const m of text.matchAll(FILE_BLOCK)) files[MCG.safePath(m[1])] = stripFence(m[2]).replace(/\n+$/, '') + '\n';
    for (const m of text.matchAll(DELETE_LINE)) deletes.push(MCG.safePath(m[1]));
    if (!Object.keys(files).length && !deletes.length) throw new Error("tidak ada blok '=== FILE: ... ===' pada keluaran LLM");
    return { files, deletes };
  };

  MCG.extractJSON = function (text) {
    const start = text.indexOf('{');
    const end = text.lastIndexOf('}');
    if (start < 0 || end <= start) throw new Error('tidak ada objek JSON pada keluaran LLM');
    try {
      return JSON.parse(text.slice(start, end + 1));
    } catch (e) {
      throw new Error('JSON tidak valid: ' + e.message);
    }
  };

  MCG.numberedListing = (files) =>
    Object.keys(files)
      .sort()
      .map((p) => '=== ' + p + ' ===\n' + files[p].split('\n').map((l, i) => String(i + 1).padStart(4) + '| ' + l).join('\n'))
      .join('\n\n');

  MCG.plainListing = (files) =>
    Object.keys(files)
      .sort()
      .map((p) => '=== FILE: ' + p + ' ===\n' + files[p].replace(/\s+$/, '') + '\n=== END FILE ===')
      .join('\n\n');

  MCG.collapse = (s) => String(s || '').replace(/\s+/g, ' ').trim();
})();
