// Automatic test: the browser model must give the same features and predictions as Python.
// Reference cases come from surrogate/b7_tool/make_reference.py. Run:  node tool/dev/check.mjs
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { features, parseModel, predict, problems } from '../js/model.js';

const dir = fileURLToPath(new URL('../model/', import.meta.url));
const meta = JSON.parse(readFileSync(dir + 'blr_surrogate.json', 'utf8'));
const buf = readFileSync(dir + 'blr_surrogate.bin');
const model = parseModel(meta, buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength));
const C = JSON.parse(readFileSync(dir + 'constants.json', 'utf8'));
const cases = JSON.parse(readFileSync(dir + 'reference_cases.json', 'utf8'));

let worstF = [0, ''], worstP = [0, ''], realism = 0;
for (const c of cases) {
  const f = features(c.inputs, C);
  for (const [k, v] of Object.entries(c.features)) {
    const js = f[k];
    const d = v === null ? (Number.isNaN(js) ? 0 : Infinity) : Math.abs(js - v) / Math.max(1, Math.abs(v));
    if (d > worstF[0]) worstF = [d, k];
  }
  const p = predict(model, c.inputs, C);
  for (const [t, v] of Object.entries(c.predicted)) {
    const d = Math.abs(p.value[t] - v) / Math.max(1e-3, Math.abs(v));
    if (d > worstP[0]) worstP = [d, t];
  }
  realism += problems(c.inputs, C).length;
}
const ok = worstF[0] < 1e-4 && worstP[0] < 1e-4 && realism === 0;  // 0.01 %: float32 weights + rounding noise
console.log(`${cases.length} reference cases`);
console.log(`  features:    worst relative difference ${worstF[0].toExponential(1)} (${worstF[1] || '-'})`);
console.log(`  predictions: worst relative difference ${worstP[0].toExponential(1)} (${worstP[1] || '-'})`);
console.log(`  realism check flags on valid buildings: ${realism}`);
console.log(ok ? 'ALL PASS' : 'FAIL');
process.exit(ok ? 0 : 1);
