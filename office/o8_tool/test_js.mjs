// O8 gate: the browser code (web/fast.js) must give the same answers as Python's fast.py on the 150 O7 offices.
//   node office/o8_tool/test_js.mjs
import { readFileSync, readdirSync } from "node:fs";
import { compliance, loadModel } from "./web/fast.js";

const here = new URL(".", import.meta.url);
const buf = readFileSync(new URL("web/model.bin", here));
const M = loadModel(JSON.parse(readFileSync(new URL("web/model.json", here))), buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.length));
const dir = new URL("../o7_validate/cache/", here);

let worst = { mepi: 0, base: 0, cool: 0, pes: 0 }, levels = 0, n = 0;
const t0 = performance.now();
for (const f of readdirSync(dir)) {
  const r = JSON.parse(readFileSync(new URL(f, dir)));
  const js = compliance(r.design, M), py = r.fast;
  const pct = (a, b) => Math.abs(a / b - 1) * 100;
  worst.mepi = Math.max(worst.mepi, pct(js.proposed.mepi, py.mepi));
  worst.base = Math.max(worst.base, pct(js.baseline_mepi, py.baseline_mepi));
  worst.cool = Math.max(worst.cool, pct(js.proposed.cooling_load, py.parts.cooling_load));
  worst.pes = Math.max(worst.pes, Math.abs(js.pes - py.pes));
  levels += js.level === py.level; n++;
}
const ms = (performance.now() - t0) / n;
console.log(`${n} offices, ${ms.toFixed(0)} ms each (5 evaluations: proposed + 4 baselines)`);
console.log(`worst difference JS vs Python: MEPI ${worst.mepi.toExponential(1)}%, baseline ${worst.base.toExponential(1)}%, ` +
            `cooling ${worst.cool.toExponential(1)}%, PES ${worst.pes.toExponential(1)} points; same level ${levels}/${n}`);
if (worst.mepi > 0.01 || worst.base > 0.01 || worst.cool > 0.01 || worst.pes > 0.01 || levels !== n) { console.log("FAIL"); process.exit(1); }
console.log("PASS");
