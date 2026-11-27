"""
Inputs and EnergyPlus results -> the tables the model trains on.

features(x): the 23 inputs (choices as numbers) plus physics helpers computed from the same geometry the
  simulation uses: heat-loss coefficients (U x area) of walls, roof, glass and air, sun-catching glass area
  facing N/E/S/W, people and lights per m². Trees learn faster from these than from raw inputs alone.
targets(x, r): what the model predicts. Energy and heat are per m² of floor, so one model fits 60 and 500 m².
"""
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from spec import INPUTS, spec_from_inputs
from make_idf import geometry  # sim/ is on the path via spec

FACADES = ["end_a", "side_a", "end_b", "side_b"]
CHOICE_CODES = {k: {c: i for i, c in enumerate(v)} for k, v in INPUTS.items()
                if isinstance(v, list) and not all(isinstance(c, int) for c in v)}
CATEGORICAL = list(CHOICE_CODES)  # shading, cooling, ac_hours

TARGETS = ([f"cooling_m{m}" for m in range(1, 13)] + ["cooling_year", "heating_year", "fans_year",
           "comfort_pct", "too_hot_pct", "peak_w_m2", "max_indoor_c", "gain_roof", "gain_air", "gain_window_conduction"]
           + [f"wall_{f}" for f in FACADES] + [f"window_solar_{f}" for f in FACADES])
PER_M2 = [t for t in TARGETS if t not in ("comfort_pct", "too_hot_pct", "max_indoor_c", "peak_w_m2")]
# learned as log(1 + value): errors then scale with the value (percentage accuracy), as B4 showed is needed
LOG_TARGETS = PER_M2 + ["peak_w_m2"]


def features(x: dict) -> dict:
    s = spec_from_inputs(x)
    g = geometry(s)
    area, fp = x["area"], x["area"] / x["floors"]
    f = {k: (CHOICE_CODES[k][v] if k in CHOICE_CODES else v) for k, v in x.items()}
    f["chajja_depth"] = x["chajja_depth"] if x["shading"] == "overhang" else 0.0  # only used with a chajja
    f["setpoint"] = s["setpoint"] if s["setpoint"] is not None else np.nan       # no AC: no setpoint
    f["ac_hours"] = CHOICE_CODES["ac_hours"][x["ac_hours"]] if x["cooling"] != "nv" else np.nan  # no AC
    win = {fa["name"]: fa["window_area"] for fa in g["facades"]}
    opaque = sum(fa["length"] * fa["height"] for fa in g["facades"]) - sum(win.values())
    f.update({
        "footprint": fp, "length": s["length"], "width": s["width"], "height": g["height"],
        "envelope_per_m2": (opaque + sum(win.values()) + fp) / area,
        "ua_wall_per_m2": x["wall_u"] * opaque / area,
        "ua_glass_per_m2": x["glass_u"] * sum(win.values()) / area,
        "ua_roof_per_m2": x["roof_u"] * fp / area,
        "ua_air_per_m2": 0.33 * x["ach"] * fp * g["height"] / area,
        "glass_per_m2": sum(win.values()) / area,
        "people_per_100m2": 100 * x["occupants"] / area,
    })
    for d, a in (("n", 0), ("e", 90), ("s", 180), ("w", 270)):  # sun-catching glass facing each direction
        f[f"solar_glass_{d}_per_m2"] = sum(win[fa["name"]] * x["glass_shgc"] * max(0.0, math.cos(math.radians(fa["azimuth"] - a)))
                                           for fa in g["facades"]) / area
    for fa in g["facades"]:  # where each named facade points (sin/cos so 359° is next to 1°)
        f[f"{fa['name']}_az_sin"], f[f"{fa['name']}_az_cos"] = math.sin(math.radians(fa["azimuth"])), math.cos(math.radians(fa["azimuth"]))
    return f


def targets(x: dict, r: dict) -> dict:
    area, m = x["area"], r["monthly_kwh"]
    t = {f"cooling_m{i + 1}": v for i, v in enumerate(m["cooling_load"])}
    t.update({"cooling_year": sum(m["cooling_load"]), "heating_year": sum(m["heating_load"]), "fans_year": sum(m["fans"]),
              "comfort_pct": r["comfort_pct"], "too_hot_pct": r["too_hot_pct"],
              "peak_w_m2": 1000 * r["peak_cooling_kw"] / area, "max_indoor_c": r["max_indoor_c"],
              "gain_roof": r["heat_gains_kwh"]["roof"], "gain_air": r["heat_gains_kwh"]["air"],
              "gain_window_conduction": r["heat_gains_kwh"]["windows_conduction"]})
    for fa in FACADES:
        t[f"wall_{fa}"] = r["facade_gains_kwh"][fa]["wall"]
        t[f"window_solar_{fa}"] = r["facade_gains_kwh"][fa]["window_solar"]
    return {k: (v / area if k in PER_M2 else v) for k, v in t.items()}


def load(results_path: Path) -> tuple:
    """(ids, inputs, X features, Y targets) from a run_samples results file; last successful run per id wins."""
    rows = {}
    for line in Path(results_path).read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if "error" not in r:
            rows[r["id"]] = r
    rows = list(rows.values())
    X = pd.DataFrame([features(r["inputs"]) for r in rows])
    Y = pd.DataFrame([targets(r["inputs"], r["results"]) for r in rows])
    return [r["id"] for r in rows], [r["inputs"] for r in rows], X, Y
