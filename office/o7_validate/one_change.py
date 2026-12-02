"""One change at a time: does the fast method get the SIZE of each heat gain / loss effect right?

20 new offices (seed 77). For each: the base design + 13 versions with ONE input changed (glass, walls, roof, shading,
orientation, internal gains, setpoint...). Cooling load (ideal AC = pure building physics) from full EnergyPlus and
from the fast method. Compare the change in cooling (changed - base), not just the totals.

    python office/o7_validate/one_change.py run       # 20 x 14 EnergyPlus runs (resumable, cached)
    python office/o7_validate/one_change.py report    # -> one_change.json, numbers for REPORT.md
"""
import json
import statistics as st
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "o3_full_model"))
from run import run  # noqa: E402
from validate import offices  # noqa: E402

CACHE = HERE / "cache_one_change"
DAYS = np.array([31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])

# each change moves one input to the other end of its usual range (all inside the training ranges)
CHANGES = {
    "glass_shgc":       lambda d: {"glass_shgc": 0.25 if d["glass_shgc"] > 0.45 else 0.65},
    "glass_u":          lambda d: {"glass_u": 1.8 if d["glass_u"] > 3.5 else 5.0},
    "wwr":              lambda d: {"wwr": {k: 0.25 if np.mean(list(d["wwr"].values())) > 0.45 else 0.6 for k in "NESW"}},
    "wall_u":           lambda d: {"wall_u": 0.4 if d["wall_u"] > 1.0 else 1.6},
    "wall_colour":      lambda d: {"wall_absorptance": 0.3 if d["wall_absorptance"] > 0.55 else 0.8},
    "wall_mass":        lambda d: {"wall_mass": "light" if d["wall_mass"] == "heavy" else "heavy"},
    "roof_u":           lambda d: {"roof_u": 0.25 if d["roof_u"] > 1.0 else 1.8},
    "roof_reflectance": lambda d: {"roof_reflectance": 0.7 if d["roof_reflectance"] < 0.45 else 0.25},
    "overhang":         lambda d: {"overhang": 0.0 if d["overhang"] > 0 else 1.2},
    "fins":             lambda d: {"fins": 0.0 if d["fins"] > 0 else 0.6},
    "orientation_+90":  lambda d: {"orientation": (d["orientation"] + 90) % 360},
    "lighting":         lambda d: {"lpd": 5.0 if d["lpd"] > 8 else 11.0},
    "setpoint":         lambda d: {"setpoint": 26 if d["setpoint"] <= 24 else 23},
}


def cases():
    out = []
    for i, d in enumerate(offices(n_random=20, n_good=0, seed=77)):
        base = {**d, "system": "ideal", "label": f"s{i:03d}_{d['template']}"}
        out.append({**base, "label": base["label"] + "__base"})
        for name, ch in CHANGES.items():
            out.append({**base, **ch(base), "label": base["label"] + "__" + name})
    return out


def full_cooling(d):
    r = run(d, HERE / "runs" / d["label"], keep="none")
    h = np.sum(list(r["hourly_cooling_kwh"].values()), axis=0) / r["floor_area"]
    edges = np.cumsum([0, *(24 * DAYS)])
    prof = np.array([h[edges[m]: edges[m + 1]].reshape(-1, 24).mean(axis=0) * 1000 for m in range(12)])
    return {"cooling": float(h.sum()), "day_peak": float(prof.max())}


def one(d):
    f = CACHE / f"{d['label']}.json"
    if f.exists():
        return
    import fast                                    # loads the trained model
    c = fast.cooling_picture(d)
    rec = {"design": d, "full": full_cooling(d), "fast": {"cooling": c["cooling"], "day_peak": float(c["profile"].max())}}
    CACHE.mkdir(exist_ok=True)
    f.write_text(json.dumps(rec, indent=1, default=float))
    print("done", d["label"], flush=True)


def report():
    R = {f.stem: json.loads(f.read_text()) for f in CACHE.glob("*.json")}
    bases = {k.split("__")[0]: v for k, v in R.items() if k.endswith("__base")}
    out = {"n_offices": len(bases), "changes": {}}
    for name in CHANGES:
        rows = []
        for b, base in bases.items():
            r = R.get(f"{b}__{name}")
            if not r:
                continue
            df = r["full"]["cooling"] - base["full"]["cooling"]       # effect in EnergyPlus, kWh/m2 per year
            dm = r["fast"]["cooling"] - base["fast"]["cooling"]       # effect in the fast method
            rows.append((df, dm, base["full"]["cooling"]))
        df, dm, bf = (np.array(x) for x in zip(*rows))
        big = np.abs(df) > 0.01 * bf                                  # effects of at least 1% of the building's cooling
        out["changes"][name] = {
            "n": len(rows),
            "avg_effect_full_kwh_m2": round(float(np.mean(np.abs(df))), 2),
            "avg_effect_fast_kwh_m2": round(float(np.mean(np.abs(dm))), 2),
            "avg_effect_full_%": round(float(np.mean(np.abs(df) / bf) * 100), 1),
            "same_direction": f"{int(np.sum(np.sign(df[big]) == np.sign(dm[big])))}/{int(big.sum())}",
            "effect_size_error_median_%": round(float(np.median(np.abs(dm[big] / df[big] - 1)) * 100), 1) if big.any() else None,
            "abs_error_median_kwh_m2": round(float(np.median(np.abs(dm - df))), 2),
            "abs_error_as_%_of_cooling": round(float(np.median(np.abs(dm - df) / bf) * 100), 2)}
    tot = [abs(v["fast"]["cooling"] / v["full"]["cooling"] - 1) * 100 for v in R.values()]
    out["all_versions_cooling_error"] = {"n": len(tot), "median_%": round(st.median(tot), 2), "worst_%": round(max(tot), 2)}
    (HERE / "one_change.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    if sys.argv[1] == "run":
        def safe(d):
            try:
                one(d)
            except Exception as e:                  # log and keep going; missing ones are left out of the report
                print("FAILED", d["label"], str(e)[:300], flush=True)

        with ThreadPoolExecutor(28) as ex:
            list(ex.map(safe, cases()))
        print("all done")
    else:
        report()
