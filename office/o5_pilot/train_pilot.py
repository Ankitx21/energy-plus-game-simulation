"""O5 pilot: train first models on the simulated pieces, learning curve, and a test on the 25 O4 offices.

    python office/o5_pilot/train_pilot.py
"""
import json
import math
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from pieces import CHOICES  # noqa: E402

SEED = 42


def features(p):
    """Model inputs for one piece. Perimeter-only inputs are 0 for a core (it has no outside wall)."""
    peri = p["kind"] == "perimeter"
    az = math.radians(p["facing"])
    H, dep = p["floor_height"], p["depth"]
    wall_per_floor = H / dep if peri else 0.0                      # m2 of outside wall per m2 of floor
    glass_per_floor = p["wwr"] * wall_per_floor
    days = {5: 5, 5.5: 5.5, 6: 6}[p["days"]]
    hours = (p["end"] - p["start"]) * days                         # occupied hours per week
    x = {
        "core": 0.0 if peri else 1.0,
        "sin_facing": math.sin(az) if peri else 0.0, "cos_facing": math.cos(az) if peri else 0.0,
        "wall_per_floor": wall_per_floor, "glass_per_floor": glass_per_floor,
        "wwr": p["wwr"] if peri else 0.0,
        "glass_u": p["glass_u"] if peri else 0.0, "glass_shgc": p["glass_shgc"] if peri else 0.0,
        "solar_aperture": glass_per_floor * p["glass_shgc"],      # how much sun can enter per m2 of floor
        "glass_ua": glass_per_floor * p["glass_u"],
        "overhang_ratio": (p["overhang"] / (p["wwr"] * H)) if peri else 0.0,   # overhang depth / window height
        "fins": p["fins"] if peri else 0.0,
        "wall_ua": (1 - p["wwr"]) * wall_per_floor * p["wall_u"],
        "wall_absorptance": p["wall_absorptance"] if peri else 0.0,
        "ground": float(p["floor"] in ("ground", "single")), "roof": float(p["floor"] in ("top", "single")),
        "roof_u": p["roof_u"], "roof_reflectance": p["roof_reflectance"],
        "ach": p["ach"] if peri else 0.0, "floor_height": H,
        "lpd": p["lpd"], "epd": p["epd"], "people_w": 120 / p["m2_per_person"], "oa_factor": p["oa_factor"],
        "setpoint": p["setpoint"], "start": p["start"], "end": p["end"], "days": days, "hours_week": hours,
        **{f"mass_{m}": float(p["wall_mass"] == m) for m in CHOICES["wall_mass"]},
    }
    return x


def load(path):
    rows = [json.loads(l) for l in open(path)]
    rows = [r for r in rows if "error" not in r]
    names = list(features(rows[0]["inputs"]))
    X = np.array([[features(r["inputs"])[k] for k in names] for r in rows])
    Y = np.array([[r["annual"], r["peak_w"]] for r in rows])
    return rows, names, X, Y


def fit_predict(Xtr, Ytr, Xte, kind):
    """Targets are learned in log space (errors become relative errors)."""
    Ytr_l = np.log1p(Ytr)
    if kind == "trees":
        preds = []
        for j in range(Ytr.shape[1]):
            m = lgb.LGBMRegressor(n_estimators=3000, learning_rate=0.03, num_leaves=31, min_child_samples=10,
                                  subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1, random_state=SEED)
            m.fit(Xtr, Ytr_l[:, j])
            preds.append(m.predict(Xte))
        return np.expm1(np.array(preds).T)
    sx, sy = StandardScaler().fit(Xtr), StandardScaler().fit(Ytr_l)
    preds = []
    for seed in range(3):                                          # a small ensemble of 3 networks
        m = MLPRegressor(hidden_layer_sizes=(256, 256, 128), learning_rate_init=1e-3, alpha=1e-5, batch_size=128,
                         max_iter=600, early_stopping=True, validation_fraction=0.1, n_iter_no_change=40, random_state=seed)
        m.fit(sx.transform(Xtr), sy.transform(Ytr_l))
        preds.append(sy.inverse_transform(m.predict(sx.transform(Xte))))
    return np.expm1(np.mean(preds, axis=0))


def score(pred, true):
    e = np.abs(pred / true - 1) * 100
    return {"median_%": round(float(np.median(e)), 1), "p90_%": round(float(np.percentile(e, 90)), 1),
            "within5": round(float(np.mean(e <= 5)) * 100), "within10": round(float(np.mean(e <= 10)) * 100)}


def o4_buildings():
    """The 25 O4 offices as lists of pieces (zone -> piece inputs), with their full-EnergyPlus yearly cooling."""
    sys.path.insert(0, str(HERE.parent / "o4_pieces"))
    sys.path.insert(0, str(HERE.parent / "o2_geometry"))
    from pieces_test import zones_of
    out = []
    for f in sorted((HERE.parent / "o4_pieces" / "cache").glob("*.json")):
        r = json.loads(f.read_text())
        d, A = r["design"], r["A"]
        _, zl = zones_of(d)
        ps, areas = [], []
        for zn, ftype, mult, z in zl:
            peri = z["kind"] == "perimeter"
            ps.append(dict(kind=z["kind"], floor=ftype, facing=z["facing"] if peri else 0.0,
                           depth=min(5.0, max(2.5, z["area"] / z["wall_length"])) if peri else 5.0,
                           floor_height=d["floor_height"], wwr=d["wwr"][z["group"]] if peri else 0.0,
                           glass_u=d["glass_u"], glass_shgc=d["glass_shgc"], overhang=d["overhang"], fins=0.0,
                           wall_u=d["wall_u"], wall_mass=d["wall_mass"], wall_absorptance=0.6, roof_u=d["roof_u"],
                           roof_reflectance=d["roof_reflectance"], ach=d["ach"], lpd=d["lpd"], epd=d["epd"],
                           m2_per_person=d["m2_per_person"], oa_factor=1.0, setpoint=d["setpoint"], start=9, end=18, days=5))
            areas.append(z["area"] * mult)
        out.append(dict(label=d["label"], pieces=ps, areas=np.array(areas), full=A["annual"]["full"],
                        exact=A["annual"]["exact"], standard=A["annual"]["standard"]))
    return out


if __name__ == "__main__":
    rows, names, X, Y = load(HERE / "data" / "data.jsonl")
    rng = np.random.default_rng(SEED)
    idx = rng.permutation(len(X))
    test, pool = idx[: len(X) // 5], idx[len(X) // 5:]
    report = {"n_pieces": len(X), "n_test": len(test), "features": names, "curve": {}}
    print(f"{len(X)} pieces, test on {len(test)} unseen pieces")
    for n in (500, 1000, 1500, len(pool)):
        tr = pool[:n]
        for kind in ("trees", "nn"):
            p = fit_predict(X[tr], Y[tr], X[test], kind)
            s = {"annual": score(p[:, 0], Y[test, 0]), "peak": score(p[:, 1], Y[test, 1])}
            report["curve"][f"{kind}_{n}"] = s
            print(f"train {n:5d} {kind:5s}  annual {s['annual']}  peak {s['peak']}", flush=True)

    # whole buildings: the 25 O4 offices, every zone predicted by the model and added up
    best = min(("trees", "nn"), key=lambda k: report["curve"][f"{k}_{len(pool)}"]["annual"]["median_%"])
    blds = o4_buildings()
    Xb = np.array([[features(p)[k] for k in names] for b in blds for p in b["pieces"]])
    pb = fit_predict(X[pool], Y[pool], Xb, best)[:, 0]
    i, res = 0, []
    for b in blds:
        n = len(b["pieces"])
        ml = float((pb[i: i + n] * b["areas"]).sum())
        i += n
        res.append(dict(label=b["label"], ml_vs_full_pct=round(100 * (ml / b["full"] - 1), 1),
                        standard_vs_full_pct=round(100 * (b["standard"] / b["full"] - 1), 1)))
    e = np.array([abs(r["ml_vs_full_pct"]) for r in res])
    report["o4_buildings"] = {"model": best, "median_%": round(float(np.median(e)), 1), "worst_%": round(float(e.max()), 1),
                              "within5": int((e <= 5).sum()), "within10": int((e <= 10).sum()), "n": len(res), "buildings": res}
    print("O4 offices, ML pieces vs full EnergyPlus:", {k: v for k, v in report["o4_buildings"].items() if k != "buildings"})
    for r in res:
        print("  ", r)
    (HERE / "pilot_results.json").write_text(json.dumps(report, indent=1))
