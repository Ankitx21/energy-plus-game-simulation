# B4 experiment (see ../REPORT.md). Run from the project root with .venv/Scripts/python.
import sys, warnings; warnings.filterwarnings("ignore")
sys.path.insert(0, "surrogate")
import numpy as np, pandas as pd
from features import load, TARGETS, PER_M2
from train import fit, predict, score
from spec import AC_HOURS
import inputs as I
from epw import hourly_drybulb, DAYS_IN_MONTH
T = np.array(hourly_drybulb(I.CITY["weather_file"]))
month = np.repeat(np.arange(12), [d * 24 for d in DAYS_IN_MONTH])
hour = np.tile(np.arange(24), 365)

def wx(x):
    f = {}
    if x["cooling"] == "nv":
        sp, H = None, np.zeros(24)
    else:
        sp = x["setpoint"] if x["cooling"] == "ac" else 28
        H = np.array(AC_HOURS[x["ac_hours"]])
    on = H[hour] > 0
    for off in (0, 4, 8):
        e = np.where(on, np.maximum(0, T - (sp - off)), 0) if sp else np.zeros_like(T)
        f[f"cdh{off}_year"] = e.sum() / 1000
        if off == 4:
            for m in range(12):
                f[f"cdh4_m{m+1}"] = e[month == m].sum() / 1000
    f["ac_hours_year"] = on.sum() if sp else 0
    return f

ids, xs, X, Y = load("surrogate/runs/lhs_2000_s1/results.jsonl")
W = pd.DataFrame([wx(x) for x in xs])
order = np.random.default_rng(42).permutation(len(ids)); test, tr = order[:400], order[400:]
LOG = [t for t in PER_M2] + ["peak_w_m2"]
def run(name, Xf, logt):
    Yt = Y.copy()
    if logt: Yt[LOG] = np.log1p(Yt[LOG].clip(lower=0))
    m = fit(Xf.iloc[tr], Yt.iloc[tr])
    P = predict(m, Xf.iloc[test]).reset_index(drop=True)
    if logt: P[LOG] = np.expm1(P[LOG])
    s = score([xs[i] for i in test], Y.iloc[test].reset_index(drop=True), P)
    print(f"{name:28s} AC cool<5% {s['cooling_ac_within_5pct']:.0%} p90 {s['cooling_ac_p90_pct']:5.1f}% med {s['cooling_ac_median_pct']:4.1f}% | monthly<8% {s['monthly_ac_within_8pct']:.0%} | comfort<3 {s['comfort_within_3pts']:.0%} | peak<10% {s['peak_within_10pct']:.0%} | rank {s['rank_cooling']:.1%}")
    return m
#run("A baseline", X, False)
#run("B log targets", X, True)
#run("C log + weather features", pd.concat([X, W], axis=1), True)

# ---- round 2: cooling_year + peak only ----
import lightgbm as lgb
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler
from features import CATEGORICAL
XW = pd.concat([X, W], axis=1)
XW["ac_hours"] = XW["ac_hours"].replace(-1, np.nan)
ac = np.array([x["cooling"] == "ac" for x in xs])
def rep(name, pc, pp):
    t, tp = Y["cooling_year"].to_numpy()[test], Y["peak_w_m2"].to_numpy()[test]
    a = ac[test]; e = 100*np.abs(pc[a]-t[a])/t[a]
    k = (Y["peak_w_m2"].to_numpy()[test] > 5) & np.array([xs[i]["cooling"] != "nv" for i in test])
    pe = 100*np.abs(pp[k]-tp[k])/tp[k]
    print(f"{name:30s} AC cool<5% {np.mean(e<=5):.0%} p90 {np.percentile(e,90):5.1f}% med {np.median(e):4.1f}% | peak<10% {np.mean(pe<=10):.0%} p90 {np.percentile(pe,90):.0f}%")
    return e
lt = lambda v: np.log1p(np.clip(v, 0, None))
for name, extra in [] and [("D lgbm log", {}), ("E lgbm log linear_tree", {"linear_tree": True, "linear_lambda": 0.1}),
                    ("F lgbm log small lr", {"learning_rate": 0.01, "num_leaves": 15, "n_estimators": 10000})]:
    preds = []
    for t in ["cooling_year", "peak_w_m2"]:
        m = lgb.LGBMRegressor(**{**dict(n_estimators=3000, learning_rate=0.03, num_leaves=31, min_child_samples=10, subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1), **extra})
        v = np.random.default_rng(0).random(len(tr)) < 0.1
        m.fit(XW.iloc[tr[~v]], lt(Y[t].iloc[tr[~v]]), eval_set=[(XW.iloc[tr[v]], lt(Y[t].iloc[tr[v]]))], categorical_feature=CATEGORICAL, callbacks=[lgb.early_stopping(200, verbose=False)])
        preds.append(np.expm1(m.predict(XW.iloc[test])))
    e = rep(name, *preds)
# neural net: one-hot choices, scaled numbers
XN = pd.get_dummies(XW.fillna({"setpoint": 30, "ac_hours": -1}), columns=CATEGORICAL, dtype=float)
sc = StandardScaler().fit(XN.iloc[tr]); A = sc.transform(XN)
preds = []
for t in ["cooling_year", "peak_w_m2"]:
    ps = []
    for seed in range(3):
        nn = MLPRegressor(hidden_layer_sizes=(128, 128, 64), alpha=1e-4, learning_rate_init=1e-3, max_iter=3000, early_stopping=True, n_iter_no_change=50, random_state=seed)
        nn.fit(A[tr], lt(Y[t].iloc[tr]))
        ps.append(nn.predict(A[test]))
    preds.append(np.expm1(np.mean(ps, axis=0)))
e = rep("G neural net x3 (log)", *preds)
t = Y["cooling_year"].to_numpy()[test][ac[test]]
sp = np.array([xs[i]["setpoint"] for i in test])[ac[test]]
print("neural net error by size of cooling (kWh/m2): ", {f"<{q:.0f}": round(float(np.median(e[t < q])), 1) for q in np.percentile(t, [25, 50, 75, 100])})
