// The fast method in the browser: a line-by-line port of office/o7_validate/fast.py and what it calls
// (o2 geometry, o3 schedules + baseline, o5 features, o6 networks + system layer). Checked against Python by test_js.mjs.
//   design -> zones -> pieces -> networks -> building cooling profile -> system layer -> MEPI; same for 4 baselines -> PES, level

const rad = (d) => (d * Math.PI) / 180;
const DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
const WEEKDAYS = 261, SATURDAYS = 52, SUNDAYS = 52;          // the simulated year starts on a Monday
export const LEVEL_BOUNDARIES = [0, 15, 25];
export const SYSTEMS = ["split", "vrf", "chiller_vav", "chiller_fcu"];

// ---------------- O2 geometry ----------------
function check(cond, msg) { if (!cond) throw new Error(msg); }

export const TEMPLATES = {
  rectangle: ({ L, W }) => {
    check(L >= 15 && L <= 120 && W >= 10 && W <= 60, "rectangle: L 15-120 m, W 10-60 m");
    return [[[0, 0], [L, 0], [L, W], [0, W]]];
  },
  L: ({ A1, A2, d }) => {
    check(A1 >= 20 && A1 <= 120 && A2 >= 20 && A2 <= 120 && d >= 10 && d <= 30, "L: arms 20-120 m, depth 10-30 m");
    check(A1 >= d + 10 && A2 >= d + 10, "L: each arm must stick out at least 10 m beyond the other wing");
    return [[[0, 0], [A1, 0], [A1, d], [d, d], [d, A2], [0, A2]]];
  },
  U: ({ L, arm, d }) => {
    check(L >= 30 && L <= 120 && arm >= 15 && arm <= 80 && d >= 10 && d <= 30, "U: base 30-120 m, arm 15-80 m, depth 10-30 m");
    check(L - 2 * d >= 6, "U: opening between the arms must be at least 6 m");
    check(arm >= d + 10, "U: arms must stick out at least 10 m beyond the base");
    return [[[0, 0], [L, 0], [L, arm], [L - d, arm], [L - d, d], [d, d], [d, arm], [0, arm]]];
  },
  courtyard: ({ L, W, d }) => {
    check(L >= 25 && L <= 120 && W >= 25 && W <= 120 && d >= 10 && d <= 30, "courtyard: L, W 25-120 m, ring depth 10-30 m");
    check(L - 2 * d >= 6 && W - 2 * d >= 6, "courtyard: open court must be at least 6 x 6 m");
    return [[[0, 0], [L, 0], [L, W], [0, W]], [[d, d], [d, W - d], [L - d, W - d], [L - d, d]]];
  },
  octagon: ({ D }) => {
    check(D >= 20 && D <= 80, "octagon: width across flats 20-80 m");
    const R = D / 2 / Math.cos(rad(22.5));
    return [Array.from({ length: 8 }, (_, k) => [R * Math.cos(rad(22.5 + 45 * k)), R * Math.sin(rad(22.5 + 45 * k))])];
  },
};

export function footprint(template, orientation, sizes) {
  const c = Math.cos(rad(orientation)), s = Math.sin(rad(orientation));
  return TEMPLATES[template](sizes).map((ring) => ring.map(([x, y]) => [x * c + y * s, -x * s + y * c]));
}

const area = (ring) => ring.reduce((a, [x1, y1], i) => { const [x2, y2] = ring[(i + 1) % ring.length]; return a + x1 * y2 - x2 * y1; }, 0) / 2;
const facing = (p, q) => ((Math.atan2(q[1] - p[1], -(q[0] - p[0])) * 180) / Math.PI + 360) % 360;
const group = (az) => "NESW"[Math.floor(((az + 45) % 360) / 90)];

function offsetRing(ring, d) {
  const n = ring.length;
  return ring.map((_, i) => {
    const lines = [[ring[(i - 1 + n) % n], ring[i]], [ring[i], ring[(i + 1) % n]]].map(([a, b]) => {
      const dx = b[0] - a[0], dy = b[1] - a[1], k = d / Math.hypot(dx, dy);
      return [[a[0] - dy * k, a[1] + dx * k], [dx, dy]];
    });
    const [[p, r], [q, s]] = lines;
    const den = r[0] * s[1] - r[1] * s[0];
    check(Math.abs(den) > 1e-9, "two consecutive walls are parallel");
    const t = ((q[0] - p[0]) * s[1] - (q[1] - p[1]) * s[0]) / den;
    return [p[0] + t * r[0], p[1] + t * r[1]];
  });
}

function simple(ring) {
  const orient = (p, q, r) => (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]);
  const crosses = (a, b, c, d) => orient(a, b, c) * orient(a, b, d) < -1e-7 && orient(c, d, a) * orient(c, d, b) < -1e-7;
  const n = ring.length, e = ring.map((p, i) => [p, ring[(i + 1) % n]]);
  for (let i = 0; i < n; i++) for (let j = i + 2; j < n; j++) if (!(i === 0 && j === n - 1) && crosses(...e[i], ...e[j])) return false;
  return true;
}

export function zonePlan(rings, depth = 5.0) {
  const zones = [], cores = [];
  rings.forEach((ring, ri) => {
    const inner = offsetRing(ring, depth), n = ring.length;
    cores.push(inner);
    for (let i = 0; i < n; i++) {
      const j = (i + 1) % n, poly = [ring[i], ring[j], inner[j], inner[i]];
      check(area(poly) > 0 && simple(poly), `wall ${i} of ring ${ri}: perimeter zone folds over; a wing is too narrow`);
      const az = Math.round(facing(ring[i], ring[j]) * 1000) / 1000;
      zones.push({ kind: "perimeter", ring: ri, wall: i, facing: az, group: group(az),
                   wall_length: Math.hypot(ring[j][0] - ring[i][0], ring[j][1] - ring[i][1]), area: area(poly), polygon: poly });
    }
  });
  rings.forEach((ring, i) => check(simple(cores[i]) && area(cores[i]) * area(ring) >= -1e-6,
    "the 5 m perimeter strips overlap: a wing is narrower than 10 m"));
  zones.push({ kind: "core", area: cores.reduce((a, r) => a + area(r), 0), polygon: cores[0], holes: cores.slice(1) });
  return zones;
}

export function floorTypes(n) {
  check(n >= 1 && n <= 15, "floors 1-15");
  if (n === 1) return [["single", 1]];
  return [["ground", 1], ...(n > 2 ? [["middle", n - 2]] : []), ["top", 1]];
}

export function buildingZones(d) {
  const rings = footprint(d.template, d.orientation, d.sizes);
  return { rings, footprint_area: rings.reduce((a, r) => a + area(r), 0), plan: zonePlan(rings), floors: floorTypes(d.floors) };
}

// ---------------- O3 schedules, code efficiency, baseline ----------------
export function officeSchedules(start = 9, end = 18, last = null) {
  const e = last === null ? end : Math.min(end, last);
  const out = { occupancy: [], lighting: [], equipment: [], hvac: [] };
  for (let h = 0; h < 24; h++) {
    const arrive = h === start - 1, occ = start <= h && h < e, lunch = h === 13 && start <= 13 && 13 < e;
    const lastfull = h === e - 1, leave = h === e, after = h === e + 1;
    out.occupancy.push(arrive ? 0.2 : lunch ? 0.5 : occ ? 0.95 : leave ? 0.3 : 0);
    out.lighting.push(arrive ? 0.9 : lunch ? 0.5 : lastfull ? 0.95 : occ ? 0.9 : leave ? 0.5 : after ? 0.3 : 0.1);
    out.equipment.push(arrive || after ? 0.1 : lunch ? 0.8 : occ ? 0.9 : leave ? 0.5 : 0);
    out.hvac.push(start - 2 <= h && h < e + 2 ? 1 : 0);
  }
  return out;
}

function designSchedules(d) {
  const wk = officeSchedules(d.start, d.end);
  const sat = d.days === 6 ? wk : d.days === 5.5 ? officeSchedules(d.start, d.end, 13) : null;
  return Object.fromEntries(Object.keys(wk).map((k) => [k, [wk[k], sat ? sat[k] : null]]));
}

const sum = (a) => a.reduce((x, y) => x + y, 0);

function scheduleKwhPerM2(d, key, w) {
  const [wk, sat] = designSchedules(d)[key], night = wk[0];
  return (w * (sum(wk) * WEEKDAYS + (sat ? sum(sat) : night * 24) * SATURDAYS + night * 24 * SUNDAYS)) / 1000;
}

function acHoursPerYear(d) {
  const [wk, sat] = designSchedules(d).hvac;
  return (sum(wk) * 5 + (sat ? sum(sat) : 0)) * (365 / 7);
}

export function codeCop(system, kw) {
  if (system === "chiller_vav") return kw < 260 ? 4.7 : kw < 530 ? 4.9 : kw < 1050 ? 5.4 : kw < 1580 ? 5.8 : 6.3;
  if (system === "chiller_fcu") return kw < 260 ? 2.8 : 3.0;
  return 3.5;                          // [ASSUMPTION] VRF / split rated COP, as in O3
}

export function baselineDesigns(d) {
  const bz = buildingZones(d), A = bz.footprint_area * d.floors;
  const g = { N: 0, E: 0, S: 0, W: 0 };
  for (const z of bz.plan) if (z.kind === "perimeter") g[z.group] += z.wall_length * d.floor_height * d.floors;
  const totalWwr = sum(Object.keys(g).map((k) => d.wwr[k] * g[k])) / sum(Object.values(g));
  const scale = totalWwr > 0 ? Math.min(1, 0.4 / totalWwr) : 1;
  const b = { ...d, wwr: Object.fromEntries(Object.entries(d.wwr).map(([k, v]) => [k, v * scale])),
    glass_u: 3.0, glass_shgc: 0.25, overhang: 0, fins: 0, wall_u: A < 10000 ? 0.63 : 0.55, roof_u: 0.26, roof_reflectance: 0.7,
    lpd: 9.5, system: A <= 12500 ? "vrf" : "chiller_vav", cop: null, self_shading: false };
  return [0, 90, 180, 270].map((rot) => ({ ...b, orientation: (d.orientation + rot) % 360, label: `baseline_${rot}`, baseline: true }));
}

// ---------------- O5 features, O6 networks ----------------
function features(p) {
  const peri = p.kind === "perimeter", az = rad(p.facing), H = p.floor_height;
  const wpf = peri ? H / p.depth : 0, gpf = p.wwr * wpf;
  return {
    core: peri ? 0 : 1, sin_facing: peri ? Math.sin(az) : 0, cos_facing: peri ? Math.cos(az) : 0,
    wall_per_floor: wpf, glass_per_floor: gpf, wwr: peri ? p.wwr : 0,
    glass_u: peri ? p.glass_u : 0, glass_shgc: peri ? p.glass_shgc : 0,
    solar_aperture: gpf * p.glass_shgc, glass_ua: gpf * p.glass_u,
    overhang_ratio: peri ? p.overhang / (p.wwr * H) : 0, fins: peri ? p.fins : 0,
    wall_ua: (1 - p.wwr) * wpf * p.wall_u, wall_absorptance: peri ? p.wall_absorptance : 0,
    ground: +(p.floor === "ground" || p.floor === "single"), roof: +(p.floor === "top" || p.floor === "single"),
    roof_u: p.roof_u, roof_reflectance: p.roof_reflectance, ach: peri ? p.ach : 0, floor_height: H,
    lpd: p.lpd, epd: p.epd, people_w: 120 / p.m2_per_person, oa_factor: p.oa_factor,
    setpoint: p.setpoint, start: p.start, end: p.end, days: p.days, hours_week: (p.end - p.start) * p.days,
    mass_light: +(p.wall_mass === "light"), mass_medium: +(p.wall_mass === "medium"), mass_heavy: +(p.wall_mass === "heavy"),
  };
}

export function loadModel(meta, buffer) {
  const all = new Float32Array(buffer);
  const arr = (r) => all.subarray(r.offset, r.offset + r.shape.reduce((a, b) => a * b, 1));
  const nets = (list) => list.map((n) => ({ ...n, layers: n.layers.map((l) => ({ W: arr(l.W), b: arr(l.b), nin: l.W.shape[0], nout: l.W.shape[1] })) }));
  return { features: meta.features, totals: nets(meta.totals), shape: nets(meta.shape), sys: meta.system_layer, tOut: meta.t_out };
}

function runNet(net, x) {
  let h = x.map((v, i) => (v - net.x_mean[i]) / net.x_scale[i]);
  net.layers.forEach((l, li) => {
    const o = Float64Array.from(l.b);
    for (let i = 0; i < l.nin; i++) { const hi = h[i]; if (hi === 0) continue; const row = i * l.nout; for (let j = 0; j < l.nout; j++) o[j] += hi * l.W[row + j]; }
    if (li < net.layers.length - 1) for (let j = 0; j < o.length; j++) o[j] = Math.max(0, o[j]);   // relu; identity on the output
    h = o;
  });
  return Array.from(h, (v, j) => { const y = v * net.y_scale[j] + net.y_mean[j]; return net.log ? Math.expm1(y) : y; });
}

const ensemble = (nets, x) => { const outs = nets.map((n) => runNet(n, x)); return outs[0].map((_, j) => sum(outs.map((o) => o[j])) / outs.length); };

// ---------------- the fast method (o7_validate/fast.py) ----------------
export function piecesOf(d) {
  const bz = buildingZones(d), plan = bz.plan, core = plan[plan.length - 1];
  const pieces = [];
  for (const [ftype, mult] of bz.floors) {
    const zs = [...plan.filter((z) => z.kind === "perimeter"), ...(core.area > 1e-3 ? [core] : [])];
    zs.forEach((z, zi) => {
      const peri = z.kind === "perimeter";
      pieces.push({ zone: zi, floor_type: ftype, mult, zone_area: z.area, area: z.area * mult, group: peri ? z.group : "core",
        p: { kind: z.kind, floor: ftype, facing: peri ? z.facing : 0, depth: peri ? Math.min(5, Math.max(2.5, z.area / z.wall_length)) : 5,
          floor_height: d.floor_height, wwr: peri ? d.wwr[z.group] : 0, glass_u: d.glass_u, glass_shgc: d.glass_shgc,
          overhang: d.overhang, fins: d.fins, wall_u: d.wall_u, wall_mass: d.wall_mass, wall_absorptance: d.wall_absorptance,
          roof_u: d.roof_u, roof_reflectance: d.roof_reflectance, ach: d.ach, lpd: d.lpd, epd: d.epd, m2_per_person: d.m2_per_person,
          oa_factor: d.oa_per_person / 2.5, setpoint: d.setpoint, start: d.start, end: d.end, days: d.days } });
    });
  }
  return { bz, pieces, A: bz.footprint_area * d.floors };
}

export function coolingPicture(d, M) {
  const { bz, pieces, A } = piecesOf(d);
  const profile = Array.from({ length: 12 }, () => new Array(24).fill(0));
  let cooling = 0, zonePeaks = 0;
  for (const pc of pieces) {
    const f = features(pc.p), x = M.features.map((k) => f[k]);
    const tot = ensemble(M.totals, x), shp = ensemble(M.shape, x).map((v) => Math.max(0, v));
    const w = pc.area / A, monthly = tot.slice(2).map((v) => Math.max(0, v));
    pc.cooling = tot[0]; pc.peak = Math.max(0, tot[1]); pc.monthly = monthly;     // per m2 of this zone
    for (let m = 0; m < 12; m++) {
      const day = shp.slice(m * 24, m * 24 + 24), s = Math.max(sum(day), 1e-9);
      for (let h = 0; h < 24; h++) profile[m][h] += (day[h] / s) * ((monthly[m] * 1000) / DAYS[m]) * w;
    }
    cooling += tot[0] * w; zonePeaks += pc.peak * w;
  }
  return { profile, cooling, zone_peaks: zonePeaks, A, pieces, bz };
}

export function evaluate(d, M) {
  const c = coolingPicture(d, M), p = c.profile;
  const cop = d.cop || codeCop(d.system, 0.12 * c.A);
  let cool = 0, hot = 0;
  for (let m = 0; m < 12; m++) for (let h = 0; h < 24; h++) { cool += p[m][h] * DAYS[m]; hot += p[m][h] * Math.max(M.tOut[m][h] - 24, 0) * DAYS[m]; }
  cool /= 1000; hot /= 1000;
  const fan = (c.zone_peaks * acHoursPerYear(d)) / 1000, warm = cool * (d.setpoint - 24);
  const k = M.sys[d.system], comp = k.compressor;
  const hvac = { compressor: (comp[0] * cool + comp[1] * hot + (comp.length > 2 ? comp[2] * warm : 0)) / cop,
                 fans: k.fans[0] * fan + k.fans[1] * cool, pumps: k.pumps[0] * fan + k.pumps[1] * cool };
  const lighting = scheduleKwhPerM2(d, "lighting", d.lpd), equipment = scheduleKwhPerM2(d, "equipment", d.epd);
  return { mepi: sum(Object.values(hvac)) + lighting + equipment, floor_area: c.A, cooling_load: c.cooling,
           zone_peak_sum_w: c.zone_peaks, profile: p, hvac, lighting, equipment, cop, pieces: c.pieces, bz: c.bz };
}

export function compliance(d, M) {
  const prop = evaluate(d, M), bases = baselineDesigns(d).map((b) => evaluate(b, M));
  const base = sum(bases.map((b) => b.mepi)) / 4, pes = (100 * (base - prop.mepi)) / base;
  const level = pes >= 25 ? "Super ECSBC" : pes >= 15 ? "ECSBC+" : prop.mepi <= base ? "ECSBC" : "does not comply";
  const near = Math.min(...LEVEL_BOUNDARIES.map((t) => Math.abs(pes - t))) < 3;
  return { proposed: prop, baseline_mepi: base, baselines: bases, pes, level, near_boundary: near };
}
