"""O5: the "piece" - one zone simulated on its own - and a sampler that draws thousands of different pieces.

A piece is described by the numbers in INPUTS (nothing about the building's shape). The ML learns
piece -> cooling per m2. A building = its zones turned into pieces (o2 geometry), results x area, added up (O4).

    python office/o5_pilot/pieces.py 3000        -> simulate 3,000 random pieces into office/o5_pilot/data/
"""
import json
import math
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from scipy.stats import qmc

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "o3_full_model"))
sys.path.insert(0, str(HERE.parent / "o2_geometry"))
from geometry import group  # noqa: E402
from model import default_design  # noqa: E402
from run import run  # noqa: E402

FLOORS = ("ground", "middle", "top", "single")
MASS = ("light", "medium", "heavy")
DAYS = (5, 5.5, 6)
# continuous inputs and their ranges (they include the ECSBC baseline values, so one model serves both)
INPUTS = {
    "facing": (0, 360),            # direction the wall faces, deg (perimeter only)
    "depth": (2.5, 5.0),           # zone floor area / wall length, m: 5 for a straight strip, less near corners
    "floor_height": (3.0, 4.5),
    "wwr": (0.10, 0.90),
    "glass_u": (1.2, 5.8), "glass_shgc": (0.15, 0.85),
    "overhang": (0.0, 2.0), "fins": (0.0, 1.0),
    "wall_u": (0.2, 2.5), "wall_absorptance": (0.2, 0.9),
    "roof_u": (0.2, 2.5), "roof_reflectance": (0.1, 0.8),
    "ach": (0.1, 1.0),
    "lpd": (3, 14), "epd": (5, 25), "m2_per_person": (4, 25), "oa_factor": (0.5, 2.0),
    "setpoint": (22, 27),
    "start": (7, 10), "end": (17, 22),
}
CHOICES = {"kind": ("perimeter", "core"), "floor": FLOORS, "wall_mass": MASS, "days": DAYS}
CORE_SHARE = 0.2


def sample(n, seed=0):
    """Latin hypercube over the continuous inputs (even coverage of every range), random choices for the rest."""
    lhs = qmc.LatinHypercube(d=len(INPUTS) + len(CHOICES), seed=seed).random(n)
    out = []
    for i, row in enumerate(lhs):
        p = {k: lo + (hi - lo) * u for (k, (lo, hi)), u in zip(INPUTS.items(), row)}
        u = row[len(INPUTS):]
        p["kind"] = "core" if u[0] < CORE_SHARE else "perimeter"
        p["floor"] = FLOORS[int(u[1] * len(FLOORS))]
        p["wall_mass"] = MASS[int(u[2] * len(MASS))]
        p["days"] = DAYS[int(u[3] * len(DAYS))]
        p["start"], p["end"] = round(p["start"]), round(p["end"])      # whole hours
        p["id"] = f"p{seed}_{i:05d}"
        out.append(p)
    return out


def piece_design(p):
    """(design, layout, zone name, floor area) for one piece: a 10 m wide room with one outside wall, or a 10 x 10 m core."""
    d = default_design(
        floors=1 if p["floor"] == "single" else 3, floor_height=p["floor_height"],
        wwr={k: p["wwr"] for k in "NESW"}, glass_u=p["glass_u"], glass_shgc=p["glass_shgc"],
        overhang=p["overhang"], fins=p["fins"], wall_u=p["wall_u"], wall_mass=p["wall_mass"],
        wall_absorptance=p["wall_absorptance"], roof_u=p["roof_u"], roof_reflectance=p["roof_reflectance"], ach=p["ach"],
        lpd=p["lpd"], epd=p["epd"], m2_per_person=p["m2_per_person"],
        oa_per_person=2.5 * p["oa_factor"], oa_per_area=0.3 * p["oa_factor"],
        setpoint=p["setpoint"], start=p["start"], end=p["end"], days=p["days"], system="ideal", label=p["id"])
    if p["kind"] == "core":
        sq = [(0, 0), (10, 0), (10, 10), (0, 10)]
        return d, ([{"kind": "core", "area": 100.0, "polygon": sq, "holes": []}], [(p["floor"], 1)]), f"{p['floor']}_core", 100.0
    az = math.radians(p["facing"])
    n = (math.sin(az), math.cos(az))                     # outward normal (x east, y north)
    t = (-n[1], n[0])                                    # along the wall, room on the left
    w, dep = 10.0, p["depth"]
    a, b = (0.0, 0.0), (w * t[0], w * t[1])
    zone = {"kind": "perimeter", "facing": p["facing"], "group": group(p["facing"]), "wall_length": w,
            "area": w * dep, "polygon": [a, b, (b[0] - dep * n[0], b[1] - dep * n[1]), (a[0] - dep * n[0], a[1] - dep * n[1])]}
    dummy_core = {"kind": "core", "area": 0.0, "polygon": [zone["polygon"][3], zone["polygon"][2]], "holes": []}
    return d, ([zone, dummy_core], [(p["floor"], 1)]), f"{p['floor']}_p0_{zone['group']}", w * dep


def targets(hourly, area):
    """What the ML learns, per m2 of floor: yearly and monthly cooling (kWh/m2), peak (W/m2), typical day per month (W/m2)."""
    h = np.asarray(hourly) / area                         # kWh/m2 per hour
    days = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    edges = np.cumsum([0] + [24 * d for d in days])
    monthly = [float(h[edges[m]: edges[m + 1]].sum()) for m in range(12)]
    profile = [list(map(float, h[edges[m]: edges[m + 1]].reshape(-1, 24).mean(axis=0) * 1000)) for m in range(12)]
    return {"annual": float(h.sum()), "monthly": monthly, "peak_w": float(h.max() * 1000), "day_profile_w": profile}


def simulate(p, folder):
    d, layout, zname, area = piece_design(p)
    try:
        r = run(d, folder / "runs" / p["id"], keep="none", only={zname}, layout=layout)
    except Exception as e:                       # record and carry on; failures are counted in the report
        return {"inputs": p, "error": str(e)[:500]}
    return {"inputs": p, **targets(r["hourly_cooling_kwh"][zname.upper()], area), "seconds": r["seconds"]}


def simulate_many(pieces, folder, workers=30):
    """Simulate pieces in parallel; one JSON line per piece in folder/data.jsonl (skips pieces already done)."""
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / "data.jsonl"
    done = {json.loads(l)["inputs"]["id"] for l in out.open()} if out.exists() else set()
    todo = [p for p in pieces if p["id"] not in done]
    with ThreadPoolExecutor(workers) as ex, out.open("a") as f:
        for i, res in enumerate(ex.map(lambda p: simulate(p, folder), todo), 1):
            f.write(json.dumps(res) + "\n")
            f.flush()
            if i % 250 == 0:
                print(f"{i}/{len(todo)}", flush=True)
    return out


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    simulate_many(sample(n, seed=0), HERE / "data")
