"""
B4 pilot: how accurate is a first model, and how many training buildings does the full run need?

  1. Learning curve: train on 200 / 400 / 800 / 1,600 random buildings, score on the same 400 held-out ones
  2. Projection: how many buildings each target needs (error falls roughly as a power of the sample size)
  3. Model on all 2,000: score on the 64 real-home test set and on all 20,736 stage 1 game designs

Needs: surrogate/runs/lhs_2000_s1/results.jsonl and surrogate/runs/test_homes/results.jsonl (run_samples.py)
Usage: .venv/Scripts/python surrogate/b4_pilot/pilot.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
SUR = HERE.parent
sys.path.insert(0, str(SUR))
from features import features, load  # noqa: E402
from spec import inputs_from_design  # noqa: E402
from train import GOALS, fit, predict, score  # noqa: E402
import inputs as I  # noqa: E402
from export_table import COLUMNS  # noqa: E402
from make_idf import design_from_index  # noqa: E402

SIZES = [200, 400, 800, 1600]
SEEDS = [0, 1]
# error measures with a goal on the p90 (90 % of buildings within the goal <=> p90 <= goal)
P90_GOALS = {"cooling_ac_p90_pct": 5.0, "comfort_p90_pts": 3.0, "peak_p90_pct": 10.0}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ids, xs, X, Y = load(SUR / "runs/lhs_2000_s1/results.jsonl")
    print(f"{len(ids)} pilot buildings loaded")
    rng = np.random.default_rng(42)
    order = rng.permutation(len(ids))
    test, pool = order[:400], order[400:]
    xs_test = [xs[i] for i in test]

    curve = []
    for n in SIZES:
        runs = []
        for seed in SEEDS:
            tr = np.random.default_rng(seed).choice(pool, n, replace=False)
            m = fit(X.iloc[tr], Y.iloc[tr], seed=seed)
            runs.append(score(xs_test, Y.iloc[test].reset_index(drop=True), predict(m, X.iloc[test]).reset_index(drop=True)))
        curve.append({"n": n, **{k: float(np.mean([r[k] for r in runs])) for k in runs[0]}})
        c = curve[-1]
        print(f"  n={n:5d}: AC cooling within 5 % {c['cooling_ac_within_5pct']:.0%} (p90 {c['cooling_ac_p90_pct']:.1f} %), "
              f"monthly within 8 % {c['monthly_ac_within_8pct']:.0%}, comfort within 3 pts {c['comfort_within_3pts']:.0%}, "
              f"peak within 10 % {c['peak_within_10pct']:.0%}, ranking {c['rank_cooling']:.1%} / {c['rank_comfort']:.1%}")

    need = {}
    for k, goal in P90_GOALS.items():
        n, e = np.log([c["n"] for c in curve]), np.log([c[k] for c in curve])
        slope, icpt = np.polyfit(n, e, 1)
        need[k] = {"slope": float(slope), "n_needed": float(np.exp((np.log(goal) - icpt) / slope)) if slope < 0 else None}
        print(f"  projection {k}: error ~ n^{slope:.2f}; goal {goal} reached at n ≈ "
              f"{need[k]['n_needed']:,.0f}" if need[k]["n_needed"] else f"  projection {k}: not falling")

    full = fit(X, Y, seed=0)
    imp = pd.Series(full["cooling_year"].booster_.feature_importance("gain"), index=X.columns).sort_values(ascending=False)
    imp = (100 * imp / imp.sum()).round(1).head(10).to_dict()
    print(f"  what drives yearly cooling (share of model gain): {imp}")

    hid, hx, HX, HY = load(SUR / "runs/test_homes/results.jsonl")
    HP = predict(full, HX)
    homes = score(hx, HY, HP)
    types = sorted({i.rsplit("_", 1)[0] for i in hid})
    per_type = {}
    for t in types:
        k = [j for j, i in enumerate(hid) if i.rsplit("_", 1)[0] == t]
        yc, pc = HY["cooling_year"].iloc[k].to_numpy(), HP["cooling_year"].iloc[k].to_numpy()
        cooled = yc > 1
        per_type[t] = {"cooling_err_pct_median": float(np.median(100 * np.abs(pc[cooled] - yc[cooled]) / yc[cooled])) if cooled.any() else None,
                       "comfort_err_pts_max": float(np.max(np.abs(HP["comfort_pct"].iloc[k] - HY["comfort_pct"].iloc[k])))}
    print(f"  test homes: AC cooling within 5 % {homes['cooling_ac_within_5pct']:.0%} (p90 {homes['cooling_ac_p90_pct']:.1f} %), "
          f"comfort within 3 pts {homes['comfort_within_3pts']:.0%}, peak within 10 % {homes['peak_within_10pct']:.0%}")
    for t, v in per_type.items():
        print(f"    {t:22s} cooling median error {v['cooling_err_pct_median'] if v['cooling_err_pct_median'] is not None else float('nan'):5.1f} %, "
              f"worst comfort error {v['comfort_err_pts_max']:.1f} pts")

    meta = json.loads((I.ROOT.parent / "game/data/blr.json").read_text(encoding="utf-8"))
    table = np.fromfile(I.ROOT.parent / "game/data/blr.bin", dtype="<u2").reshape(meta["rows"], len(COLUMNS)) * np.array(meta["scales"])
    designs = [design_from_index(r) for r in range(meta["rows"])]
    sx = [inputs_from_design(d) for d in designs]
    SP = predict(full, pd.DataFrame([features(x) for x in sx]))
    true_cool = table[:, :12].sum(axis=1) / 220
    true_comf = table[:, COLUMNS.index("comfort_pct")]
    ac = np.array([x["cooling"] == "ac" for x in sx])
    err = 100 * np.abs(SP["cooling_year"].to_numpy()[ac] - true_cool[ac]) / true_cool[ac]
    bias = 100 * np.median((SP["cooling_year"].to_numpy()[ac] - true_cool[ac]) / true_cool[ac])
    cerr = np.abs(SP["comfort_pct"].to_numpy() - true_comf)
    stage1 = {"cooling_ac_within_5pct": float(np.mean(err <= 5)), "cooling_ac_p90_pct": float(np.percentile(err, 90)),
              "cooling_ac_median_bias_pct": float(bias), "comfort_within_3pts": float(np.mean(cerr <= 3)),
              "comfort_p90_pts": float(np.percentile(cerr, 90))}
    print(f"  stage 1 game designs (20,736; table made with FAST settings, model learned ACCURATE): AC cooling within 5 % "
          f"{stage1['cooling_ac_within_5pct']:.0%} (p90 {stage1['cooling_ac_p90_pct']:.1f} %, median bias {bias:+.1f} %), "
          f"comfort within 3 pts {stage1['comfort_within_3pts']:.0%}")

    final = curve[-1]
    print("\n  pilot (n=1,600) vs goals: " + ", ".join(f"{k} {final[k]:.0%} {'✓' if final[k] >= g else '✗'} (goal {g:.0%})"
                                                     for k, g in GOALS.items()))
    (HERE / "results.json").write_text(json.dumps({"curve": curve, "projection": need, "importance_cooling": imp,
                                                   "test_homes": homes, "test_homes_by_type": per_type, "stage1": stage1},
                                                  indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
