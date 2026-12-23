/* Pyodide: menjalankan pytest dan analyzer Python di browser (dimuat malas saat pertama dipakai). */
(function () {
  'use strict';
  const MCG = window.MCG;
  const BASE = 'https://cdn.jsdelivr.net/pyodide/' + MCG.PYODIDE_VERSION + '/full/';
  const WORK_DIR = '/work';
  let enginePromise = null;

  const loadScript = (src) =>
    new Promise((resolve, reject) => {
      const el = document.createElement('script');
      el.src = src;
      el.onload = resolve;
      el.onerror = () => reject(new Error('gagal memuat ' + src));
      document.head.appendChild(el);
    });

  async function bootEngine(onStatus) {
    onStatus('Memuat Pyodide (sekali saja, ±10 MB)...');
    await loadScript(BASE + 'pyodide.js');
    const py = await window.loadPyodide({ indexURL: BASE });
    onStatus('Memuat pytest...');
    await py.loadPackage('pytest');
    for (const name of ['analyzer', 'runner']) {
      const source = await (await fetch('py/' + name + '.py')).text();
      py.FS.mkdirTree('/py');
      py.FS.writeFile('/py/' + name + '.py', source);
    }
    py.runPython("import sys\nsys.path.insert(0, '/py')\nimport analyzer, runner");
    return py;
  }

  MCG.pyEngine = (onStatus = () => {}) => (enginePromise = enginePromise || bootEngine(onStatus).catch((e) => ((enginePromise = null), Promise.reject(e))));

  function writeVersion(py, number, files) {
    const root = WORK_DIR + '/v' + number;
    try { py.FS.rmdir(root); } catch (_) { /* belum ada atau tidak kosong: ditimpa di bawah */ }
    for (const [rel, content] of Object.entries(files)) {
      const target = root + '/' + rel;
      py.FS.mkdirTree(target.slice(0, target.lastIndexOf('/')));
      py.FS.writeFile(target, content);
    }
    return root;
  }

  /** Jalankan tes unit + fungsional versi ini. `files` sudah memuat functional_tests. */
  MCG.runTests = async function (number, files, onStatus) {
    const py = await MCG.pyEngine(onStatus);
    const root = writeVersion(py, number, files);
    const runner = py.pyimport('runner');
    try {
      return JSON.parse(runner.run_pytest(root));
    } finally {
      runner.destroy();
    }
  };

  /** Analisis statis bawaan terhadap berkas sumber (src/). */
  MCG.analyzeBuiltin = async function (files, onStatus) {
    const py = await MCG.pyEngine(onStatus);
    const sources = Object.fromEntries(Object.entries(files).filter(([p]) => p.startsWith('src/')));
    const analyzer = py.pyimport('analyzer');
    try {
      return MCG.fromBuiltin(JSON.parse(analyzer.analyze(JSON.stringify(sources))));
    } finally {
      analyzer.destroy();
    }
  };
})();
