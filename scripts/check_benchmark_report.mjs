// Offline DOM simulation: verifies report calculations and filter populations.
// This is a runtime check, not a visual browser/layout inspection.
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

const html = fs.readFileSync(process.argv[2], 'utf8');
const source = html.slice(html.lastIndexOf('<script>') + 8).split('</script>')[0];
const nodes = new Map();
const handlers = new Map();
let capturedBlob;
const requestedCase = process.argv.includes('--case') ? process.argv[process.argv.indexOf('--case') + 1] : '';
function node(id) {
  return { id, value: '', checked: false, hidden: false, innerHTML: '', textContent: '',
    dataset: {}, className: '', classList: { toggle: () => true },
    setAttribute() {}, querySelectorAll() { return []; }, click() {},
    addEventListener(event, callback) { handlers.set(`${id}/${event}`, callback); } };
}
for (const match of html.matchAll(/\bid="([^"]+)"/g)) nodes.set(match[1], node(match[1]));
for (const id of ['workload', 'dataset', 'compression-scope']) nodes.get(id).value = 'all';
nodes.get('condition').value = 'full';
const embedded = html.match(/<script id="benchmark-data"[^>]*data-encoding="([^"]+)" data-bytes="([^"]+)"[^>]*>([\s\S]*?)<\/script>/);
assert(embedded, 'Missing embedded data');
Object.assign(nodes.get('benchmark-data'), { textContent: embedded[3], dataset: { encoding: embedded[1], bytes: embedded[2] } });
const errors = [];
const context = vm.createContext({
  Uint8Array, Blob, Response, DecompressionStream, atob, TextDecoder, TextEncoder, URLSearchParams,
  setTimeout: callback => callback(),
  URL: { createObjectURL: blob => { capturedBlob = blob; return 'blob:test'; }, revokeObjectURL() {} },
  window: { print() {}, location: { search: requestedCase ? '?case=' + encodeURIComponent(requestedCase) : '' } },
  document: {
    getElementById(id) { assert(nodes.has(id), `Missing element ${id}`); return nodes.get(id); },
    querySelector: () => node('title'), createElement: () => node('download'),
  },
  console: { log() {}, error: error => errors.push(String(error)) },
});
vm.runInContext(source, context);
await context.window.__benchmarkReportReady;
assert.deepEqual(errors, []);
assert.equal(nodes.get('error').textContent, '');

let raw;
if (embedded[1] === 'json') raw = embedded[3];
else {
  let bytes;
  if (embedded[1] === 'gzip-base64') bytes = Buffer.from(embedded[3], 'base64');
  else {
    bytes = new Uint8Array(+embedded[2]); let accumulator = 0, bits = 0, index = 0;
    for (const character of embedded[3]) {
      accumulator = (accumulator << 15) | (character.charCodeAt(0) - 0x3400); bits += 15;
      while (bits >= 8) { bits -= 8; if (index < bytes.length) bytes[index++] = (accumulator >>> bits) & 255; }
      accumulator &= (1 << bits) - 1;
    }
  }
  raw = await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).text();
}
let data = JSON.parse(raw);
if (data.schema === 'benchmark-string-table.v1') {
  const envelope = data;
  function restore(value) {
    if (Array.isArray(value)) return value.map(restore);
    if (value && typeof value === 'object') {
      if (Object.keys(value).length === 1 && Object.hasOwn(value, envelope.marker)) return envelope.strings[value[envelope.marker]];
      return Object.fromEntries(Object.entries(value).map(([key, child]) => [key, restore(child)]));
    }
    return value;
  }
  data = restore(envelope.value);
}
if (requestedCase) {
  assert.equal(data.cases[Number(nodes.get('case-select').value)].id, requestedCase, 'Deep link selected the wrong input');
}
if (data.website_followups) {
  assert(nodes.get('website-later-followups').innerHTML.includes('Complete 0.25 follow-up'));
  assert(nodes.get('website-later-followups').innerHTML.includes('Complete 0.15 follow-up'));
}
const sidecarPath = process.argv[2].replace(/\.html$/i, '.json');
let losslessSidecarMatch = false;
if (fs.existsSync(sidecarPath)) {
  const expected = JSON.parse(fs.readFileSync(sidecarPath, 'utf8'));
  expected.cases = expected.cases.map(c => ({ ...c, variants: c.variants.map(v => Object.fromEntries(Object.entries(v).filter(([key]) => !['after_html','after_text'].includes(key)))) }));
  assert.deepEqual(data, expected, 'Embedded report differs from its complete evidence sidecar');
  losslessSidecarMatch = true;
}
const scopes = data.expanded_analysis ? ['all', ...new Set(data.cases.map(c => c.compression_disposition))] : ['all'];
const datasets = ['all', ...new Set(data.cases.map(c => c.dataset))];
let selections = 0;
const conditions = [...new Set(data.cases.flatMap(c => c.variants.map(v => v.condition)))].filter(condition => condition !== 'unchanged');
for (const scope of scopes) for (const dataset of datasets) for (const condition of conditions) {
  nodes.get('compression-scope').value = scope;
  nodes.get('dataset').value = dataset;
  nodes.get('condition').value = condition;
  handlers.get('dataset/change')();
  assert.equal(nodes.get('error').textContent, '', `${scope}/${dataset}/${condition}`);
  handlers.get('download-ledger/click')();
  const csv = (await capturedBlob.text()).trim().split('\n');
  const cases = data.cases.filter(c => (scope === 'all' || c.compression_disposition === scope) && (dataset === 'all' || c.dataset === dataset));
  const expected = cases.reduce((n, c) => n + (c.variants.find(v => v.condition === condition)?.calls.length ?? 0), 0);
  assert.equal(csv.length - 1, expected, 'Downloaded ledger population mismatch');
  assert(nodes.get('cost-description').textContent.startsWith(`${expected} of ${expected}`), 'Coverage denominator mismatch');
  selections++;
}
for (let i = 0; i < data.cases.length; i++) {
  nodes.get('case-select').value = String(i);
  handlers.get('case-select/change')();
  assert(nodes.get('question').textContent.includes(data.cases[i].question));
}
console.log(JSON.stringify({ status: 'passed', selections, inspectedCases: data.cases.length, consoleErrors: errors.length, losslessSidecarMatch, deepLinkVerified: !!requestedCase, scope: 'Offline calculations, controls and data decoding; layout not inspected.' }));
