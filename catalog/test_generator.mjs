// node catalog/test_generator.mjs <page.html> '<address fragment, or empty>' '<JSON steps>'
// Runs an application page's own script against a minimal stand-in for the document and prints what the page showed
// after each step and what the two Copy buttons put on the clipboard. Used by test_catalog.py; nothing here is part
// of the site.
import fs from 'node:fs';
const page = fs.readFileSync(process.argv[2], 'utf8');
const data = page.match(/<script type="application\/json" id="data">(.*?)<\/script>/s)[1];
const code = page.match(/<script>\n(.*?)<\/script>/s)[1];
const els = {};
const el = (id) => els[id] ??= { id, value: '', checked: false, hidden: false, textContent: '', dataset: {}, attributes: {}, listeners: {}, children: [],
  addEventListener(t, f) { this.listeners[t] = f; }, appendChild(c) { this.children.push(c); },
  setAttribute(n, v) { this.attributes[n] = v; }, removeAttribute(n) { delete this.attributes[n]; } };
el('data').textContent = data.replace(/<\\\//g, '</');
const parsed = JSON.parse(el('data').textContent);
// The form as the browser shows the page: the option marked selected, the values written into the fields, and
// hidden what the page marks hidden.
el('name').value = parsed.name;
el('base').value = page.match(/<select id="base">.*?<option value="([^"]+)" selected>/s)[1];
el('output').value = page.match(/<input id="output" value="([^"]*)"/)[1];
for (const [, id] of page.matchAll(/<\w+ (?:class="[^"]*" )?id="(\w+)" hidden>/g)) el(id).hidden = true;
for (const s of parsed.settings) { el('k:' + s.name).value = s.default; el('k:' + s.name).dataset.key = s.name; el('s:' + s.name); el('r:' + s.name).dataset.reset = s.name; }
let clip = null;
globalThis.document = {
  getElementById: el,
  querySelector: (q) => { let m = q.match(/\[data-(key|secret)="(.*)"\]/); if (m[1] === 'secret' && !page.includes('data-secret="' + m[2] + '"')) return null; return el((m[1] === 'key' ? 'k:' : 's:') + m[2]); },
  querySelectorAll: (q) => q.includes('data-reset') ? parsed.settings.map((s) => el('r:' + s.name)) : parsed.settings.flatMap((s) => [el('k:' + s.name), el('s:' + s.name)]),
  createElement: () => ({ textContent: '' }),
};
const replaced = [];
globalThis.window = { addEventListener() {} };
globalThis.location = { hash: process.argv[3] || '' };
globalThis.history = { replaceState(state, title, address) { replaced.push(address); } };
Object.defineProperty(globalThis, 'navigator', { value: { clipboard: { writeText: async (t) => { clip = t; } } }, configurable: true });
(0, eval)(code);
// The real page clears the list by setting textContent; the stand-in does the same.
Object.defineProperty(el('addresses'), 'textContent', { set(v) { this.children = []; }, get() { return ''; } });
const set = (k, v) => { el('k:' + k).value = v; el('k:' + k).listeners.input(); };
const mark = (k, on) => { el('s:' + k).checked = on; el('s:' + k).listeners.input(); };
const steps = JSON.parse(process.argv[4] || '[]'), out = [];
const shown = (id) => el(id).hidden ? null : { href: el(id).attributes.href ?? null, text: el(id).textContent };
const snapshot = () => ({ command: el('command').textContent, overrides: el('overrides').textContent, secrets: el('secrets').textContent, addresses: el('addresses').children.map((c) => c.textContent),
  values: Object.fromEntries(parsed.settings.map((s) => [s.name, el('k:' + s.name).value])), disabled: parsed.settings.filter((s) => el('k:' + s.name).disabled).map((s) => s.name),
  base: el('base').value, rejected: el('rejected').textContent, evidence: el('evidence').textContent, results: shown('results'), build: el('build').textContent, buildnote: el('buildnote').textContent,
  buildguide: shown('buildguide'), nodownload: el('nodownload').textContent,
  downloads: el('downloads').hidden ? null : { open: shown('open'), zip: shown('zip'), manifest: shown('manifest'), size: el('size').textContent, digest: el('digest').textContent },
  address: replaced.at(-1) ?? null, went: location.href ?? null });
out.push(snapshot());
for (const [verb, key, value] of steps) {
  if (verb === 'set') set(key, value); else if (verb === 'secret') mark(key, value); else if (verb === 'reset') el('r:' + key).listeners.click();
  else if (verb === 'name' || verb === 'output') { el(verb).value = key; el(verb).listeners.input(); }
  else if (verb === 'own') { el('own').checked = key; el('own').listeners.input(); }
  else if (verb === 'base') { el('base').value = key; el('base').listeners.change(); }
  else if (verb === 'revision') el('revision').listeners.change({ target: { value: key } });
  else throw new Error('unknown step ' + verb);
  out.push(snapshot());
}
await el('copy').listeners.click();
const command = clip;
clip = null;
await el('copybuild').listeners.click();
console.log(JSON.stringify({ states: out, clipboard: command, copied: el('copied').textContent, build: clip, built: el('built').textContent }));
