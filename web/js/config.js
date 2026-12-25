/* Konstanta dan gate default. Semua modul berbagi namespace window.MCG. */
(function () {
  'use strict';
  const MCG = (window.MCG = window.MCG || {});

  MCG.CHARACTERISTICS = ['modularity', 'reusability', 'analysability', 'modifiability', 'testability'];
  MCG.SEVERITY_RANK = { blocker: 5, critical: 4, major: 3, minor: 2, info: 1 };
  MCG.RATING_ORDER = 'ABCDE';
  MCG.MAX_FEEDBACK_ITEMS = 80;
  MCG.COGNITIVE_RULES = ['python:S3776', 'builtin:cognitive-complexity'];
  MCG.PYODIDE_VERSION = 'v314.0.8';

  /** Gate default; dapat diubah pengguna di UI sebelum penilaian. */
  MCG.defaultGate = () => ({
    tests: { minPassRate: 1, minTests: 1 },
    sonar: { maxBlocker: 0, maxCritical: 0, maxRating: 'B', maxDuplicationPct: 3, maxCognitive: 15 },
    ai: { minAverage: 4.0, minEach: 3, maxBlockerFindings: 0 },
    requireHumanApproval: true,
    maxIterations: 3,
  });

  /** Penyedia LLM. Hanya Claude yang otomatis (kemampuan `sample`); lainnya lewat salin-tempel karena artefak tidak boleh memanggil host lain. */
  MCG.PROVIDERS = [
    { id: 'claude', label: 'Claude', auto: true },
    { id: 'gpt', label: 'GPT (OpenAI)' },
    { id: 'gemini', label: 'Gemini (Google)' },
    { id: 'deepseek', label: 'DeepSeek' },
    { id: 'other', label: 'Model lain' },
  ];
  MCG.defaultModels = () => ({ main: { provider: 'claude', name: '' }, review: { provider: 'same', name: '' } });

  MCG.now = () => new Date().toISOString();
  MCG.sleep = (ms) => new Promise((r) => setTimeout(r, ms));
})();
