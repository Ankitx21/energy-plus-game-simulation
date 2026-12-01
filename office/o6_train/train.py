"""O6: train the final piece model (two ensembles of 5 neural networks) on all simulated pieces.

  totals  -> yearly (kWh/m2), peak (W/m2), 12 monthly (kWh/m2) cooling        [the accuracy that matters]
  shape   -> how each month's cooling spreads over a typical day (12 x 24)    [for the system layer]

    python office/o6_train/train.py          -> office/o6_train/models/*.pkl, results.json
"""
import json
import pickle
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "o5_pilot"))
from train_pilot import features, o4_buildings  # noqa: E402

DAYS = np.array([31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])
SEEDS = range(5)


def load():
    rows = []
    for f in (HERE / "data" / "data.jsonl", HERE.parent / "o5_pilot" / "data" / "data.jsonl"):
        rows += [json.loads(l) for l in open(f)]
    rows = [r for r in rows if "error" not in r]
    names = list(features(rows[0]["inputs"]))
    X = np.array([[features(r["inputs"])[k] for k in names] for r in rows])
    totals = np.array([[r["annual"], r["peak_w"], *r["monthly"]] for r in rows])
    prof = np.array([r["day_profile_w"] for r in rows])                       # (n, 12, 24) W/m2
    shape = prof / np.maximum(prof.sum(axis=2, keepdims=True), 1e-9)           # each month's day sums to 1
    return rows, names, X, totals, shape.reshape(len(rows), -1)


def fit_one(args):
    X, Y, seed, log = args
    Yt = np.log1p(Y) if log else Y
    sx, sy = StandardScaler().fit(X), StandardScaler().fit(Yt)
    m = MLPRegressor(hidden_layer_sizes=(256, 256, 128), activation="relu", learning_rate_init=1e-3, alpha=1e-5,
                     batch_size=256, max_iter=400, early_stopping=True, validation_fraction=0.1,
                     n_iter_no_change=25, random_state=seed)
    m.fit(sx.transform(X), sy.transform(Yt))
    return {"sx": sx, "sy": sy, "net": m, "log": log, "epochs": m.n_iter_}


def predict(models, X):
    out = []
    for md in models:
        y = md["sy"].inverse_transform(md["net"].predict(md["sx"].transform(X)))
        out.append(np.expm1(y) if md["log"] else y)
    out = np.array(out)
    return out.mean(axis=0), out.std(axis=0)


def pct_err(p, t):
    return np.abs(p / t - 1) * 100


def summary(e):
    return {"median_%": round(float(np.median(e)), 2), "p90_%": round(float(np.percentile(e, 90)), 2),
            "within5": round(float(np.mean(e <= 5)) * 100, 1), "within10": round(float(np.mean(e <= 10)) * 100, 1)}


if __name__ == "__main__":
    t0 = time.time()
    rows, names, X, T, S = load()
    rng = np.random.default_rng(42)
    idx = rng.permutation(len(X))
    test, train = idx[: len(X) // 10], idx[len(X) // 10:]
    print(f"{len(X)} pieces: train {len(train)}, test {len(test)}", flush=True)

    with ProcessPoolExecutor(10) as ex:            # 5 totals nets + 5 shape nets in parallel
        jobs = [(X[train], T[train], s, True) for s in SEEDS] + [(X[train], S[train], s, False) for s in SEEDS]
        fitted = list(ex.map(fit_one, jobs))
    tot_models, shape_models = fitted[:5], fitted[5:]
    print(f"trained in {time.time() - t0:.0f} s; epochs {[m['epochs'] for m in fitted]}", flush=True)

    pt, sd = predict(tot_models, X[test])
    res = {"n_pieces": len(X), "n_train": len(train), "n_test": len(test), "features": names,
           "annual": summary(pct_err(pt[:, 0], T[test, 0])), "peak": summary(pct_err(pt[:, 1], T[test, 1]))}
    big = T[test, 2:] > 1.0                                         # monthly errors where the month has real cooling
    res["monthly"] = summary(pct_err(pt[:, 2:], T[test, 2:])[big])
    ps, _ = predict(shape_models, X[test])
    res["shape_mean_abs_error_share"] = round(float(np.mean(np.abs(ps - S[test]))), 5)
    # the uncertainty signal: do the 5 networks disagree more where they are wrong?
    rel_sd = sd[:, 0] / pt[:, 0]
    flag = rel_sd > np.percentile(rel_sd, 90)
    e = pct_err(pt[:, 0], T[test, 0])
    res["uncertain_flag"] = {"flagged_median_%": round(float(np.median(e[flag])), 2),
                             "others_median_%": round(float(np.median(e[~flag])), 2)}
    for k in ("ground", "middle", "top", "single"):
        sel = np.array([rows[i]["inputs"]["floor"] == k for i in test])
        res[f"annual_{k}"] = summary(e[sel])
    res["annual_core"] = summary(e[np.array([rows[i]["inputs"]["kind"] == "core" for i in test])])
    print(json.dumps({k: v for k, v in res.items() if k != "features"}, indent=1), flush=True)

    # whole offices from O4: every zone predicted, added up by area, vs full EnergyPlus
    blds = o4_buildings()
    Xb = np.array([[features(p)[k] for k in names] for b in blds for p in b["pieces"]])
    pb, _ = predict(tot_models, Xb)
    i, out = 0, []
    for b in blds:
        n = len(b["pieces"])
        ml = float((pb[i: i + n, 0] * b["areas"]).sum())
        i += n
        out.append({"label": b["label"], "ml_vs_full_%": round(100 * (ml / b["full"] - 1), 2),
                    "simulated_standard_vs_full_%": round(100 * (b["standard"] / b["full"] - 1), 2)})
    eb = np.array([abs(o["ml_vs_full_%"]) for o in out])
    res["o4_buildings"] = {"median_%": round(float(np.median(eb)), 2), "worst_%": round(float(eb.max()), 2),
                           "within5": int((eb <= 5).sum()), "within10": int((eb <= 10).sum()), "n": len(out), "buildings": out}
    print("O4 offices:", {k: v for k, v in res["o4_buildings"].items() if k != "buildings"}, flush=True)

    (HERE / "models").mkdir(exist_ok=True)
    with open(HERE / "models" / "pieces_model.pkl", "wb") as f:
        pickle.dump({"features": names, "totals": tot_models, "shape": shape_models}, f)
    (HERE / "results.json").write_text(json.dumps(res, indent=1))
    print(f"done in {time.time() - t0:.0f} s")
