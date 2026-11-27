"""
Training buildings for the surrogate: Latin hypercube sampling over the B1 inputs, kept realistic.

Latin hypercube = each input's range is cut into n equal slices and every slice is used exactly once,
so no region is missed. Realism rules narrow the range of a dependent input instead of rejecting
draws, which keeps the even spread:
  - footprint (area / floors) 30 - 250 m²
  - occupants: between 1 per 150 m² and 1 per 10 m² of floor
  - glass: low U-value glass is double/triple glazed, which caps the SHGC (no U 1.5 with SHGC 0.85)
  - walls under 80 kJ/m²K (light panels) are insulated panels: U-value at most 1.0

Usage:  .venv/Scripts/python surrogate/sample.py --n 2000 --seed 1     -> surrogate/samples/lhs_2000_s1.jsonl
        add --cooling-weights 0.6,0.25,0.15 to draw more AC buildings (ac, mixed, nv; B4: AC cooling is the
        hardest output to learn) -> lhs_60000_s2_w.jsonl
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np
from scipy.stats import qmc

from spec import FOOTPRINT_M2, INPUTS

HERE = Path(__file__).resolve().parent
NAMES = list(INPUTS)  # one Latin hypercube dimension per input
M2_PER_PERSON = (10, 150)  # crowded flat .. large villa for a family of 3-4
LIGHT_WALL_C, LIGHT_WALL_MAX_U = 80, 1.0


def shgc_max(u: float) -> float:
    """Highest realistic SHGC for a glass U-value: low-e double/triple < 2.2, double clear < 3.5, single above."""
    return 0.62 if u < 2.2 else 0.78 if u < 3.5 else INPUTS["glass_shgc"][1]


def occupant_range(area: float) -> tuple:
    lo, hi = INPUTS["occupants"][0], INPUTS["occupants"][-1]
    return max(lo, math.ceil(area / M2_PER_PERSON[1])), min(hi, math.floor(area / M2_PER_PERSON[0]))


def area_range(floors: int) -> tuple:
    return max(INPUTS["area"][0], FOOTPRINT_M2[0] * floors), min(INPUTS["area"][1], FOOTPRINT_M2[1] * floors)


def problems(x: dict) -> list:
    """Why a building is outside the training ranges or unrealistic (empty = fine)."""
    bad = []
    for k, v in INPUTS.items():
        if isinstance(v, list) and x[k] not in v:
            bad.append(f"{k}={x[k]} not one of {v}")
        elif isinstance(v, tuple) and not v[0] - 1e-9 <= x[k] <= v[1] + 1e-9:
            bad.append(f"{k}={x[k]:.3g} outside {v}")
    lo, hi = area_range(x["floors"])
    if not lo - 1e-9 <= x["area"] <= hi + 1e-9:
        bad.append(f"footprint {x['area'] / x['floors']:.0f} m² outside {FOOTPRINT_M2}")
    lo, hi = occupant_range(x["area"])
    if not lo <= x["occupants"] <= hi:
        bad.append(f"{x['occupants']} occupants in {x['area']:.0f} m² (allowed {lo}-{hi})")
    if x["glass_shgc"] > shgc_max(x["glass_u"]) + 1e-9:
        bad.append(f"glass U {x['glass_u']:.2f} with SHGC {x['glass_shgc']:.2f} does not exist")
    if x["wall_heat_capacity"] < LIGHT_WALL_C and x["wall_u"] > LIGHT_WALL_MAX_U + 1e-9:
        bad.append(f"light wall ({x['wall_heat_capacity']:.0f} kJ/m²K) with U {x['wall_u']:.2f}: uninsulated panel")
    return bad


def from_unit(u: np.ndarray, cooling_weights=None) -> dict:
    """One point of the unit hypercube -> one building. cooling_weights: shares of ac, mixed, nv (default equal)."""
    p = dict(zip(NAMES, u))
    pick = lambda k: INPUTS[k][min(int(p[k] * len(INPUTS[k])), len(INPUTS[k]) - 1)]
    span = lambda k, lo, hi: lo + p[k] * (hi - lo)
    x = {k: pick(k) if isinstance(v, list) else span(k, *v) for k, v in INPUTS.items()}
    if cooling_weights:
        x["cooling"] = INPUTS["cooling"][int(np.searchsorted(np.cumsum(cooling_weights), p["cooling"] * sum(cooling_weights), side="right"))]
    x["area"] = span("area", *area_range(x["floors"]))
    x["glass_shgc"] = span("glass_shgc", INPUTS["glass_shgc"][0], shgc_max(x["glass_u"]))
    if x["wall_heat_capacity"] < LIGHT_WALL_C:
        x["wall_u"] = span("wall_u", INPUTS["wall_u"][0], LIGHT_WALL_MAX_U)
    lo, hi = occupant_range(x["area"])
    x["occupants"] = min(hi, lo + int(p["occupants"] * (hi - lo + 1)))
    return {k: round(v, 4) if isinstance(v, float) else v for k, v in x.items()}


def sample(n: int, seed: int, cooling_weights=None) -> list:
    unit = qmc.LatinHypercube(d=len(NAMES), seed=seed).random(n)
    xs = [from_unit(u, cooling_weights) for u in unit]
    for x in xs:
        assert not problems(x), problems(x)
    return xs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, required=True)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--cooling-weights", type=lambda v: [float(w) for w in v.split(",")])
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    out = a.out or HERE / "samples" / f"lhs_{a.n}_s{a.seed}{'_w' if a.cooling_weights else ''}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for i, x in enumerate(sample(a.n, a.seed, a.cooling_weights)):
            f.write(json.dumps({"id": f"lhs{a.seed}_{i:06d}", "inputs": x}) + "\n")
    print(f"Wrote {a.n} buildings to {out}")


if __name__ == "__main__":
    main()
