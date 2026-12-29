// Runs the Config page's script against a stub DOM and a stub of OrcaSlicer's window.orca bridge.
// Usage: node config_page.test.js <page.js> <config.json> <global|preset>   (exit 1 on failure)
const fs = require('fs');
const assert = require('assert');
const [pageJs, cfgPath, scope] = process.argv.slice(2);

function El(tag) {
  return { tag, kids: [], ev: {}, hidden: false, checked: false, disabled: false,
    appendChild(c) { this.kids.push(c); return c; },
    setAttribute(k, v) { this[k] = v === '' ? true : v; },
    addEventListener(e, f) { (this.ev[e] = this.ev[e] || []).push(f); },
    fire(e) { (this.ev[e] || []).forEach(f => f()); },
    set innerHTML(v) { this.kids = []; } };
}
const app = El('div'), barEl = El('div');
global.document = { createElement: El, createTextNode: d => ({ tag: '#t', data: d, kids: [] }),
  getElementById: id => (id === 'app' ? app : barEl) };
let stored = JSON.parse(fs.readFileSync(cfgPath, 'utf8')), saved = null, onCfg = null;
global.orca = { getConfig: () => stored, saveConfig: c => { saved = c; }, getContext: () => ({ scope }),
  onConfig: cb => { onCfg = cb; cb(stored); } };
eval(fs.readFileSync(pageJs, 'utf8'));

const all = (n, f, out = []) => { if (f(n)) out.push(n); n.kids.forEach(k => all(k, f, out)); return out; };
const texts = n => all(n, x => x.tag === '#t').map(x => x.data);
const button = (n, label) => all(n, x => x.tag === 'button' && x.kids[0] && x.kids[0].data === label);
const boxes = () => all(app, x => x.tag === 'input' && x.type === 'checkbox');

assert(texts(app).includes('General'));
assert.strictEqual(button(app, 'Forget').length, stored.printers.length);

if (scope === 'preset') {      // shared settings: read only from a preset's plugin config
  assert(texts(app).some(t => t.startsWith('These settings are shared by every profile')));
  assert(boxes().every(b => b.disabled));
  assert(barEl.hidden);
  process.exit(0);
}

assert(boxes().every(b => !b.disabled));
const bed = boxes()[1];                                   // "Bed leveling before the print"
assert.strictEqual(bed.checked, stored.bedLevel !== false);
bed.checked = !bed.checked; bed.fire('change');
button(app, 'Forget')[0].fire('click');
const save = button(barEl, 'Save')[0];
assert(!save.disabled);
save.fire('click');
assert.strictEqual(saved.bedLevel, !(stored.bedLevel !== false));
assert.deepStrictEqual(saved.printers.map(p => p.host), stored.printers.slice(1).map(p => p.host));
assert.strictEqual(saved.current, stored.printers[1].host);
assert.strictEqual(saved.schema, 1);
onCfg(saved);
assert(texts(barEl)[0].startsWith('Saved'));

button(barEl, 'Restore defaults')[0].fire('click');
button(barEl, 'Save')[0].fire('click');
assert.strictEqual(saved.endMode, 'AUTO');
assert.strictEqual(saved.printers.length, stored.printers.length - 1);   // printers are kept
console.log('config page ok (' + scope + ')');
