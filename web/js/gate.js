/* Gate seleksi akhir: evaluasi satu versi dan pemilihan versi terbaik yang lolos. */
(function () {
  'use strict';
  const MCG = window.MCG;

  const check = (name, expected, actual, passed) => ({ name, expected, actual, passed: Boolean(passed) });
  const ratingRank = (letter) => {
    const i = MCG.RATING_ORDER.indexOf(letter);
    return i < 0 ? MCG.RATING_ORDER.length : i;
  };
  const passRate = (t) => (t.total ? t.passed / t.total : 0);

  function testChecks(gate, t) {
    return [
      check('Tes lulus', Math.round(gate.tests.minPassRate * 100) + '%', t.passed + '/' + t.total + ' (' + Math.round(passRate(t) * 100) + '%)',
        passRate(t) >= gate.tests.minPassRate && !t.errors),
      check('Jumlah tes', '>= ' + gate.tests.minTests, String(t.total), t.total >= gate.tests.minTests),
    ];
  }

  function sonarChecks(gate, s) {
    const g = gate.sonar;
    const letter = (s.metrics || {}).maintainability_letter || '?';
    const cognitive = s.findings.filter((f) => MCG.COGNITIVE_RULES.includes(f.rule)).length;
    const dup = MCG.metricNumber(s, 'duplicated_lines_density');
    const label = s.origin === 'sonarqube' ? 'Sonar' : 'Statis';
    return [
      check(label + ': issue Blocker', '<= ' + g.maxBlocker, String(MCG.countSeverity(s, 'blocker')), MCG.countSeverity(s, 'blocker') <= g.maxBlocker),
      check(label + ': issue Critical', '<= ' + g.maxCritical, String(MCG.countSeverity(s, 'critical')), MCG.countSeverity(s, 'critical') <= g.maxCritical),
      check(label + ': rating maintainability', '<= ' + g.maxRating, letter, ratingRank(letter) <= ratingRank(g.maxRating)),
      check(label + ': duplikasi', '<= ' + g.maxDuplicationPct + '%', dup + '%', dup <= g.maxDuplicationPct),
      check(label + ': kompleksitas kognitif', '0 fungsi > ' + g.maxCognitive, cognitive + ' fungsi', cognitive === 0),
    ];
  }

  function reviewChecks(gate, r) {
    const g = gate.ai;
    const values = Object.values(r.scores);
    const lowest = values.length ? Math.min(...values) : null;
    const blockers = r.findings.filter((f) => f.valid && f.severity === 'blocker').length;
    return [
      check('Review AI: rata-rata skor', '>= ' + g.minAverage, String(r.average), r.average !== null && r.average >= g.minAverage),
      check('Review AI: skor terendah', '>= ' + g.minEach, String(lowest), lowest !== null && lowest >= g.minEach),
      check('Review AI: temuan blocker valid', '<= ' + g.maxBlockerFindings, String(blockers), blockers <= g.maxBlockerFindings),
    ];
  }

  /** Evaluasi otomatis; persetujuan manusia ditangani terpisah di finalStatus. */
  MCG.evaluateGate = function (gate, version) {
    const checks = [...testChecks(gate, version.tests), ...sonarChecks(gate, version.sonar), ...reviewChecks(gate, version.review)];
    return { checks, passed: checks.every((c) => c.passed) };
  };

  MCG.debtMinutes = (version) => MCG.metricNumber(version.sonar, 'sqale_index');

  /** Pemenang: technical debt terendah; seri -> skor review lebih tinggi -> versi lebih baru. */
  MCG.selectBest = function (versions) {
    const passing = versions.filter((v) => v.gate && v.gate.passed);
    passing.sort((a, b) => MCG.debtMinutes(a) - MCG.debtMinutes(b) || (b.review.average || 0) - (a.review.average || 0) || b.n - a.n);
    return passing[0] || null;
  };

  MCG.finalStatus = function (gate, selected, approvedVersion) {
    if (!selected) return 'REJECTED';
    return !gate.requireHumanApproval || approvedVersion === selected.n ? 'APPROVED' : 'MENUNGGU_PERSETUJUAN';
  };
})();
