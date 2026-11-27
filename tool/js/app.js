// Design check: inputs -> surrogate -> results, recalculated on every change.
import { loadModel, predict, problems, geometry } from './model.js';
import { evaluate } from './economics.js';

const $ = id => document.getElementById(id);
const fmt = (v, d = 0) => v.toLocaleString('en-IN', { maximumFractionDigits: d, minimumFractionDigits: d });
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const COMPASS = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];
const compass = az => COMPASS[Math.floor(((az % 360) + 22.5) / 45) % 8];

const LABELS = {
  floors: { 1: '1 (ground only)', 2: '2 (G+1)', 3: '3 (G+2)', 4: '4 (G+3)' },
  shading: { none: 'None', overhang: 'Chajja (overhang)', louvres: 'Louvres' },
  cooling: { ac: 'Air-conditioned', mixed: 'Mixed-mode: fans first, AC above 28 °C', nv: 'Fans + open windows, no AC' },
  ac_hours: { nights: 'Nights (10 pm – 7 am)', nights_afternoons: 'Nights + afternoons (1 – 5 pm)', all_day: 'All day' },
};
// [key, label, unit, step, display scale, hint, show-when]
const GROUPS = [
  ['Shape', [
    ['area', 'Total floor area', 'm²', 1], ['floors', 'Floors'], ['aspect', 'Length ÷ width', '', 0.05, 1, 'long side divided by short side'],
    ['orientation', 'Long axis bearing', '°', 1, 1, '0° = long walls face east and west; 90° = they face north and south'],
  ]],
  ['Windows', [
    ['wwr_n', 'North-facing glass', '% of wall', 1, 100], ['wwr_s', 'South-facing glass', '% of wall', 1, 100],
    ['wwr_e', 'East-facing glass', '% of wall', 1, 100], ['wwr_w', 'West-facing glass', '% of wall', 1, 100],
    ['@glass', 'Glass type'], ['glass_u', 'Glass U-value', 'W/m²K', 0.1], ['glass_shgc', 'Glass SHGC', '', 0.01, 1, 'share of the sun’s heat the glass lets in'],
    ['shading', 'Shading over windows'], ['chajja_depth', 'Chajja depth', 'm', 0.05, 1, '', x => x.shading === 'overhang'],
    ['openable', 'Glass that opens', '%', 1, 100, 'sliding windows ≈ 50 %, casements up to 80 %'],
  ]],
  ['Walls and roof', [
    ['@walls', 'Wall material'], ['wall_u', 'Wall U-value', 'W/m²K', 0.05], ['wall_heat_capacity', 'Wall heat capacity', 'kJ/m²K', 5, 1, 'thermal mass: AAC ≈ 140, brick ≈ 390, rammed earth ≈ 520'],
    ['wall_abs', 'Wall colour (sun absorbed)', '', 0.01, 1, 'white ≈ 0.3, light paint ≈ 0.4, exposed brick ≈ 0.7'],
    ['@roofs', 'Roof build-up'], ['roof_u', 'Roof U-value', 'W/m²K', 0.05], ['roof_abs', 'Roof colour (sun absorbed)', '', 0.01, 1, 'white coat ≈ 0.25, grey screed ≈ 0.7'],
  ]],
  ['Cooling and air', [
    ['cooling', 'How the home is cooled'], ['setpoint', 'AC set to', '°C', 0.5, 1, '', x => x.cooling === 'ac'],
    ['ac_hours', 'AC used', '', null, 1, '', x => x.cooling !== 'nv'], ['@ac', 'AC efficiency', '', null, 1, '', x => x.cooling !== 'nv'],
    ['ach', 'Air leakage', 'air changes/h', 0.05, 1, 'new tight house ≈ 0.4, typical ≈ 0.8, old and leaky ≈ 1.3'],
  ]],
  ['People', [['occupants', 'People living here'], ['lighting_w_m2', 'Lighting power', 'W/m²', 0.1, 1, 'LED ≈ 2.5, tube lights ≈ 5']]],
  ['Rooftop solar', [['@pv', 'Solar panels', 'kWp', 0.1]]],
];
const PICKERS = { '@glass': ['glass', ['glass_u', 'glass_shgc']], '@walls': ['walls', ['wall_u', 'wall_heat_capacity', 'wall_abs']],
                  '@roofs': ['roofs', ['roof_u', 'roof_abs']] };

let model, C, x, opts = { ac: '3star', pvKwp: 0 }, base = null;

function control(key, label, unit = '', step, scale = 1, hint = '') {
  const id = 'in_' + key.replace('@', '_');
  const spec = C.inputs[key];
  let inner;
  if (PICKERS[key]) {
    const [list] = PICKERS[key];
    inner = `<select id="${id}"><option value="">Custom values</option>${C[list].map((p, i) => `<option value="${i}">${p.label}</option>`).join('')}</select>`;
  } else if (key === '@ac') {
    inner = `<select id="${id}">${Object.entries(C.ac_efficiency).map(([k, v]) => `<option value="${k}">${v.label} (COP ${v.cop})</option>`).join('')}</select>`;
  } else if (key === '@pv') {
    inner = `<input type="number" id="${id}_n" step="0.1" min="0" aria-label="${label} in kWp"><input type="range" id="${id}" step="0.1" min="0" aria-label="${label}">
             <button type="button" id="nz" class="mut" style="grid-column:1/-1;justify-self:start;background:none;border:1px solid var(--line);border-radius:99px;padding:4px 12px">Size for net zero</button>`;
  } else if (spec.choices) {
    inner = `<select id="${id}">${spec.choices.map(c => `<option value="${c}">${LABELS[key]?.[c] ?? c}</option>`).join('')}</select>`;
  } else {
    const [lo, hi] = spec.range.map(v => v * scale);
    inner = `<input type="number" id="${id}_n" step="${step}" min="${lo}" max="${hi}" aria-label="${label}${unit ? ' in ' + unit : ''}">
             <input type="range" id="${id}" step="${step}" min="${lo}" max="${hi}" aria-label="${label}">`;
  }
  return `<div class="f${PICKERS[key] ? ' pick' : ''}" data-key="${key}"><label for="${id}">${label}${unit ? ` <span class="mut">(${unit})</span>` : ''}</label>${inner}${hint ? `<span class="hint">${hint}</span>` : ''}</div>`;
}

function buildForm() {
  $('inputs').innerHTML = GROUPS.map(([g, fields]) => `<fieldset><legend>${g}</legend>${fields.map(f => control(...f)).join('')}</fieldset>`).join('');
  for (const [, fields] of GROUPS) for (const [key, , , , scale = 1] of fields) {
    const id = 'in_' + key.replace('@', '_'), el = $(id), num = $(id + '_n');
    const set = raw => {
      if (PICKERS[key]) { if (raw !== '') Object.assign(x, pickerValues(key, +raw)); }
      else if (key === '@ac') opts.ac = raw;
      else if (key === '@pv') opts.pvKwp = +raw;
      else if (C.inputs[key].choices) x[key] = typeof C.inputs[key].choices[0] === 'number' ? +raw : raw;
      else x[key] = +raw / scale;
      update();
    };
    el.addEventListener('input', () => set(el.value));
    num?.addEventListener('change', () => set(num.value));
  }
  $('nz').addEventListener('click', () => { opts.pvKwp = Math.ceil(lastR.kwpNetZero * 10) / 10; update(); });
}

function pickerValues(key, i) {
  const [list, keys] = PICKERS[key], p = C[list][i];
  return Object.fromEntries(keys.map(k => [k, p[k]]));
}

function syncForm(r) {
  for (const [, fields] of GROUPS) for (const [key, , , step, scale = 1, , show] of fields) {
    const id = 'in_' + key.replace('@', '_'), el = $(id), num = $(id + '_n');
    const dec = step ? (String(step).split('.')[1]?.length ?? 0) : 0;
    el.closest('.f').hidden = show ? !show(x) : false;
    if (PICKERS[key]) {
      const [list, keys] = PICKERS[key];
      const i = C[list].findIndex(p => keys.every(k => Math.abs(p[k] - x[k]) < 1e-6));
      el.value = i >= 0 ? String(i) : '';
    } else if (key === '@ac') el.value = opts.ac;
    else if (key === '@pv') {
      el.max = num.max = r.kwpMax.toFixed(1);
      el.value = num.value = Math.min(opts.pvKwp, r.kwpMax).toFixed(1);
    } else {
      const v = C.inputs[key].choices ? x[key] : +(x[key] * scale).toFixed(dec);
      if (document.activeElement !== num) { el.value = v; if (num) num.value = v; }
    }
  }
}

let lastR;
function update() {
  const p = predict(model, x, C), r = evaluate(x, p, C, opts);
  lastR = r;
  syncForm(r);
  const bad = problems(x, C);
  $('warn').hidden = !bad.length;
  $('warn').innerHTML = bad.length ? `<b>Outside what the model was trained on, so results are less reliable:</b> ${bad.join('; ')}.` : '';
  renderTiles(r, p);
  renderMonthly(r);
  renderGains(r);
}

function delta(now, was, better, unit, d = 0) {
  if (!base || was == null) return '';
  const diff = now - was;
  if (Math.abs(diff) < 10 ** -d / 2) return `<span class="d">same as baseline</span>`;
  const good = better === 'lower' ? diff < 0 : diff > 0;
  return `<span class="d ${good ? 'better' : 'worse'}">${diff > 0 ? '+' : '−'}${fmt(Math.abs(diff), d)}${unit} vs baseline</span>`;
}

function renderTiles(r, p) {
  const b = base;
  const unsure = t => p.uncertain[t] ? '<span class="chipc">less certain</span>' : '';
  const tiles = [
    ['Electricity per year', fmt(r.useYear), 'kWh', `${fmt(r.eui)} kWh/m²·yr · AC ${fmt(r.acYear)} kWh`, delta(r.useYear, b?.useYear, 'lower', ' kWh'), r.hasAC ? unsure('cooling_year') : ''],
    ['Comfortable hours', fmt(r.comfort), '%', `of time at home, Indian adaptive comfort (IMAC); too hot ${fmt(r.tooHot)} %`, delta(r.comfort, b?.comfort, 'higher', ' pts'), unsure('comfort_pct')],
    r.hasAC ? ['AC size', fmt(r.tons, 1), 'ton', `peak cooling ${fmt(r.peakKw, 1)} kW`, delta(r.tons, b?.tons, 'lower', ' ton', 1), unsure('peak_w_m2')]
            : ['AC size', 'none', '', 'no air-conditioning', '', ''],
    ['Hottest indoor', fmt(r.maxIndoor, 1), '°C', 'hottest hour of the year', delta(r.maxIndoor, b?.maxIndoor, 'lower', ' °C', 1), unsure('max_indoor_c')],
    ['Electricity bill', '₹' + fmt(r.bill), '/yr', r.kwp > 0 ? `with ${fmt(r.kwp, 1)} kWp solar (₹${fmt(r.billNoSolar)} without)` : `at ₹${C.tariff_rs_per_kwh}/kWh, no solar`, delta(r.bill, b?.bill, 'lower', ' ₹'), ''],
    ['Solar for net zero', fmt(r.kwpNetZero, 1), 'kWp', r.netZeroFits ? `fits on the roof (up to ${fmt(r.kwpMax, 1)} kWp)` : `more than the roof holds (${fmt(r.kwpMax, 1)} kWp)`, delta(r.kwpNetZero, b?.kwpNetZero, 'lower', ' kWp', 1), ''],
  ];
  $('mini').innerHTML = `<span><b>${fmt(r.useYear)}</b> kWh/yr</span><span><b>${fmt(r.comfort)}%</b> comfortable</span>`
    + (r.hasAC ? `<span><b>${fmt(r.tons, 1)}</b> ton AC</span>` : `<span><b>${fmt(r.maxIndoor, 1)}°C</b> hottest</span>`);
  $('tiles').innerHTML = tiles.map(([k, v, u, s, d, c]) => `<div class="tile"><span class="k">${k}</span><span class="v">${v} <span class="u">${u}</span></span><span class="s">${s}</span>${d}${c}</div>`).join('');
}

const SERIES = [['ac', 'AC', 'var(--sky)'], ['fans', 'Fans', 'var(--ok)'], ['heating', 'Heating', 'var(--lat)'], ['lighting', 'Lighting', 'var(--sol)'], ['plugs', 'Appliances', 'var(--grey)']];
function renderMonthly(r) {
  const svg = $('monthly'), W = svg.clientWidth || 600, H = svg.clientHeight || 220;
  const ml = 48, mr = 8, mt = 12, mb = 24, iw = W - ml - mr, ih = H - mt - mb, bw = iw / 12;
  const totals = r.monthly.use, baseT = base?.monthly.use ?? [];
  const mx = Math.max(...totals, ...baseT, ...r.monthly.pv) * 1.1 || 1;
  const step = [50, 100, 200, 500, 1000, 2000, 5000].find(s => mx / s <= 6) || 10000;
  const y = v => mt + ih - v / mx * ih;
  let o = '';
  for (let v = 0; v <= mx; v += step) o += `<line x1="${ml}" x2="${W - mr}" y1="${y(v)}" y2="${y(v)}" stroke="var(--line)"/><text x="${ml - 6}" y="${y(v) + 4}" text-anchor="end">${v >= 1000 ? v / 1000 + 'k' : v}</text>`;
  for (let i = 0; i < 12; i++) {
    let yy = y(0);
    const x0 = ml + i * bw + bw * .18, w = bw * .64;
    for (const [k, name, col] of SERIES) {
      const h = r.monthly[k][i] / mx * ih;
      if (h > 0.2) { yy -= h; o += `<rect x="${x0}" y="${yy}" width="${w}" height="${h}" fill="${col}"><title>${MON[i]} ${name}: ${fmt(r.monthly[k][i])} kWh</title></rect>`; }
    }
    if (base) o += `<line x1="${x0 - 3}" x2="${x0 + w + 3}" y1="${y(baseT[i])}" y2="${y(baseT[i])}" stroke="var(--ink)" stroke-width="2" stroke-dasharray="4 3"><title>Baseline ${MON[i]}: ${fmt(baseT[i])} kWh</title></line>`;
    o += `<text x="${ml + i * bw + bw / 2}" y="${H - 6}" text-anchor="middle">${W < 520 ? MON[i][0] : MON[i]}</text>`;
  }
  if (r.kwp > 0) o += `<polyline points="${r.monthly.pv.map((v, i) => `${ml + i * bw + bw / 2},${y(v)}`).join(' ')}" fill="none" stroke="var(--sol)" stroke-width="3"/>`;
  o += `<text x="${ml + 6}" y="${mt + 10}" style="fill:var(--ink)">kWh per month</text>`;
  svg.innerHTML = o;
  $('mlegend').innerHTML = SERIES.filter(([k]) => r.monthly[k].some(v => v > 1)).map(([, n, c]) => `<span><i style="background:${c}"></i>${n}</span>`).join('')
    + (r.kwp > 0 ? `<span><i style="background:var(--sol);height:3px"></i>Solar generation</span>` : '')
    + (base ? `<span><i style="border-top:2px dashed var(--ink);background:none;height:2px"></i>Baseline total</span>` : '');
}

function renderGains(r) {
  const g = geometry(x, C), name = Object.fromEntries(g.facades.map(f => [f.name, compass(f.az)]));
  const rows = [['Roof', r.gains.roof, 'roof']];
  for (const f of g.facades) rows.push([`${name[f.name]} windows (sun)`, r.gains.windowSun[f.name], 'win']);
  for (const f of g.facades) rows.push([`${name[f.name]} wall`, r.gains.walls[f.name], 'wall']);
  rows.push(['Windows (conduction)', r.gains.windowConduction, 'cond'], ['Air leakage and ventilation', r.gains.air, 'air']);
  rows.sort((a, b) => b[1] - a[1]);
  const mx = rows[0][1] || 1;
  $('gains').innerHTML = rows.map(([n, v], i) => `<div class="g${i === 0 ? ' top' : ''}"><span>${n}</span><span class="track"><span class="fill" style="display:block;width:${100 * v / mx}%"></span></span><span class="n">${fmt(v)} kWh</span></div>`).join('');
  const [top, , kind] = rows[0];
  // B5 finding: insulating an already-white roof can trap heat at night and raise cooling in Bengaluru
  const roofTip = x.roof_abs > 0.45 ? 'A white reflective coat would cut this most; insulation also helps on a dark roof.'
    : 'The roof is already light. Insulation can backfire on a white roof (it stops heat escaping at night), so try it here before adding it.';
  const tip = { roof: roofTip, win: 'Shade this glass (a deeper chajja or louvres), use lower-SHGC glass, or make these windows smaller.',
                wall: 'A lighter wall colour or a better-insulated wall material would help.', cond: 'Double glazing would cut heat flowing through the glass.', air: 'Sealing gaps (lower air leakage) would help.' }[kind];
  $('advice').innerHTML = `<b>Biggest source: ${top}.</b> ${tip} <span class="mut">Bars show heat entering the house over the year; part of it leaves again, so they add up to more than the cooling.</span>`;
}

async function main() {
  ({ model, C } = await loadModel());
  const sd = C.start_designs;
  $('start').innerHTML = Object.entries(sd).map(([k, v]) => `<option value="${k}">${v.label}</option>`).join('');
  x = { ...sd[Object.keys(sd)[0]] }; delete x.label;
  $('start').addEventListener('change', e => { x = { ...sd[e.target.value] }; delete x.label; update(); });
  $('pin').addEventListener('click', () => { base = lastR; $('pinned').textContent = 'Baseline pinned: changes are shown against it.'; update(); });
  const n = model.meta.trained_on.match(/[\d,]+/)?.[0];
  if (n) { $('trained').textContent = n; $('trained2').textContent = n; }
  if (model.meta.accuracy) $('accuracy').innerHTML = model.meta.accuracy;
  buildForm();
  update();
  addEventListener('resize', () => renderMonthly(lastR));
}
main().catch(e => { document.body.insertAdjacentHTML('afterbegin', `<p class="warn" style="margin:16px">Could not load the model: ${e.message}. Open this page through a web server (see docs/SETUP.md), not as a file.</p>`); });
