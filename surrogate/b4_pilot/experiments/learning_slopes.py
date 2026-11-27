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
    if "error" not in r:
        b, sp = r["id"].rsplit("_sp", 1); q.setdefault(b, {})[int(sp)] = sum(r["results"]["monthly_kwh"]["cooling_load"]) / r["inputs"]["area"]
ac = [i for i, x in enumerate(xs) if x["cooling"] == "ac" and len(q.get(ids[i], {})) == 4]
tr_all = [i for i in ac if ids[i] not in test_ids]; te = [i for i in ac if ids[i] in test_ids]
XA = X.assign(ac_hours=X["ac_hours"].replace(-1, np.nan)); XF = XA.drop(columns=["setpoint"])
t = Y["cooling_year"].to_numpy()[te]
def gbm(Xtr, y, Xte):
    v = np.random.default_rng(0).random(len(y)) < 0.15
    m = lgb.LGBMRegressor(n_estimators=10000, learning_rate=0.01, num_leaves=15, min_child_samples=5, subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1)
    m.fit(Xtr[~v], y[~v], eval_set=[(Xtr[v], y[v])], categorical_feature=CATEGORICAL, callbacks=[lgb.early_stopping(200, verbose=False)])
    return m.predict(Xte)
res = {"random setpoint": [], "4 setpoints": []}
for n in [137, 275, 550]:
    ea, eb = [], []
    for seed in range(3):
        tr = list(np.random.default_rng(seed).choice(tr_all, min(n, len(tr_all)), replace=False))
        pa = np.expm1(gbm(XA.iloc[tr], np.log1p(Y["cooling_year"].to_numpy()[tr]), XA.iloc[te]))
        ea.append(np.median(100 * np.abs(pa - t) / t))
        P = np.array([np.expm1(gbm(XF.iloc[tr], np.log1p([q[ids[i]][s] for i in tr]), XF.iloc[te])) for s in SPS])
        pb = np.array([np.expm1(PchipInterpolator(SPS, np.log1p(P[:, j]))(xs[i]["setpoint"])) for j, i in enumerate(te)])
        eb.append(np.median(100 * np.abs(pb - t) / t))
    res["random setpoint"].append(np.mean(ea)); res["4 setpoints"].append(np.mean(eb))
for k, v in res.items():
    slope = np.polyfit(np.log([137, 275, 550]), np.log(v), 1)[0]
    print(f"{k:16s} median error {[round(x, 1) for x in v]} at n=137/275/550 AC buildings; slope {slope:.2f}; "
          f"projected at 10,000 AC buildings: {v[-1] * (10000 / 550) ** slope:.1f}%")
