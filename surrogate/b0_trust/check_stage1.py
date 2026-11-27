"""
B0 trust check: can we build stage 2 on the stage 1 pipeline and numbers?

For 21 varied stage 1 designs (the developer's draft + 20 random designs covering every choice):
  1. Version:  EnergyPlus 24.2 (fast) vs the game table (made with 26.2, fast)
  2. Settings: fast vs accurate settings, both on 24.2
  3. Heat balance: heat in = heat out over the year (sensible heat), using extra EnergyPlus outputs
     for heat LOST as well as gained. If the books balance, nothing is double counted or missing.
  4. Gross vs net: the game's "where the heat comes from" adds gains only; how big are the losses it leaves out?

Usage:  .venv/Scripts/python surrogate/b0_trust/check_stage1.py [--workers 21]
Writes  surrogate/b0_trust/results.json  and prints a summary.
"""
import argparse
import json
import random
import shutil
import sqlite3
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "sim"))
import inputs as I  # noqa: E402
from export_table import COLUMNS, row_values  # noqa: E402
from make_idf import BASE_DESIGN, CHOICES, building_geometry, index_of, obj  # noqa: E402
from simulate import J_TO_KWH, _annual_by_key, run_design  # noqa: E402

RUNS = HERE / "runs"  # scratch EnergyPlus folders (git-ignored)

BALANCE_VARS = [
    "Surface Inside Face Conduction Heat Transfer Energy",   # signed, every surface
    "Surface Window Heat Gain Energy", "Surface Window Heat Loss Energy",
    "Zone Infiltration Sensible Heat Gain Energy", "Zone Infiltration Sensible Heat Loss Energy",
    "Zone Ventilation Sensible Heat Gain Energy", "Zone Ventilation Sensible Heat Loss Energy",
    "Zone People Sensible Heating Energy", "Zone Lights Total Heating Energy",
    "Zone Electric Equipment Total Heating Energy",
    "Zone Ideal Loads Supply Air Sensible Cooling Energy", "Zone Ideal Loads Supply Air Sensible Heating Energy",
]
EXTRA_IDF = "".join(obj("Output:Variable", "*", v, "RunPeriod") for v in BALANCE_VARS)


def pick_designs(n=20, seed=2026):
    rng = random.Random(seed)
    designs = [dict(BASE_DESIGN)] + [{k: rng.choice(c) for k, c in CHOICES.items()} for _ in range(n)]
    for k, c in CHOICES.items():  # every choice of every option must be tested at least once
        missing = set(c) - {d[k] for d in designs}
        assert not missing, f"seed {seed} misses {k}={missing}; pick another seed"
    return designs


def heat_balance(sql_path, design):
    con = sqlite3.connect(sql_path)
    try:
        a = {v: _annual_by_key(con, v) for v in BALANCE_VARS}
    finally:
        con.close()
    kwh = lambda v, keys=None: sum(x for k, x in a[v].items() if keys is None or k in keys) * J_TO_KWH
    windows = {w["name"].lower() for f in building_geometry(design)["facades"] for w in f["windows"]}
    opaque = set(a[BALANCE_VARS[0]]) - windows
    terms = {
        "opaque_conduction_net": kwh(BALANCE_VARS[0], opaque),  # walls, roof, floors, internal mass
        "windows_net": kwh("Surface Window Heat Gain Energy") - kwh("Surface Window Heat Loss Energy"),
        "air_net": (kwh("Zone Infiltration Sensible Heat Gain Energy") - kwh("Zone Infiltration Sensible Heat Loss Energy")
                    + kwh("Zone Ventilation Sensible Heat Gain Energy") - kwh("Zone Ventilation Sensible Heat Loss Energy")),
        "internal": (kwh("Zone People Sensible Heating Energy") + kwh("Zone Lights Total Heating Energy")
                     + kwh("Zone Electric Equipment Total Heating Energy")),
        "ac_removed": -kwh("Zone Ideal Loads Supply Air Sensible Cooling Energy"),
        "ac_added": kwh("Zone Ideal Loads Supply Air Sensible Heating Energy"),
    }
    heat_in = sum(v for v in terms.values() if v > 0)
    return {"terms_kwh": {k: round(v, 1) for k, v in terms.items()},
            "residual_kwh": round(sum(terms.values()), 1),
            "residual_pct_of_heat_in": round(100 * sum(terms.values()) / heat_in, 2),
            "window_loss_kwh": round(kwh("Surface Window Heat Loss Energy"), 1),
            "walls_roof_air_loss_kwh": round(kwh("Zone Infiltration Sensible Heat Loss Energy")
                                             + kwh("Zone Ventilation Sensible Heat Loss Energy"), 1)}


def check_one(design):
    row = index_of(design)
    work = RUNS / f"{row}_fast"
    fast = run_design(design, work, keep=True, extra_idf=EXTRA_IDF)
    try:
        fast["balance"] = heat_balance(work / "eplusout.sql", design)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    accurate = run_design(design, RUNS / f"{row}_accurate", settings="accurate")
    return {"row": row, "design": design, "fast": fast, "accurate": accurate}


def table_row(row):
    meta = json.loads((ROOT / "game/data/blr.json").read_text(encoding="utf-8"))
    assert meta["columns"] == COLUMNS, "game table columns differ from export_table.py"
    t = np.fromfile(ROOT / "game/data/blr.bin", dtype="<u2").reshape(meta["rows"], len(COLUMNS))
    return t[row] * np.array(meta["scales"]), np.array(meta["scales"]) * 65535


def summarise(results):
    cool = lambda r: sum(r["monthly_kwh"]["cooling_load"])
    gains = lambda r: sum(r["heat_gains_kwh"].values())
    pct = lambda a, b: 100 * (a - b) / b if b else 0.0
    out = {"version": [], "settings": [], "balance": []}
    for res in results:
        f, acc = res["fast"], res["accurate"]
        ref, full_range = table_row(res["row"])
        new = np.array(row_values(f))
        col_err = np.abs(new - ref) / np.maximum(full_range, 1e-9)  # error as % of each column's range
        ref_cool = ref[:12].sum()
        out["version"].append({"row": res["row"], "cooling_pct": pct(cool(f), ref_cool),
                               "comfort_pts": f["comfort_pct"] - ref[COLUMNS.index("comfort_pct")],
                               "peak_pct": pct(f["peak_cooling_kw"], ref[COLUMNS.index("peak_cooling_kw")]),
                               "worst_column": COLUMNS[int(col_err.argmax())],
                               "worst_column_pct_of_range": 100 * float(col_err.max())})
        out["settings"].append({"row": res["row"], "cooling_pct": pct(cool(f), cool(acc)),
                                "comfort_pts": f["comfort_pct"] - acc["comfort_pct"],
                                "peak_pct": pct(f["peak_cooling_kw"], acc["peak_cooling_kw"]),
                                "gains_pct": pct(gains(f), gains(acc))})
        b = f["balance"]
        out["balance"].append({"row": res["row"], "residual_pct": b["residual_pct_of_heat_in"],
                               "game_gross_gains_kwh": round(gains(f)),
                               "sensible_ac_removed_kwh": round(-b["terms_kwh"]["ac_removed"]),
                               "window_loss_kwh": b["window_loss_kwh"]})
    return out


def worst(rows, key):
    return max(rows, key=lambda r: abs(r[key]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=21)
    args = ap.parse_args()
    designs = pick_designs()
    with ProcessPoolExecutor(args.workers) as ex:
        results = list(ex.map(check_one, designs))
    summary = summarise(results)
    (HERE / "results.json").write_text(json.dumps({"summary": summary, "results": results}, indent=1), encoding="utf-8")

    v, s, b = summary["version"], summary["settings"], summary["balance"]
    print(f"{len(results)} designs checked\n")
    print("1. EnergyPlus 24.2 vs game table (26.2), fast settings")
    for k in ["cooling_pct", "comfort_pts", "peak_pct"]:
        w = worst(v, k)
        print(f"   worst {k:12s} {w[k]:+.2f}  (row {w['row']})")
    w = worst(v, "worst_column_pct_of_range")
    print(f"   worst single column: {w['worst_column']} off by {w['worst_column_pct_of_range']:.2f} % of its range (row {w['row']})")
    print("\n2. Fast vs accurate settings (24.2)")
    for k in ["cooling_pct", "comfort_pts", "peak_pct", "gains_pct"]:
        w = worst(s, k)
        print(f"   worst {k:12s} {w[k]:+.2f}  (row {w['row']})   mean {np.mean([r[k] for r in s]):+.2f}")
    print("\n3. Heat balance (sensible heat in - heat out, % of heat in)")
    w = worst(b, "residual_pct")
    print(f"   worst {w['residual_pct']:+.2f} % (row {w['row']})   mean {np.mean([r['residual_pct'] for r in b]):+.2f} %")
    print("\n4. Game's gross gains vs heat the AC actually removes (sensible)")
    for r in b[:5]:
        print(f"   row {r['row']:5d}: gross gains {r['game_gross_gains_kwh']:7,d} kWh, AC removed "
              f"{r['sensible_ac_removed_kwh']:7,d}, heat lost back out through windows {r['window_loss_kwh']:7,.0f}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
