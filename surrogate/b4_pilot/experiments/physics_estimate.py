# B4 experiment (see ../REPORT.md). Run from the project root with .venv/Scripts/python.
import sys, warnings; warnings.filterwarnings("ignore")
sys.path.insert(0, "surrogate")
import numpy as np, pandas as pd, pvlib, lightgbm as lgb
from features import load, CATEGORICAL
from spec import AC_HOURS, spec_from_inputs
from make_idf import geometry
import inputs as I
from epw import DAYS_IN_MONTH

df, meta = pvlib.iotools.read_epw(str(I.CITY["weather_file"]))
loc = pvlib.location.Location(meta["latitude"], meta["longitude"], altitude=meta["altitude"])
times = df.index - pd.Timedelta(minutes=30)
sp_ = loc.get_solarposition(times)
mon, hr = df.index.month.values - 1, (df.index.hour.values - 1) % 24
def mh(v):  # 8760 -> 12 x 24 typical-day means
    out = np.zeros((12, 24))
    for m in range(12):
        for h in range(24):
            out[m, h] = v[(mon == m) & (hr == h)].mean()
    return out
TOUT = mh(df["temp_air"].values)
AZ = np.arange(0, 360, 15)
def irr(tilt, az):
    p = pvlib.irradiance.get_total_irradiance(tilt, az, sp_["apparent_zenith"].values, sp_["azimuth"].values,
        dni=df["dni"].values, ghi=df["ghi"].values, dhi=df["dhi"].values, dni_extra=pvlib.irradiance.get_extra_radiation(times).values, model="isotropic", albedo=0.2)
    return mh(np.nan_to_num(np.asarray(p["poa_global"])))
VERT = np.array([irr(90, a) for a in AZ])  # 24 x 12 x 24, W/m2
HORIZ = irr(0, 180)
DAYS = np.array(DAYS_IN_MONTH)[:, None]
OCC = np.array(I.SCHEDULES["occupancy"]); LIT = np.array(I.SCHEDULES["lighting"]); EQ = np.array(I.SCHEDULES["equipment"])

def vert(az):
    i = (az % 360) / 15; a, f = int(i) % 24, i - int(i)
    return VERT[a] * (1 - f) + VERT[(a + 1) % 24] * f

def physics(x):
    s = spec_from_inputs(x); g = geometry(s); area = x["area"]; fp = area / x["floors"]
    on = np.array(AC_HOURS[x["ac_hours"]])[None, :] if x["cooling"] != "nv" else np.zeros((1, 24))
    sp = {"ac": x["setpoint"], "mixed": 28, "nv": 26}[x["cooling"]]
    ho = 1 / 0.04  # outside surface coefficient
    q = np.zeros((12, 24))
    ua = 0.33 * x["ach"] * fp * g["height"] + x["roof_u"] * fp
    q += x["roof_u"] * fp * x["roof_abs"] * HORIZ / ho  # roof sol-air
    for fa in g["facades"]:
        I_ = vert(fa["azimuth"]); aw = fa["window_area"]; ao = fa["length"] * fa["height"] - aw
        ua += x["wall_u"] * ao + x["glass_u"] * aw
        q += aw * x["glass_shgc"] * I_ + x["wall_u"] * ao * x["wall_abs"] * I_ / ho
    q += ua * (TOUT - sp)
    q += (x["occupants"] * 110 * OCC + area * x["lighting_w_m2"] * LIT + area * 3.0 * EQ)[None, :]
    cool = np.maximum(q, 0) * on  # W during AC hours
    month = (cool * DAYS).sum(axis=1) / 1000 / area  # kWh/m2 per month
    f = {f"phys_m{m+1}": month[m] for m in range(12)}
    f["phys_year"] = month.sum(); f["phys_peak_w_m2"] = cool.max() / area
    f["phys_ua_per_m2"] = ua / area
    # free-running: steady indoor temperature excess over outdoor (gains / UA), occupied-weighted
    f["phys_free_excess_c"] = float(((q - ua * (TOUT - sp)) / ua * OCC[None, :]).mean())
    return f

ids, xs, X, Y = load("surrogate/runs/lhs_2000_s1/results.jsonl")
P = pd.DataFrame([physics(x) for x in xs])
ac = np.array([x["cooling"] == "ac" for x in xs])
t = Y["cooling_year"].to_numpy()
print("physics estimate alone, AC buildings: correlation with EnergyPlus", np.corrcoef(np.log1p(P["phys_year"][ac]), np.log1p(t[ac]))[0, 1].round(3),
      " median ratio E+/physics", np.median(t[ac] / P["phys_year"][ac]).round(2))
order = np.random.default_rng(42).permutation(len(ids)); test, tr = order[:400], order[400:]
XP = pd.concat([X, P], axis=1); XP["ac_hours"] = XP["ac_hours"].replace(-1, np.nan)
lt = lambda v: np.log1p(np.clip(v, 0, None))
for name, Xf in [("trees, no physics", X.assign(ac_hours=X["ac_hours"].replace(-1, np.nan))), ("trees + physics estimate", XP)]:
    out = {}
    for tg in ["cooling_year", "peak_w_m2"]:
        m = lgb.LGBMRegressor(n_estimators=10000, learning_rate=0.01, num_leaves=15, min_child_samples=10, subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1)
        v = np.random.default_rng(0).random(len(tr)) < 0.1
        m.fit(Xf.iloc[tr[~v]], lt(Y[tg].iloc[tr[~v]]), eval_set=[(Xf.iloc[tr[v]], lt(Y[tg].iloc[tr[v]]))], categorical_feature=CATEGORICAL, callbacks=[lgb.early_stopping(200, verbose=False)])
        out[tg] = np.expm1(m.predict(Xf.iloc[test]))
    a = ac[test]; tt = t[test]; e = 100 * np.abs(out["cooling_year"][a] - tt[a]) / tt[a]
    tp = Y["peak_w_m2"].to_numpy()[test]; k = (tp > 5) & np.array([xs[i]["cooling"] != "nv" for i in test])
    pe = 100 * np.abs(out["peak_w_m2"][k] - tp[k]) / tp[k]
    print(f"{name:26s} AC cool<5% {np.mean(e<=5):.0%} p90 {np.percentile(e,90):5.1f}% med {np.median(e):4.1f}% | peak<10% {np.mean(pe<=10):.0%}")
