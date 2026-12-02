// O8 screen: reads the form, runs the fast method (fast.js), draws the results. No server: everything runs here.
import { compliance, loadModel } from "./fast.js";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
const SIZES = {
  rectangle: [["L", "Length", 60, 15, 120], ["W", "Width", 30, 10, 60]],
  L: [["A1", "Arm 1 length", 60, 20, 120], ["A2", "Arm 2 length", 50, 20, 120], ["d", "Wing depth", 18, 10, 30]],
  U: [["L", "Base length", 70, 30, 120], ["arm", "Arm length", 40, 15, 80], ["d", "Wing depth", 18, 10, 30]],
  courtyard: [["L", "Length", 60, 25, 120], ["W", "Width", 60, 25, 120], ["d", "Ring depth", 18, 10, 30]],
  octagon: [["D", "Width across flats", 45, 20, 80]],
};
const USES = [["compressor", "AC compressor", "--s1"], ["fans", "Fans", "--s2"], ["pumps", "Pumps + tower", "--s3"],
              ["lighting", "Lighting", "--s4"], ["equipment", "Equipment", "--s5"]];
const FLOOR_NAMES = { single: "Single floor", ground: "Ground floor", middle: "Typical middle floor", top: "Top floor" };

const form = document.getElementById("f"), out = document.getElementById("out");
const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const seq = () => css("--seq").split(",").map((s) => s.trim());
const f1 = (x, d = 1) => Number(x).toLocaleString("en-IN", { maximumFractionDigits: d, minimumFractionDigits: d });
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
let M = null, pinned = null, last = null, view = { month: null, floor: null };

function sizeFields(t) {
  document.getElementById("sizes").innerHTML = SIZES[t].map(([k, name, v, lo, hi]) =>
    `<label>${name} <small>m</small><input name="size_${k}" type="number" min="${lo}" max="${hi}" step="0.5" value="${v}"></label>`).join("");
}

function readDesign() {
  const bad = [...form.querySelectorAll("input")].filter((i) => !i.checkValidity());
  if (bad.length) {
    const i = bad[0], name = i.closest("label").firstChild.textContent.trim();
    throw new Error(`${name}: please enter a value between ${i.min} and ${i.max} (the range the model was trained on).`);
  }
  const v = (n) => form.elements[n].value, num = (n) => Number(v(n));
  return {
    template: v("template"), orientation: num("orientation"), floors: num("floors"), floor_height: num("floor_height"),
    sizes: Object.fromEntries(SIZES[v("template")].map(([k]) => [k, num(`size_${k}`)])),
    wwr: { N: num("wwr_N"), E: num("wwr_E"), S: num("wwr_S"), W: num("wwr_W") },
    glass_u: num("glass_u"), glass_shgc: num("glass_shgc"), overhang: num("overhang"), fins: num("fins"),
    wall_u: num("wall_u"), wall_mass: v("wall_mass"), wall_absorptance: num("wall_absorptance"),
    roof_u: num("roof_u"), roof_reflectance: num("roof_reflectance"), ach: num("ach"),
    lpd: num("lpd"), epd: num("epd"), m2_per_person: num("m2_per_person"), oa_per_person: num("oa_per_person"),
    start: num("start"), end: num("end"), days: num("days"),
    system: v("system"), cop: v("cop") === "" ? null : num("cop"), setpoint: num("setpoint"),
  };
}

const monthly = (profile) => profile.map((day, m) => (day.reduce((a, b) => a + b, 0) * DAYS[m]) / 1000);
const hvacSum = (e) => e.hvac.compressor + e.hvac.fans + e.hvac.pumps;
const endUses = (e) => ({ ...e.hvac, lighting: e.lighting, equipment: e.equipment });

function summary(r) {
  const p = r.proposed;
  return { "Total energy, MWh/yr": (p.mepi * p.floor_area) / 1000, "Total cooling load, MWh/yr": (p.cooling_load * p.floor_area) / 1000,
           "Energy (MEPI), kWh/m²·yr": p.mepi,"Savings vs ECSBC baseline, %": r.pes, "Cooling load, kWh/m²·yr": p.cooling_load,
           "AC size, kW": (p.zone_peak_sum_w * p.floor_area) / 1000, "AC electricity, kWh/m²·yr": hvacSum(p),
           "Lighting, kWh/m²·yr": p.lighting, "Equipment, kWh/m²·yr": p.equipment };
}

// ---------- pieces of the page ----------
function tiles(r) {
  const p = r.proposed;
  const status = { "Super ECSBC": "--good", "ECSBC+": "--good", ECSBC: "--good", "does not comply": "--critical" }[r.level];
  const icon = r.level === "does not comply" ? "✕" : "✓";
  const near = r.near_boundary
    ? `<p class="note">⚠ Close to a level line (within 3 points of 0 / 15 / 25 %). Confirm with a full simulation before relying on the level.</p>` : "";
  const big = p.floor_area > 20000 ? `<p class="note">⚠ Over 20,000 m²: outside the range the tool was checked on (needs an economizer).</p>` : "";
  const kw = (p.zone_peak_sum_w * p.floor_area) / 1000;
  return `<div class="tiles">
    <div class="tile"><div class="k">ECSBC 2024 level</div><div class="badge"><span class="dot" style="background:var(${status})"></span>${icon} ${esc(r.level)}</div>
      <div class="s">Savings about <b>${Math.round(r.pes)}%</b> vs the code baseline</div></div>
    <div class="tile"><div class="k">Energy use (MEPI)</div><div class="v">${f1(p.mepi, 0)}</div><div class="s">kWh/m² per year · baseline ${f1(r.baseline_mepi, 0)}</div></div>
    <div class="tile"><div class="k">Cooling load (heat to remove)</div><div class="v">${f1(p.cooling_load, 0)}</div><div class="s">kWh/m² per year</div></div>
    <div class="tile"><div class="k">AC size (sum of zone peaks)</div><div class="v">${f1(kw, 0)} kW</div><div class="s">${f1(p.zone_peak_sum_w, 0)} W/m² · ${f1(kw / 3.517, 0)} TR · tends ~5% high</div></div>
    <div class="tile"><div class="k">Total per year (whole building)</div><div class="v">${f1((p.mepi * p.floor_area) / 1000, 0)} MWh</div>
      <div class="s">energy use · cooling load ${f1((p.cooling_load * p.floor_area) / 1000, 0)} MWh</div></div>
    <div class="tile"><div class="k">Floor area</div><div class="v">${f1(p.floor_area, 0)}</div><div class="s">m² · ${p.pieces.length} zone pieces</div></div>
  </div>${near}${big}`;
}

function endUseChart(r) {
  const avg = {};
  for (const [k] of USES) avg[k] = r.baselines.reduce((a, b) => a + endUses(b)[k], 0) / 4;
  const rows = [["Your design", endUses(r.proposed)], ["ECSBC baseline (avg of 4)", avg]];
  const max = Math.max(...rows.map(([, e]) => Object.values(e).reduce((a, b) => a + b, 0)));
  const W = 1000, x0 = 180, sc = (W - x0 - 60) / max;
  const bars = rows.map(([name, e], i) => {
    let x = x0, y = 10 + i * 40, tot = 0;
    const segs = USES.map(([k, label, c]) => {
      const w = e[k] * sc; tot += e[k];
      const s = w > 2 ? `<rect x="${x}" y="${y}" width="${w - 2}" height="24" rx="3" fill="var(${c})"><title>${name} · ${label}: ${f1(e[k])} kWh/m²·yr</title></rect>` : "";
      x += w; return s;
    }).join("");
    return `<text x="0" y="${y + 16}" style="fill:var(--ink)">${name}</text>${segs}<text x="${x + 6}" y="${y + 16}">${f1(tot, 0)}</text>`;
  }).join("");
  const table = `<table><tr><th>kWh/m² per year</th>${USES.map(([, l]) => `<th>${l}</th>`).join("")}<th>Total</th></tr>${rows.map(([n, e]) =>
    `<tr><td>${n}</td>${USES.map(([k]) => `<td>${f1(e[k])}</td>`).join("")}<td>${f1(Object.values(e).reduce((a, b) => a + b, 0))}</td></tr>`).join("")}</table>`;
  return `<section><h2>Energy by end use</h2>
    <div class="legend">${USES.map(([, l, c]) => `<span><i class="sw" style="background:var(${c})"></i>${l}</span>`).join("")}</div>
    <svg viewBox="0 0 ${W} 90" width="100%" role="img" aria-label="Energy by end use, your design vs baseline">${bars}</svg>${table}</section>`;
}

function axisY(max, H, x0, x1, top, unit) {
  const step = niceStep(max / 4);
  let s = "";
  for (let v = 0; v <= max + 1e-9; v += step) {
    const y = top + H - (v / max) * H;
    s += `<line x1="${x0}" x2="${x1}" y1="${y}" y2="${y}" stroke="var(--grid)"/><text x="${x0 - 6}" y="${y + 4}" text-anchor="end">${f1(v, step < 1 ? 1 : 0)}</text>`;
  }
  return s + `<text x="${x0}" y="${top - 8}">${unit}</text>`;
}
function niceStep(x) { const p = 10 ** Math.floor(Math.log10(x)), m = x / p; return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 5 ? 5 : 10) * p; }

function monthlyChart(p) {
  const mo = monthly(p.profile), W = 420, H = 160, x0 = 40, top = 22, bw = (W - x0 - 10) / 12;
  const max = niceStep(Math.max(...mo) / 4) * 4;
  const bars = mo.map((v, m) => {
    const h = (v / max) * H, x = x0 + m * bw;
    return `<rect x="${x + 2}" y="${top + H - h}" width="${bw - 4}" height="${h}" rx="3" fill="var(--s1)"/>
      <rect class="hit" x="${x}" y="${top}" width="${bw}" height="${H}"><title>${MONTHS[m]}: ${f1(v)} kWh/m²</title></rect>
      <text x="${x + bw / 2}" y="${top + H + 14}" text-anchor="middle">${MONTHS[m][0]}</text>`;
  }).join("");
  return `<section><h2>Cooling load by month</h2><svg viewBox="0 0 ${W} ${H + 44}" width="100%" role="img" aria-label="Monthly cooling load">
    ${axisY(max, H, x0, W - 6, top, "kWh/m²")}${bars}<line x1="${x0}" x2="${W - 6}" y1="${top + H}" y2="${top + H}" stroke="var(--axis)"/></svg>
    <p class="muted">Hover a month for its value. Total ${f1(mo.reduce((a, b) => a + b, 0), 0)} kWh/m² per year.</p></section>`;
}

function dayChart(p) {
  const mo = monthly(p.profile);
  if (view.month === null) view.month = mo.indexOf(Math.max(...mo));
  const day = p.profile[view.month], W = 420, H = 160, x0 = 40, top = 22, dx = (W - x0 - 10) / 23;
  const max = niceStep(Math.max(...p.profile.flat(), 1) / 4) * 4;              // same scale for every month
  const pts = day.map((v, h) => `${x0 + h * dx},${top + H - (v / max) * H}`).join(" ");
  const hits = day.map((v, h) => `<rect class="hit" x="${x0 + h * dx - dx / 2}" y="${top}" width="${dx}" height="${H}"><title>${h}:00–${h + 1}:00 · ${f1(v)} W/m²</title></rect>`).join("");
  const ticks = [0, 6, 12, 18].map((h) => `<text x="${x0 + h * dx}" y="${top + H + 14}" text-anchor="middle">${h}:00</text>`).join("");
  const sel = `<select id="month" aria-label="Month">${MONTHS.map((m, i) => `<option value="${i}" ${i === view.month ? "selected" : ""}>${m}</option>`).join("")}</select>`;
  return `<section><div class="row"><h2 style="margin:0">Cooling over a typical day in</h2><span style="width:90px">${sel}</span></div>
    <svg viewBox="0 0 ${W} ${H + 44}" width="100%" role="img" aria-label="Typical-day cooling profile">
    ${axisY(max, H, x0, W - 6, top, "W/m²")}<polyline points="${pts}" fill="none" stroke="var(--s1)" stroke-width="2" stroke-linejoin="round"/>
    ${hits}${ticks}<line x1="${x0}" x2="${W - 6}" y1="${top + H}" y2="${top + H}" stroke="var(--axis)"/></svg>
    <p class="muted">Average day of the month, whole building. Peak hour ${f1(Math.max(...day), 0)} W/m² (yearly max ${f1(Math.max(...p.profile.flat()), 0)} W/m²).</p></section>`;
}

function planView(p) {
  const types = p.bz.floors.map(([t]) => t);
  if (!types.includes(view.floor)) view.floor = types.includes("middle") ? "middle" : types[0];
  const pcs = p.pieces.filter((x) => x.floor_type === view.floor);
  const all = p.pieces.map((x) => x.cooling), lo = Math.min(...all), hi = Math.max(...all), ramp = seq();
  const colour = (v) => ramp[Math.min(ramp.length - 1, Math.floor(((v - lo) / Math.max(hi - lo, 1e-9)) * ramp.length))];
  const pts = p.bz.rings.flat(), xs = pts.map((q) => q[0]), ys = pts.map((q) => q[1]);
  const pad = 8, minx = Math.min(...xs) - pad, maxy = Math.max(...ys) + pad, w = Math.max(...xs) + pad - minx, h = maxy - (Math.min(...ys) - pad);
  const path = (ring) => "M" + ring.map(([x, y]) => `${(x - minx).toFixed(2)},${(maxy - y).toFixed(2)}`).join("L") + "Z";
  const plan = p.bz.plan;
  const shapes = pcs.map((pc) => {
    const z = plan[pc.zone], d = z.kind === "core" ? path(z.polygon) + z.holes.map(path).join("") : path(z.polygon);
    const name = z.kind === "core" ? "Core" : `${z.ring ? "Court " : ""}${z.group} façade (faces ${Math.round(z.facing)}°)`;
    return `<path d="${d}" fill-rule="evenodd" fill="${colour(pc.cooling)}" stroke="var(--surface)" stroke-width="${w / 300}">
      <title>${name}: ${f1(pc.cooling, 0)} kWh/m²·yr cooling, peak ${f1(pc.peak, 0)} W/m², ${f1(pc.zone_area, 0)} m² per floor</title></path>`;
  }).join("");
  const outline = `<path d="${p.bz.rings.map(path).join("")}" fill="none" stroke="var(--ink-2)" stroke-width="${w / 250}"/>`;
  const sel = `<select id="floor" aria-label="Floor">${types.map((t) => `<option value="${t}" ${t === view.floor ? "selected" : ""}>${FLOOR_NAMES[t]}</option>`).join("")}</select>`;
  const key = `<div class="legend"><span>Cooling per m² of zone:</span>${ramp.map((c, i) => `<i class="sw" style="background:${c}" title="${f1(lo + ((hi - lo) * i) / ramp.length, 0)}–${f1(lo + ((hi - lo) * (i + 1)) / ramp.length, 0)}"></i>`).join("")}<span>${f1(lo, 0)} → ${f1(hi, 0)} kWh/m²·yr</span></div>`;
  const tot = pcs.reduce((a, x) => a + x.cooling * x.zone_area, 0);
  const rows = pcs.map((pc) => {
    const z = plan[pc.zone];
    return `<tr><td>${z.kind === "core" ? "Core" : `${z.ring ? "Court " : ""}${z.group} (${Math.round(z.facing)}°)`}</td><td>${f1(pc.zone_area, 0)}</td><td>${f1(pc.cooling, 0)}</td><td>${f1(pc.peak, 0)}</td><td>${f1((100 * pc.cooling * pc.zone_area) / tot, 0)}%</td></tr>`;
  }).join("");
  return `<section><div class="row"><h2 style="margin:0">Zones (5 m perimeter + core)</h2><span style="width:180px">${sel}</span></div>${key}
    <div class="two"><svg viewBox="0 0 ${w.toFixed(1)} ${h.toFixed(1)}" width="100%" style="max-height:340px" role="img" aria-label="Floor plan coloured by cooling per zone">
      ${shapes}${outline}<text x="${w - 4}" y="${12 * w / 300 + 2}" text-anchor="end" style="font-size:${12 * w / 300}px">↑ N</text></svg>
    <div><table><tr><th>Zone</th><th>m²/floor</th><th>kWh/m²·yr</th><th>Peak W/m²</th><th>Share</th></tr>${rows}</table>
    <p class="muted">Per zone on this floor type. Hover a zone on the plan for its numbers.</p></div></div></section>`;
}

function compare(r) {
  const now = summary(r);
  if (!pinned) return `<section><h2>Compare designs</h2><div class="row"><button id="pin">Keep this as design A</button>
    <span class="muted">Then change any input to see the difference against A.</span></div></section>`;
  const rows = Object.keys(now).map((k) => {
    const a = pinned[k], b = now[k], d = b - a;
    return `<tr><td>${k}</td><td>${f1(a)}</td><td>${f1(b)}</td><td>${d > 0 ? "+" : ""}${f1(d)}</td></tr>`;
  }).join("");
  return `<section><h2>Compare designs</h2><div class="row"><button id="pin">Keep this as the new A</button><button id="unpin">Clear A</button></div>
    <table><tr><th></th><th>Design A</th><th>Now</th><th>Change</th></tr>${rows}</table></section>`;
}

// ---------- run ----------
function render() {
  let r;
  try { r = compliance(readDesign(), M); } catch (e) { out.innerHTML = `<div class="error">${esc(e.message)}</div>`; return; }
  last = r;
  const p = r.proposed;
  out.innerHTML = tiles(r) + endUseChart(r) + `<div class="two">${monthlyChart(p)}${dayChart(p)}</div>` + planView(p) + compare(r) +
    `<p class="muted">Model accuracy vs full EnergyPlus (150 test offices): energy 1.3% typical, cooling load 1.3%, design ranking 99.8%, level 99% when not flagged near a line. Fans are the least accurate part (~8% per building). Weekends assumed closed; VRF/split rated COP 3.5 unless given.</p>`;
}

let timer = null;
form.addEventListener("input", (e) => {
  if (e.target.name === "template") sizeFields(e.target.value);
  clearTimeout(timer); timer = setTimeout(render, 120);
});
out.addEventListener("change", (e) => {
  if (e.target.id === "month") view.month = Number(e.target.value);
  if (e.target.id === "floor") view.floor = e.target.value;
  render();
});
out.addEventListener("click", (e) => {
  if (e.target.id === "pin") pinned = summary(last);
  if (e.target.id === "unpin") pinned = null;
  if (e.target.id === "pin" || e.target.id === "unpin") render();
});
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", render);

sizeFields(form.elements.template.value);
try {
  const [meta, bin] = await Promise.all([fetch("model.json").then((r) => r.json()), fetch("model.bin").then((r) => r.arrayBuffer())]);
  M = loadModel(meta, bin);
  render();
} catch (e) {
  out.innerHTML = `<div class="error">Could not load the model files. Open this page through a local web server (see README), not by double-clicking it. (${esc(e.message)})</div>`;
}
