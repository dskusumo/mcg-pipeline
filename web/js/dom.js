/* Pembantu DOM: semua teks lewat textContent agar keluaran LLM tidak pernah menjadi markup. */
(function () {
  'use strict';
  const MCG = window.MCG;

  /** h('div', {class:'x', onclick: fn}, 'teks', childNode, ...) */
  MCG.h = function (tag, attrs, ...children) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === false || v === null || v === undefined) continue;
      if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
      else if (k === 'class') el.className = v;
      else if (k === 'value') el.value = v;
      else el.setAttribute(k, v === true ? '' : v);
    }
    for (const child of children.flat()) {
      if (child === null || child === undefined || child === false) continue;
      el.append(child.nodeType ? child : document.createTextNode(String(child)));
    }
    return el;
  };

  /** Textarea yang menyimpan ke state tanpa render ulang (agar fokus tidak hilang). */
  MCG.field = function (value, onInput, { rows = 6, mono = false, placeholder = '', id } = {}) {
    const el = MCG.h('textarea', { rows, class: mono ? 'mono' : '', placeholder, id });
    el.value = value || '';
    el.addEventListener('input', () => { onInput(el.value); MCG.persistQuiet(); });
    return el;
  };

  MCG.persistQuiet = () => { try { localStorage.setItem('mcg-web-state-v1', JSON.stringify(MCG.state)); } catch (_) { /* abaikan */ } };

  MCG.badge = (text, kind) => MCG.h('span', { class: 'badge ' + (kind || '') }, text);
})();
