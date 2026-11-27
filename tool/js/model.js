// The trained surrogate in the browser: features (port of surrogate/features.py) + neural-network ensemble.
// Works in browsers and in Node (dev/check.mjs compares it with Python on reference cases).

const FACADES = [['end_a', 180, 'short'], ['side_a', 90, 'long'], ['end_b', 0, 'short'], ['side_b', 270, 'long']];
const DIRS = [['N', 0], ['E', 90], ['S', 180], ['W', 270]];
const CODES = { shading: ['none', 'overhang', 'louvres'], cooling: ['ac', 'mixed', 'nv'], ac_hours: ['nights', 'nights_afternoons', 'all_day'] };
const rad = d => d * Math.PI / 180;
const round = (v, n) => parseFloat(v.toFixed(n));  // exact decimal rounding, like Python's round()

// Facades with compass bearing, window ratio and window area: same rules as sim/make_idf.py geometry()
export function geometry(x, C) {
  const g = C.geometry, fp = x.area / x.floors, length = Math.sqrt(fp * x.aspect), width = fp / length;
  const H = g.floor_to_floor_m * x.floors;
  const facades = FACADES.map(([name, local, kind]) => {
    const az = (local + x.orientation) % 360, len = kind === 'long' ? length : width;
    const d = DIRS.map(([k, a]) => [Math.min(Math.abs(az - a), 360 - Math.abs(az - a)), k])
      .sort((p, q) => p[0] - q[0] || (p[1] < q[1] ? -1 : 1));
    let k = d[0][1];
    if (d[1][0] - d[0][0] < 1e-6) {  // exactly between two directions: long walls take N/S
      const nsFirst = (kind === 'long') === (g.wwr_tie_break === 'long');
      if ('NS'.includes(k) !== nsFirst) k = d[1][1];
    }
    const wwr = x['wwr_' + k.toLowerCase()];
    const count = Math.max(1, Math.ceil(len / g.window_spacing_m - 1e-9));
    const w = round(wwr * len * g.floor_to_floor_m / g.window_height_m / count, 4);
    const windowArea = round(x.floors * count * w * g.window_height_m, 3);
    return { name, az, len, height: H, wwr, dir: k, windowArea };
  });
  return { fp, length, width, H, facades };
}

export function features(x, C) {
  const g = geometry(x, C), area = x.area;
  const f = {};
  for (const k of Object.keys(C.inputs)) f[k] = CODES[k] ? CODES[k].indexOf(x[k]) : x[k];
  f.chajja_depth = x.shading === 'overhang' ? x.chajja_depth : 0;
  f.setpoint = x.cooling === 'ac' ? x.setpoint : x.cooling === 'mixed' ? C.mixed_setpoint : NaN;
  f.ac_hours = x.cooling !== 'nv' ? CODES.ac_hours.indexOf(x.ac_hours) : NaN;
  const win = g.facades.reduce((s, fa) => s + fa.windowArea, 0);
  const opaque = g.facades.reduce((s, fa) => s + fa.len * fa.height, 0) - win;
  Object.assign(f, {
    footprint: g.fp, length: g.length, width: g.width, height: g.H,
    envelope_per_m2: (opaque + win + g.fp) / area,
    ua_wall_per_m2: x.wall_u * opaque / area, ua_glass_per_m2: x.glass_u * win / area,
    ua_roof_per_m2: x.roof_u * g.fp / area, ua_air_per_m2: 0.33 * x.ach * g.fp * g.H / area,
    glass_per_m2: win / area, people_per_100m2: 100 * x.occupants / area,
  });
  for (const [d, a] of [['n', 0], ['e', 90], ['s', 180], ['w', 270]])
    f[`solar_glass_${d}_per_m2`] = g.facades.reduce((s, fa) => s + fa.windowArea * x.glass_shgc * Math.max(0, Math.cos(rad(fa.az - a))), 0) / area;
  for (const fa of g.facades) { f[`${fa.name}_az_sin`] = Math.sin(rad(fa.az)); f[`${fa.name}_az_cos`] = Math.cos(rad(fa.az)); }
  return f;
}

// Loaded model: { meta, nets: [[{W: Float32Array, rows, cols, b: Float32Array}, ...], ...] }
export function parseModel(meta, buffer) {
  const all = new Float32Array(buffer);
  let o = 0;
  const nets = meta.layers.map(layers => layers.map(([rows, cols]) => {
    const W = all.subarray(o, o + rows * cols); o += rows * cols;
    const b = all.subarray(o, o + cols); o += cols;
    return { W, b, rows, cols };
  }));
  if (o !== all.length) throw new Error(`model weights: expected ${o} numbers, file has ${all.length}`);
  return { meta, nets };
}

export async function loadModel(base = 'model/') {
  const [meta, buf, C] = await Promise.all([
    fetch(base + 'blr_surrogate.json').then(r => r.json()),
    fetch(base + 'blr_surrogate.bin').then(r => r.arrayBuffer()),
    fetch(base + 'constants.json').then(r => r.json()),
  ]);
  return { model: parseModel(meta, buf), C };
}

function forward(net, input) {
  let a = input;
  net.forEach((L, li) => {
    const out = new Float64Array(L.cols);
    for (let j = 0; j < L.cols; j++) out[j] = L.b[j];
    for (let i = 0; i < L.rows; i++) {
      const v = a[i];
      if (v === 0) continue;
      const row = i * L.cols;
      for (let j = 0; j < L.cols; j++) out[j] += v * L.W[row + j];
    }
    if (li < net.length - 1) for (let j = 0; j < L.cols; j++) if (out[j] < 0) out[j] = 0;  // relu
    a = out;
  });
  return a;
}

// Predict every target for one building. Returns { value: {target: number}, spread: {target}, uncertain: {target: bool} }
export function predict(model, x, C) {
  const m = model.meta, f = features(x, C);
  const input = m.numeric.map((k, i) => ((Number.isNaN(f[k]) || f[k] == null ? m.fill[k] : f[k]) - m.x_mean[i]) / m.x_std[i]);
  for (const [c, vals] of Object.entries(m.onehot)) for (const v of vals) input.push(f[c] === v ? 1 : 0);
  const outs = model.nets.map(net => Array.from(forward(net, input), (z, j) => z * m.y_std[j] + m.y_mean[j]));
  const value = {}, spread = {}, uncertain = {};
  m.targets.forEach((t, j) => {
    const vs = outs.map(o => o[j]), mean = vs.reduce((s, v) => s + v, 0) / vs.length;
    spread[t] = Math.sqrt(vs.reduce((s, v) => s + (v - mean) ** 2, 0) / vs.length);
    value[t] = m.log_targets.includes(t) ? Math.expm1(mean) : mean;
    uncertain[t] = spread[t] > (m.uncertain_spread?.[t] ?? Infinity);
  });
  return { value, spread, uncertain, features: f };
}

// Why a building is outside what the model was trained on (port of surrogate/sample.py problems())
export function problems(x, C) {
  const bad = [], I = C.inputs, R = C.rules;
  for (const [k, v] of Object.entries(I)) {
    if (v.choices && !v.choices.includes(x[k])) bad.push(`${k}: not one of ${v.choices.join(', ')}`);
    if (v.range && !(x[k] >= v.range[0] - 1e-9 && x[k] <= v.range[1] + 1e-9)) bad.push(`${k} outside ${v.range[0]}–${v.range[1]}`);
  }
  const fp = x.area / x.floors;
  if (fp < R.footprint_m2[0] || fp > R.footprint_m2[1]) bad.push(`footprint ${Math.round(fp)} m² per floor is outside ${R.footprint_m2[0]}–${R.footprint_m2[1]} m²`);
  const ppl = x.area / x.occupants;
  if (ppl < R.m2_per_person[0] || ppl > R.m2_per_person[1]) bad.push(`${Math.round(ppl)} m² per person is outside ${R.m2_per_person[0]}–${R.m2_per_person[1]} m²`);
  const cap = R.shgc_max.find(([u]) => x.glass_u < u)[1];
  if (x.glass_shgc > cap + 1e-9) bad.push(`glass with U ${x.glass_u} cannot have SHGC above ${cap}`);
  if (x.wall_heat_capacity < R.light_wall_c && x.wall_u > R.light_wall_max_u + 1e-9) bad.push(`light walls (under ${R.light_wall_c} kJ/m²K) need U ≤ ${R.light_wall_max_u}`);
  return bad;
}
