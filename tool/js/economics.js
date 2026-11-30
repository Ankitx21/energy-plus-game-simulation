// Browser maths on top of the surrogate's predictions, the same formulas as the game (game/js/engine.js):
// AC efficiency, lighting and appliance electricity from the schedules, AC size, solar for net zero, bill, CO2.

const sum = a => a.reduce((s, v) => s + v, 0);

export function evaluate(x, pred, C, opts) {
  const v = pred.value, A = x.area, days = C.days_in_month;
  const fp = x.area / x.floors;
  const cop = C.ac_efficiency[opts.ac].cop;
  const hasAC = x.cooling !== 'nv';

  // cooling: the yearly model is the more accurate; the monthly models give the shape through the year
  const coolYear = v.cooling_year * A;
  const monthsRaw = Array.from({ length: 12 }, (_, i) => Math.max(0, v[`cooling_m${i + 1}`]));
  const shape = sum(monthsRaw) > 0 ? monthsRaw.map(m => m / sum(monthsRaw)) : days.map(d => d / 365);
  const coolLoad = shape.map(s => s * coolYear);                       // heat removed, kWh
  const acElec = hasAC ? coolLoad.map(q => q / cop) : coolLoad.map(() => 0);
  const heatElec = hasAC ? Math.max(0, v.heating_year * A) / cop : 0;
  const daily = s => sum(C.schedules[s]);
  const lighting = days.map(d => x.lighting_w_m2 * A * daily('lighting') * d / 1000);
  const plugs = days.map(d => C.equipment_w_m2 * A * daily('equipment') * d / 1000);
  const fansYear = Math.max(0, v.fans_year * A);
  const fans = days.map(d => fansYear * d / 365);                       // yearly model only: spread over the year
  const heating = days.map(d => heatElec * d / 365);
  const use = acElec.map((c, i) => c + heating[i] + lighting[i] + plugs[i] + fans[i]);
  const useYear = sum(use);

  const peakKw = hasAC ? Math.max(0, v.peak_w_m2) * A / 1000 : 0;
  const tons = hasAC ? Math.max(1, Math.ceil(peakKw / 3.517 * 2) / 2) : 0;   // ½-ton steps, as in the game

  const y = C.solar.kwh_per_kwp_monthly, perKwp = sum(y);
  const kwpMax = fp * C.solar.usable_roof_fraction * C.solar.kwp_per_m2;
  const kwpNetZero = useYear / perKwp;
  const kwp = Math.min(kwpMax, opts.pvKwp ?? 0);
  const pv = y.map(k => k * kwp);
  const tariff = opts.tariff ?? C.tariff_rs_per_kwh;
  const net = Math.max(0, useYear - sum(pv));

  const g = k => Math.max(0, v[k] * A);
  const gains = {
    roof: g('gain_roof'), air: g('gain_air'), windowConduction: g('gain_window_conduction'),
    walls: { end_a: g('wall_end_a'), side_a: g('wall_side_a'), end_b: g('wall_end_b'), side_b: g('wall_side_b') },
    windowSun: { end_a: g('window_solar_end_a'), side_a: g('window_solar_side_a'), end_b: g('window_solar_end_b'), side_b: g('window_solar_side_b') },
  };

  return {
    area: A, cop, hasAC, coolYear, coolLoad,
    monthly: { ac: acElec, heating, lighting, plugs, fans, use, pv },
    acYear: sum(acElec), lightingYear: sum(lighting), plugsYear: sum(plugs), fansYear, heatYear: heatElec,
    useYear, eui: useYear / A, comfort: Math.min(100, Math.max(0, v.comfort_pct)), tooHot: Math.max(0, v.too_hot_pct),  // model can stray slightly past 0/100 maxIndoor: v.max_indoor_c,
    peakKw, tons, kwpMax, kwpNetZero, kwp, pvYear: sum(pv), netZeroFits: kwpNetZero <= kwpMax,
    bill: net * tariff, billNoSolar: useYear * tariff, co2: net * C.grid_kg_co2_per_kwh / 1000, gains,
  };
}
