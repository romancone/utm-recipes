// node catalog/test_generator.mjs <page.html> <base id> '<JSON steps>'
// Runs an application page's own script against a minimal stand-in for the document and prints what the page showed
// after each step and what Copy put on the clipboard. Used by test_catalog.py; nothing here is part of the site.
import fs from 'node:fs';
const page = fs.readFileSync(process.argv[2], 'utf8');
const data = page.match(/<script type="application\/json" id="data">(.*?)<\/script>/s)[1];
const code = page.match(/<script>\n(.*?)<\/script>/s)[1];
const els = {};
const el = (id) => els[id] ??= { id, value: '', checked: false, textContent: '', dataset: {}, listeners: {}, children: [], addEventListener(t, f) { this.listeners[t] = f; }, appendChild(c) { this.children.push(c); } };
el('data').textContent = data.replace(/<\\\//g, '</');
const parsed = JSON.parse(el('data').textContent);
el('name').value = parsed.name; el('base').value = process.argv[3];
for (const s of parsed.settings) { el('k:' + s.name).value = s.default; el('k:' + s.name).dataset.key = s.name; el('s:' + s.name); el('r:' + s.name).dataset.reset = s.name; }
let clip = null;
globalThis.document = {
  getElementById: el,
  querySelector: (q) => { let m = q.match(/\[data-(key|secret)="(.*)"\]/); if (m[1] === 'secret' && !page.includes('data-secret="' + m[2] + '"')) return null; return el((m[1] === 'key' ? 'k:' : 's:') + m[2]); },
  querySelectorAll: (q) => q.includes('data-reset') ? parsed.settings.map((s) => el('r:' + s.name)) : [...parsed.settings.flatMap((s) => [el('k:' + s.name), el('s:' + s.name)]), el('name'), el('base')],
  createElement: () => ({ textContent: '' }),
};
globalThis.window = { addEventListener() {} }; globalThis.location = {};
Object.defineProperty(globalThis, 'navigator', { value: { clipboard: { writeText: async (t) => { clip = t; } } }, configurable: true });
(0, eval)(code);
// The real page clears the list by setting textContent; the stand-in does the same.
Object.defineProperty(el('addresses'), 'textContent', { set(v) { this.children = []; }, get() { return ''; } });
const set = (k, v) => { el('k:' + k).value = v; el('k:' + k).listeners.input(); };
const mark = (k, on) => { el('s:' + k).checked = on; el('s:' + k).listeners.input(); };
const steps = JSON.parse(process.argv[4] || '[]'), out = [];
const snapshot = () => ({ command: el('command').textContent, overrides: el('overrides').textContent, secrets: el('secrets').textContent, addresses: el('addresses').children.map((c) => c.textContent),
  values: Object.fromEntries(parsed.settings.map((s) => [s.name, el('k:' + s.name).value])), disabled: parsed.settings.filter((s) => el('k:' + s.name).disabled).map((s) => s.name) });
out.push(snapshot());
for (const [verb, key, value] of steps) {
  if (verb === 'set') set(key, value); else if (verb === 'secret') mark(key, value); else if (verb === 'reset') el('r:' + key).listeners.click();
  else if (verb === 'name') { el('name').value = key; el('name').listeners.input(); }
  out.push(snapshot());
}
await el('copy').listeners.click();
console.log(JSON.stringify({ states: out, clipboard: clip, copied: el('copied').textContent }));
