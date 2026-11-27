"""
B2 checks for the flexible model builder (sim/make_idf.py + surrogate/spec.py).

  0. Stage 1 unchanged: all 20,736 game models and geometries are byte-identical to before the refactor
  1. Geometry: for 2,000 random buildings, floor area, window ratios, U-values and heat capacity
     come out exactly as asked (no EnergyPlus needed)
  2. Stage 1 via the new inputs: 50 game designs described by the 23 surrogate inputs (walls become a
     uniform layer with the same U and heat capacity) vs the exact game table, fast settings
  3. Random buildings: 200 random buildings run in EnergyPlus (accurate settings) without errors

Usage:  .venv/Scripts/python surrogate/b2_builder/check_builder.py [--workers 30] [--skip-identity]
Writes  surrogate/b2_builder/results.json
"""
import argparse
import hashlib
import json
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "sim"))
sys.path.insert(0, str(ROOT / "surrogate"))
import inputs as I  # noqa: E402
from export_table import COLUMNS  # noqa: E402
from make_idf import CHOICES, building_geometry, design_from_index, geometry, index_of, make_idf  # noqa: E402
from simulate import run_spec  # noqa: E402
from spec import INPUTS, ROOF_R_SURFACES, WALL_R_SURFACES, inputs_from_design, random_inputs, spec_from_inputs  # noqa: E402

RUNS = HERE / "runs"
# sha1 over the per-design sha1s of (fast IDF + accurate IDF + geometry JSON), taken before the B2 refactor
STAGE1_FINGERPRINT = "2752b9df3f5fa808a29965b268f5dbc429ecfaea"


def stage1_fingerprint() -> str:
    per = []
    for i in range(I.combination_count()):
        d = design_from_index(i)
        blob = make_idf(d) + make_idf(d, settings="accurate") + json.dumps(building_geometry(d), sort_keys=True)
        per.append(hashlib.sha1(blob.encode()).hexdigest())
    return hashlib.sha1("".join(per).encode()).hexdigest()


def check_geometry(x: dict) -> list:
    """Problems found in the spec/geometry of one input set (empty = all good)."""
    s = spec_from_inputs(x)
    g = geometry(s)
    bad = []
    close = lambda a, b, tol=1e-6: abs(a - b) <= tol * max(1, abs(b))
    if not close(s["length"] * s["width"] * s["floors"], x["area"]):
        bad.append("floor area")
    if not s["length"] >= s["width"] or not close(s["length"] / s["width"], x["aspect"]):
        bad.append("aspect")
    for fa in g["facades"]:
        dirs = {"N": 0, "E": 90, "S": 180, "W": 270}
        dist = {k: min(abs(fa["azimuth"] - a), 360 - abs(fa["azimuth"] - a)) for k, a in dirs.items()}
        nearest = [k for k, d in dist.items() if d - min(dist.values()) < 1e-6]
        if not any(close(fa["wwr"], x[f"wwr_{k.lower()}"]) for k in nearest):
            bad.append(f"{fa['name']} takes the window ratio of a direction it does not face")
        if not close(fa["window_area"], fa["wwr"] * fa["length"] * fa["height"], 1e-3):
            bad.append(f"{fa['name']} window area")
        if any(w["x0"] <= 0 or w["x0"] + w["w"] >= fa["length"] for w in fa["windows"]):
            bad.append(f"{fa['name']} windows do not fit")
    k, rho, cp, _ = s["materials"]["wall_core"]
    t = s["wall_layers"][0][1]
    if not close(1 / (WALL_R_SURFACES + t / k), x["wall_u"]) or not close(rho * cp * t / 1000, x["wall_heat_capacity"]):
        bad.append("wall U / heat capacity")
    if not close(I.u_value(s["roof_layers"], ROOF_R_SURFACES), x["roof_u"]) and x["roof_u"] < 3.25:
        bad.append("roof U")
    return bad


def run_one(job):
    name, x, settings = job
    try:
        r = run_spec(spec_from_inputs(x), RUNS / name, settings=settings, label=name)
        return {"name": name, "inputs": x, "cooling_kwh": sum(r["monthly_kwh"]["cooling_load"]),
                "comfort_pct": r["comfort_pct"], "peak_kw": r["peak_cooling_kw"], "max_indoor_c": r["max_indoor_c"],
                "seconds": r["seconds"], "warnings": r["warnings"], "error": None}
    except Exception as e:  # report every failure, keep going
        return {"name": name, "inputs": x, "error": str(e)[:300]}


def stage1_designs(n=50, seed=50):
    rng = random.Random(seed)
    rows = sorted(rng.sample(range(I.combination_count()), n))
    for k, c in CHOICES.items():
        assert set(c) <= {design_from_index(r)[k] for r in rows}, f"seed {seed} misses a choice of {k}"
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=30)
    ap.add_argument("--skip-identity", action="store_true")
    args = ap.parse_args()
    out = {}

    if not args.skip_identity:
        fp = stage1_fingerprint()
        out["stage1_identical"] = fp == STAGE1_FINGERPRINT
        print(f"0. Stage 1 models unchanged: {'PASS' if out['stage1_identical'] else 'FAIL'}")

    rng = random.Random(2)
    problems = [(i, p) for i in range(2000) for p in check_geometry(random_inputs(rng))]
    out["geometry_problems"] = problems[:20]
    print(f"1. Geometry of 2,000 random buildings: {'PASS' if not problems else f'FAIL {problems[:5]}'}")

    meta = json.loads((ROOT / "game/data/blr.json").read_text(encoding="utf-8"))
    table = np.fromfile(ROOT / "game/data/blr.bin", dtype="<u2").reshape(meta["rows"], len(COLUMNS)) * np.array(meta["scales"])
    rows = stage1_designs()
    jobs = [(f"s1_{r}", inputs_from_design(design_from_index(r)), "fast") for r in rows]
    rng = random.Random(200)
    jobs += [(f"rnd_{i}", random_inputs(rng), "accurate") for i in range(200)]
    with ProcessPoolExecutor(args.workers) as ex:
        res = list(ex.map(run_one, jobs))
    s1, rnd = res[:len(rows)], res[len(rows):]

    cmp = []
    for row, r in zip(rows, s1):
        t = table[row]
        d = design_from_index(row)
        cool_ref = t[:12].sum()
        cmp.append({"row": row, "wall": d["wall"], "cooling": d["cooling"], "error": r["error"],
                    "cooling_pct": 100 * (r["cooling_kwh"] - cool_ref) / cool_ref if cool_ref > 1 else 0.0,
                    "cooling_kwh_diff": r["cooling_kwh"] - cool_ref,
                    "comfort_pts": r["comfort_pct"] - t[COLUMNS.index("comfort_pct")],
                    "peak_pct": 100 * (r["peak_kw"] - t[COLUMNS.index("peak_cooling_kw")]) / max(t[COLUMNS.index("peak_cooling_kw")], 1e-9)
                    if t[COLUMNS.index("peak_cooling_kw")] > 0.01 else 0.0})
    out["stage1_via_inputs"] = cmp
    print("2. Stage 1 designs through the new inputs vs the game table (fast settings)")
    for wall in CHOICES["wall"]:
        c = [x for x in cmp if x["wall"] == wall and not x["error"]]
        ac = [x for x in c if x["cooling"] != "nv"]
        print(f"   {wall:13s} n={len(c):2d}  cooling worst {max((abs(x['cooling_pct']) for x in ac), default=0):5.2f} % "
              f"(mean {np.mean([x['cooling_pct'] for x in ac]) if ac else 0:+5.2f})  "
              f"comfort worst {max(abs(x['comfort_pts']) for x in c):4.2f} pts  "
              f"peak worst {max((abs(x['peak_pct']) for x in ac), default=0):5.2f} %")
    errs = [x for x in cmp if x["error"]]
    if errs:
        print(f"   ERRORS: {errs[:3]}")
    # gate: yearly cooling within 0.5 % or 100 kWh (mixed mode cools so little that % alone misleads), comfort within 0.5 pts
    fails = [x for x in cmp if x["error"] or (abs(x["cooling_pct"]) > 0.5 and abs(x["cooling_kwh_diff"]) > 100)
             or abs(x["comfort_pts"]) > 0.5]
    out["stage1_gate_pass"] = not fails
    print(f"   gate (cooling within 0.5 % or 100 kWh/yr, comfort within 0.5 pts): "
          f"{'PASS' if not fails else f'FAIL rows {[x["row"] for x in fails]}'}")

    ok = [r for r in rnd if not r["error"]]
    out["random"] = rnd
    eui = [r["cooling_kwh"] / r["inputs"]["area"] for r in ok]
    print(f"3. Random buildings: {len(ok)}/{len(rnd)} ran without errors (accurate settings)")
    if ok:
        print(f"   cooling load {min(eui):.0f}-{max(eui):.0f} kWh/m²·yr, comfort {min(r['comfort_pct'] for r in ok):.0f}-"
              f"{max(r['comfort_pct'] for r in ok):.0f} %, hottest indoor up to {max(r['max_indoor_c'] for r in ok):.1f} °C, "
              f"run time {np.mean([r['seconds'] for r in ok]):.1f} s avg, warnings up to {max(r['warnings'] for r in ok)}")
    for r in [r for r in rnd if r["error"]][:5]:
        print(f"   {r['name']}: {r['error']}")
    (HERE / "results.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
