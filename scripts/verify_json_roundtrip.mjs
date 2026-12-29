// Verify saved representations using the pinned upstream TOON decoder; no model calls.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { createHash } from 'node:crypto';

const report = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const { decode } = await import(pathToFileURL(process.argv[3]).href);
const rows = [];
for (const c of report.cases.filter(c => c.kind === 'JSON')) {
  const original = JSON.parse(c.variants.find(v => v.condition === 'unchanged').after_text);
  for (const v of c.variants) {
    let reconstructed;
    try { reconstructed = JSON.parse(v.after_text); }
    catch { reconstructed = decode(v.after_text); }
    assert.deepEqual(reconstructed, original, `${c.id}/${v.condition}: structured values changed`);
    rows.push({ case_id: c.id, condition: v.condition, structure_and_values_preserved: true,
      representation_sha256: createHash('sha256').update(v.after_text, 'utf8').digest('hex') });
  }
}
process.stdout.write(JSON.stringify({ status: 'passed', cases: new Set(rows.map(r => r.case_id)).size,
  representations_checked: rows.length, transformed_representations_checked: rows.filter(r => r.condition !== 'unchanged').length,
  decoder_source: process.argv[3], rows }, null, 2) + '\n');
