"""
B6: train the final surrogate on the full run, compare trees with neural networks, test it every way we can.

  1. Learning curve (both model types) on growing slices of the training data: is more data still helping?
  2. Final models on all training buildings; scored on
       - 20 % held-out random buildings      (accuracy in the plan's terms)
       - 64 real Bengaluru test homes        (realistic houses, never trained on)
       - 20,736 stage 1 game designs         (exact EnergyPlus, fast settings)
       - physics direction pairs (B5)        (does the MODEL move the right way when one input changes?)
  3. Uncertainty: do the 5 networks disagree more where they are actually wrong?
  4. Export the neural-network ensemble for the browser.

Needs runs of: lhs_60000_s2_w, lhs_2000_s1, test_homes, physics_pairs (surrogate/run_samples.py)
Usage: .venv/Scripts/python surrogate/b6_train/train_final.py [--skip-curve]
"""
import argparse
import json
import pickle
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
SUR = HERE.parent
sys.path.insert(0, str(SUR))
sys.path.insert(0, str(SUR / "b5_full_run"))
from features import features, load, targets  # noqa: E402
from nn import export, fit_ensemble, predict_ensemble  # noqa: E402
from physics_pairs import RESULTS as PAIR_RESULTS, direction_table, pairs  # noqa: E402
from spec import inputs_from_design  # noqa: E402
from train import GOALS, fit, predict, score  # noqa: E402
import inputs as I  # noqa: E402
from export_table import COLUMNS  # noqa: E402
from make_idf import design_from_index  # noqa: E402

FULL_PARAMS = dict(learning_rate=0.03, num_leaves=63, min_child_samples=20)  # more data supports bigger trees
CURVE_TARGETS = ["cooling_year", "comfort_pct", "peak_w_m2", "too_hot_pct"]
MODEL_OUT = SUR.parent / "tool" / "model"


def load_all():
    parts = [load(SUR / "runs" / name / "results.jsonl") for name in ("lhs_60000_s2_w", "lhs_2000_s1")]
    ids = sum((p[0] for p in parts), [])
    xs = sum((p[1] for p in parts), [])
    return ids, xs, pd.concat([p[2] for p in parts], ignore_index=True), pd.concat([p[3] for p in parts], ignore_index=True)


def short(s: dict) -> str:
    return (f"AC cooling within 5 % {s['cooling_ac_within_5pct']:.0%} (median {s['cooling_ac_median_pct']:.1f} %, p90 "
            f"{s['cooling_ac_p90_pct']:.1f} %), monthly within 8 % {s['monthly_ac_within_8pct']:.0%}, comfort within 3 pts "
            f"{s['comfort_within_3pts']:.0%}, peak within 10 % {s['peak_within_10pct']:.0%}, ranking "
            f"{s['rank_cooling']:.1%} / {s['rank_comfort']:.1%}")


def stage1_benchmark(predict_fn) -> dict:
    meta = json.loads((I.ROOT.parent / "game/data/blr.json").read_text(encoding="utf-8"))
    table = np.fromfile(I.ROOT.parent / "game/data/blr.bin", dtype="<u2").reshape(meta["rows"], len(COLUMNS)) * np.array(meta["scales"])
    sx = [inputs_from_design(design_from_index(r)) for r in range(meta["rows"])]
    P = predict_fn(pd.DataFrame([features(x) for x in sx]))
    true_cool = table[:, :12].sum(axis=1) / I.GEOMETRY["floor_area_total_m2"]
    ac = np.array([x["cooling"] == "ac" for x in sx])
    rel = (P["cooling_year"].to_numpy()[ac] - true_cool[ac]) / true_cool[ac]
    cerr = np.abs(P["comfort_pct"].to_numpy() - table[:, COLUMNS.index("comfort_pct")])
    # ranking within the game: for pairs of AC designs, is the cheaper-to-cool one identified?
    rng = np.random.default_rng(0)
    a = np.flatnonzero(ac)
    i, j = rng.choice(a, 20000), rng.choice(a, 20000)
    gap = np.abs(true_cool[i] - true_cool[j]) / np.maximum(true_cool[i], true_cool[j]) >= 0.05
    pc = P["cooling_year"].to_numpy()
    true_peak = table[:, COLUMNS.index("peak_cooling_kw")] * 1000 / I.GEOMETRY["floor_area_total_m2"]
    pk = ac & (true_peak > 5)
    peak_err = 100 * np.abs(P["peak_w_m2"].to_numpy()[pk] - true_peak[pk]) / true_peak[pk]
    return {"peak_within_10pct": float(np.mean(peak_err <= 10)), "peak_median_bias_pct": float(100 * np.median(
                (P["peak_w_m2"].to_numpy()[pk] - true_peak[pk]) / true_peak[pk])),"cooling_ac_within_5pct": float(np.mean(np.abs(rel) <= 0.05)), "cooling_ac_median_bias_pct": float(100 * np.median(rel)),
            "cooling_ac_p90_pct": float(np.percentile(100 * np.abs(rel), 90)),
            "comfort_within_3pts": float(np.mean(cerr <= 3)), "rank_cooling": float(np.mean(
                np.sign(true_cool[i] - true_cool[j])[gap] == np.sign(pc[i] - pc[j])[gap]))}


def model_directions(predict_fn) -> dict:
    rows = [json.loads(l) for l in PAIR_RESULTS.read_text(encoding="utf-8").splitlines()]
    rows = [r for r in rows if "error" not in r]
    P = predict_fn(pd.DataFrame([features(r["inputs"]) for r in rows]))
    values = {r["id"]: P.iloc[k].to_dict() for k, r in enumerate(rows)}
    return direction_table(pairs(values))


def main():
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-curve", action="store_true")
    a = ap.parse_args()
    t0 = time.time()
    ids, xs, X, Y = load_all()
    order = np.random.default_rng(42).permutation(len(ids))
    n_test = len(ids) // 5
    te, tr = order[:n_test], order[n_test:]
    xs_te = [xs[i] for i in te]
    Yte = Y.iloc[te].reset_index(drop=True)
    print(f"{len(ids)} buildings: {len(tr)} train, {len(te)} test ({time.time() - t0:.0f} s)")
    out = {"n_train": len(tr), "n_test": len(te)}

    if not a.skip_curve:
        curve = []
        for n in [3000, 6000, 12000, 25000, len(tr)]:
            sub = tr[:n]
            gb = predict(fit(X.iloc[sub], Y.iloc[sub], targets=CURVE_TARGETS, params=FULL_PARAMS), X.iloc[te])
            ne, _ = predict_ensemble(fit_ensemble(X.iloc[sub], Y.iloc[sub], n=1), X.iloc[te])
            row = {"n": n}
            for name, P in (("trees", gb), ("nn", ne)):
                P = P.reset_index(drop=True)
                ac = np.array([x["cooling"] == "ac" for x in xs_te])
                e = 100 * np.abs(P["cooling_year"][ac] - Yte["cooling_year"][ac]) / Yte["cooling_year"][ac]
                row[f"{name}_ac_within_5pct"], row[f"{name}_ac_median_pct"] = float(np.mean(e <= 5)), float(np.median(e))
                row[f"{name}_comfort_within_3"] = float(np.mean(np.abs(P["comfort_pct"] - Yte["comfort_pct"]) <= 3))
            curve.append(row)
            print(f"  curve n={n:6d}: trees AC within 5 % {row['trees_ac_within_5pct']:.0%} (median {row['trees_ac_median_pct']:.1f} %) | "
                  f"network {row['nn_ac_within_5pct']:.0%} (median {row['nn_ac_median_pct']:.1f} %)  [{time.time() - t0:.0f} s]")
        out["curve"] = curve

    print("Training final models...")
    gbm = fit(X.iloc[tr], Y.iloc[tr], params=FULL_PARAMS)
    print(f"  trees done [{time.time() - t0:.0f} s]")
    ens = fit_ensemble(X.iloc[tr], Y.iloc[tr], n=5)
    print(f"  5 networks done [{time.time() - t0:.0f} s]")
    (HERE / "models").mkdir(exist_ok=True)
    with open(HERE / "models" / "final.pkl", "wb") as f:
        pickle.dump({"gbm": gbm, "ens": ens, "test_index": te}, f)

    fns = {"trees": lambda Z: predict(gbm, Z), "nn": lambda Z: predict_ensemble(ens, Z)[0]}
    hid, hx, HX, HY = load(SUR / "runs" / "test_homes" / "results.jsonl")
    for name, fn in fns.items():
        r = {"test": score(xs_te, Yte, fn(X.iloc[te]).reset_index(drop=True)),
             "homes": score(hx, HY, fn(HX)), "stage1": stage1_benchmark(fn), "directions": model_directions(fn)}
        out[name] = r
        print(f"\n{name.upper()}")
        print(f"  held-out ({len(te)}): {short(r['test'])}")
        print(f"  test homes (64): {short(r['homes'])}")
        print(f"  stage 1 (20,736): AC cooling within 5 % {r['stage1']['cooling_ac_within_5pct']:.0%} (median bias "
              f"{r['stage1']['cooling_ac_median_bias_pct']:+.1f} %), comfort within 3 pts {r['stage1']['comfort_within_3pts']:.0%}, "
              f"peak within 10 % {r['stage1']['peak_within_10pct']:.0%} (bias {r['stage1']['peak_median_bias_pct']:+.1f} %), "
              f"ranking {r['stage1']['rank_cooling']:.1%}")
        bad = {k: v for k, v in r["directions"].items() if v[1] < 1}
        print(f"  physics directions: {sum(v[0] for v in r['directions'].values())} pairs, "
              f"{'all right' if not bad else 'wrong in ' + str({k: f'{v[1]:.0%}' for k, v in bad.items()})}")
        print("  vs goals: " + ", ".join(f"{k} {r['test'][k]:.0%}{'✓' if r['test'][k] >= g else '✗'}" for k, g in GOALS.items()))

    # uncertainty: does network disagreement point at real errors?
    P, S = predict_ensemble(ens, X.iloc[te])
    ac = np.array([x["cooling"] == "ac" for x in xs_te])
    err = (100 * np.abs(P["cooling_year"].to_numpy() - Yte["cooling_year"].to_numpy()) / Yte["cooling_year"].to_numpy())[ac]
    spread = S["cooling_year"].to_numpy()[ac]
    cut = np.percentile(spread, 90)
    out["uncertainty"] = {"spread_p90_log": float(cut), "err_median_confident": float(np.median(err[spread < cut])),
                          "err_median_uncertain": float(np.median(err[spread >= cut])),
                          "within5_confident": float(np.mean(err[spread < cut] <= 5)), "within5_uncertain": float(np.mean(err[spread >= cut] <= 5))}
    u = out["uncertainty"]
    print(f"\nUNCERTAINTY: the 10 % of AC buildings where the networks disagree most have median error "
          f"{u['err_median_uncertain']:.1f} % (within 5 %: {u['within5_uncertain']:.0%}) vs {u['err_median_confident']:.1f} % "
          f"({u['within5_confident']:.0%}) elsewhere")

    MODEL_OUT.mkdir(parents=True, exist_ok=True)
    _, S_all = predict_ensemble(ens, X.iloc[te])
    tst = out["nn"]["test"]
    extra = {"uncertain_spread": {t: float(np.percentile(S_all[t], 90)) for t in ens["targets"]},
             "trained_on": f"{len(tr):,} EnergyPlus runs, Bengaluru, EnergyPlus 24.2 accurate settings",
             "accuracy": (f"<b>Accuracy against EnergyPlus</b> on {len(te):,} homes the model never saw: it picks the better of two "
                          f"designs {tst['rank_cooling']:.0%} of the time for cooling and {tst['rank_comfort']:.0%} for comfort; "
                          f"yearly AC cooling has a typical error of {tst['cooling_ac_median_pct']:.1f} % "
                          f"({tst['cooling_ac_within_5pct']:.0%} of homes within 5 %); comfort is within 3 points for "
                          f"{tst['comfort_within_3pts']:.0%} of homes; AC size within 10 % for {tst['peak_within_10pct']:.0%}.")}
    out["export_mb"] = export(ens, MODEL_OUT / "blr_surrogate", extra) / 1e6
    print(f"Exported network ensemble to {MODEL_OUT} ({out['export_mb']:.1f} MB)  [{time.time() - t0:.0f} s]")
    (HERE / "results.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")


if __name__ == "__main__":
    main()
