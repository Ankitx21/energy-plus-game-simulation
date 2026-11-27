# B4 experiment (see ../REPORT.md). Run from the project root with .venv/Scripts/python.
import sys, json, warnings; warnings.filterwarnings("ignore")
sys.path.insert(0, "surrogate")
import numpy as np, pandas as pd, lightgbm as lgb
from scipy.interpolate import PchipInterpolator
from features import load, CATEGORICAL
SPS = [22, 24, 26, 28]
ids, xs, X, Y = load("surrogate/runs/lhs_2000_s1/results.jsonl")
order = np.random.default_rng(42).permutation(len(ids)); test_ids = {ids[i] for i in order[:400]}
q = {}
for line in open("surrogate/runs/lhs_2000_s1_ac4sp/results.jsonl"):
    r = json.loads(line)
    if "error" in r: continue
    b, sp = r["id"].rsplit("_sp", 1)
    q.setdefault(b, {})[int(sp)] = (sum(r["results"]["monthly_kwh"]["cooling_load"]) / r["inputs"]["area"], 1000 * r["results"]["peak_cooling_kw"] / r["inputs"]["area"])
ac = [i for i, x in enumerate(xs) if x["cooling"] == "ac" and len(q.get(ids[i], {})) == 4]
interp = lambda vals, sp: float(np.expm1(PchipInterpolator(SPS, np.log1p(vals))(sp)))
# 1. pure interpolation error (EnergyPlus at 4 setpoints -> original setpoint)
e_int = [100 * abs(interp([q[ids[i]][s][0] for s in SPS], xs[i]["setpoint"]) - Y["cooling_year"][i]) / Y["cooling_year"][i] for i in ac]
p_int = [100 * abs(interp([q[ids[i]][s][1] for s in SPS], xs[i]["setpoint"]) - Y["peak_w_m2"][i]) / Y["peak_w_m2"][i] for i in ac]
print(f"interpolation only: cooling median {np.median(e_int):.2f}% p90 {np.percentile(e_int, 90):.2f}% | peak median {np.median(p_int):.2f}% p90 {np.percentile(p_int, 90):.2f}%")
# 2. model per setpoint (setpoint removed from the features), then interpolate
tr = [i for i in ac if ids[i] not in test_ids]; te = [i for i in ac if ids[i] in test_ids]
XF = X.drop(columns=["setpoint"]).assign(ac_hours=X["ac_hours"].replace(-1, np.nan))
pred = {}
for k, name in [(0, "cool"), (1, "peak")]:
    for s in SPS:
        y = np.log1p([q[ids[i]][s][k] for i in tr])
        v = np.random.default_rng(0).random(len(tr)) < 0.1
        m = lgb.LGBMRegressor(n_estimators=10000, learning_rate=0.01, num_leaves=15, min_child_samples=5, subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1)
        m.fit(XF.iloc[np.array(tr)[~v]], y[~v], eval_set=[(XF.iloc[np.array(tr)[v]], y[v])], categorical_feature=CATEGORICAL, callbacks=[lgb.early_stopping(200, verbose=False)])
        pred[(name, s)] = np.expm1(m.predict(XF.iloc[te]))
for name, col, goal in [("cool", "cooling_year", 5), ("peak", "peak_w_m2", 10)]:
    p = np.array([interp([pred[(name, s)][j] for s in SPS], xs[i]["setpoint"]) for j, i in enumerate(te)])
    t = Y[col].to_numpy()[te]; e = 100 * np.abs(p - t) / t
    print(f"model, {len(tr)} train / {len(te)} test AC buildings: {col} within {goal}% {np.mean(e <= goal):.0%}, median {np.median(e):.1f}%, p90 {np.percentile(e, 90):.1f}%")
p = np.array([interp([pred[("cool", s)][j] for s in SPS], xs[i]["setpoint"]) for j, i in enumerate(te)])
t = Y["cooling_year"].to_numpy()[te]; e = 100 * np.abs(p - t) / t; ae = np.abs(p - t)
D = pd.DataFrame([xs[i] for i in te]).assign(err=e, abs_err=ae, true=t)
print("by size of cooling (kWh/m2·yr):"); print(D.groupby(pd.qcut(D["true"], 4))[["err", "abs_err"]].median().round(1))
print("by AC hours:"); print(D.groupby("ac_hours")[["err", "abs_err", "true"]].median().round(1))
num = [c for c in D.columns if pd.api.types.is_numeric_dtype(D[c]) and c not in ("err", "abs_err", "true")]
print("inputs most linked to % error:", D[num].corrwith(D["err"], method="spearman").abs().sort_values(ascending=False).head(6).round(2).to_dict())
