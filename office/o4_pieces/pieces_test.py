"""O4 go/no-go: can a building be worked out from its zones ("pieces") simulated one at a time?

For 20 offices (4 per template, random sizes, rotation, glass, shading, floors):
  FULL      the whole building in EnergyPlus (O3) - the truth
  EXACT     every zone simulated ON ITS OWN (its own shape and size; inside walls adiabatic, no other zones, so no
            shade from other wings and no heat from neighbours), results added up
  STANDARD  one standard room per zone type: a 10 m x 5 m perimeter room facing the zone's direction, or a
            10 m x 10 m core, per floor type; its result per m2 x the zone's real area. This is the "alphabet"
            the ML would learn: the building is described only by zone type, direction and area.
Part A (building physics): ideal AC, so the comparison is about heat to remove, not equipment.
Part B (what the user sees): real AC (split or VRF) + the ECSBC baseline -> MEPI, PES and compliance level,
            FULL vs EXACT pieces.

    python office/o4_pieces/pieces_test.py        (~15-25 min on 32 cores; results cached per building)
"""
import copy
import json
import math
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "o3_full_model"))
sys.path.insert(0, str(HERE.parent / "o2_geometry"))
from geometry import building_zones, group  # noqa: E402
from model import baseline_designs, default_design  # noqa: E402
from run import run  # noqa: E402
from test_geometry import random_case  # noqa: E402

RUNS = HERE / "runs"
CACHE = HERE / "cache"
POOL = ThreadPoolExecutor(30)


# ---------------- the 20 test offices ----------------

def test_designs(n_per_template=4, seed=4):
    rng = random.Random(seed)
    out, counts = [], {}
    while len(out) < 5 * n_per_template:
        t, orient, sizes = random_case(rng)
        if counts.get(t, 0) >= n_per_template:
            continue
        d = default_design(
            template=t, sizes={k: round(v, 1) for k, v in sizes.items()}, orientation=round(orient, 1),
            floors=rng.randint(1, 6), wwr={k: round(rng.uniform(0.15, 0.7), 2) for k in "NESW"},
            glass_u=round(rng.uniform(1.5, 5.8), 2), glass_shgc=round(rng.uniform(0.2, 0.8), 2),
            overhang=rng.choice([0, 0, 0.6, 1.2]), wall_u=round(rng.uniform(0.3, 2.0), 2),
            wall_mass=rng.choice(["light", "medium", "heavy"]), roof_u=round(rng.uniform(0.2, 2.0), 2),
            roof_reflectance=round(rng.uniform(0.2, 0.7), 2), lpd=round(rng.uniform(5, 12), 1),
            system=rng.choice(["split", "vrf"]))
        a = building_zones(t, d["orientation"], d["floors"], **d["sizes"])["footprint_area"] * d["floors"]
        if a > 12000:                      # keep runs quick and the baseline on VRF (chillers need the system layer, later)
            continue
        counts[t] = counts.get(t, 0) + 1
        d["label"] = f"{t}_{counts[t]}"
        out.append(d)
    return out


def good_designs(seed=7):
    """One efficient office per template, so the higher compliance levels (ECSBC+ / Super ECSBC) are tested too."""
    rng = random.Random(seed)
    shapes = [("rectangle", dict(L=50, W=18)), ("L", dict(A1=55, A2=40, d=14)), ("U", dict(L=60, arm=35, d=14)),
              ("courtyard", dict(L=55, W=45, d=14)), ("octagon", dict(D=36))]
    out = []
    for t, sizes in shapes:
        out.append(default_design(
            template=t, sizes=sizes, orientation=round(rng.uniform(0, 360), 1), floors=rng.randint(2, 5),
            wwr={k: round(rng.uniform(0.2, 0.4), 2) for k in "NESW"}, glass_u=round(rng.uniform(1.5, 2.5), 2),
            glass_shgc=round(rng.uniform(0.18, 0.3), 2), overhang=rng.choice([0.6, 0.9, 1.2]),
            wall_u=round(rng.uniform(0.3, 0.5), 2), roof_u=round(rng.uniform(0.15, 0.3), 2), roof_reflectance=0.7,
            lpd=round(rng.uniform(4, 7.5), 1), system=rng.choice(["split", "vrf"]), cop=round(rng.uniform(3.8, 5.0), 2),
            label=f"good_{t}"))
    return out


# ---------------- zones and pieces ----------------

def zones_of(design):
    """(zone name, floor type, multiplier, zone dict) exactly as model.build_idf names them."""
    bz = building_zones(design["template"], design["orientation"], design["floors"], **design["sizes"])
    plan, core = bz["plan"], bz["plan"][-1]
    out = []
    for ftype, mult in bz["floors"]:
        zs = [z for z in plan if z["kind"] == "perimeter"] + ([core] if core["area"] > 1e-3 else [])
        for zi, z in enumerate(zs):
            name = f"{ftype}_{'core' if z['kind'] == 'core' else 'p%d_%s' % (zi, z['group'])}"
            out.append((name, ftype, mult, z))
    return bz, out


def standard_layout(z, ftype, mult):
    """A standard room for this zone type. Returns (layout, zone name, its floor area incl. multiplier)."""
    if z["kind"] == "core":
        sq = [(0, 0), (10, 0), (10, 10), (0, 10)]
        piece = {"kind": "core", "area": 100.0, "polygon": sq, "holes": []}
        return ([piece], [(ftype, mult)]), f"{ftype}_core", 100.0 * mult
    az = math.radians(z["facing"])
    n = (math.sin(az), math.cos(az))                    # outward normal (x east, y north)
    t = (-n[1], n[0])                                   # wall direction with the room on the left
    p, q = (0.0, 0.0), (10 * t[0], 10 * t[1])
    wq, wp = (q[0] - 5 * n[0], q[1] - 5 * n[1]), (-5 * n[0], -5 * n[1])
    piece = {"kind": "perimeter", "facing": z["facing"], "group": group(z["facing"]), "wall_length": 10.0,
             "area": 50.0, "polygon": [p, q, wq, wp]}
    dummy_core = {"kind": "core", "area": 0.0, "polygon": [wp, wq], "holes": []}
    return ([piece, dummy_core], [(ftype, mult)]), f"{ftype}_p0_{piece['group']}", 50.0 * mult


def _run(design, tag, **build):
    return run(design, RUNS / tag, keep="none", **build)


def ideal_runs(design):
    """Part A: hourly building cooling load from FULL, EXACT pieces and STANDARD pieces."""
    d = {**copy.deepcopy(design), "system": "ideal"}
    bz, zl = zones_of(d)
    lab = design["label"]
    full = POOL.submit(_run, d, f"{lab}_A_full")
    exact = {zn: POOL.submit(_run, d, f"{lab}_A_x_{zn}", only={zn}) for zn, *_ in zl}
    std = {}
    for zn, ftype, mult, z in zl:
        lay, sname, sarea = standard_layout(z, ftype, mult)
        std[zn] = (POOL.submit(_run, d, f"{lab}_A_s_{zn}", only={sname}, layout=lay), sname, sarea)
    full = full.result()["hourly_cooling_kwh"]
    zone_area = {zn: z["area"] * mult for zn, ftype, mult, z in zl}
    out = {"zones": {}}
    tot = {"full": [0.0] * 8760, "exact": [0.0] * 8760, "standard": [0.0] * 8760}
    for zn, *_ in zl:
        f = full[zn.upper()]
        x = exact[zn].result()["hourly_cooling_kwh"][zn.upper()]
        fut, sname, sarea = std[zn]
        s = [v * zone_area[zn] / sarea for v in fut.result()["hourly_cooling_kwh"][sname.upper()]]
        for k, series in (("full", f), ("exact", x), ("standard", s)):
            tot[k] = [a + b for a, b in zip(tot[k], series)]
        out["zones"][zn] = {"area": zone_area[zn], "full": sum(f), "exact": sum(x), "standard": sum(s)}
    out["annual"] = {k: sum(v) for k, v in tot.items()}
    out["peak"] = {k: max(v) for k, v in tot.items()}
    out["monthly"] = {k: monthly(v) for k, v in tot.items()}
    out["floor_area"] = bz["footprint_area"] * design["floors"]
    return out


def monthly(h):
    days = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    out, i = [], 0
    for d in days:
        out.append(sum(h[i: i + 24 * d]))
        i += 24 * d
    return out


def compliance_runs(design):
    """Part B: MEPI, PES and level, FULL vs EXACT pieces, for the proposed design and the 4 baseline rotations."""
    variants = [design] + baseline_designs(design)
    res = {}
    futs = {}
    for v in variants:
        _, zl = zones_of(v)
        futs[v["label"]] = (POOL.submit(_run, v, f"{design['label']}_B_{v['label']}_full"),
                            [POOL.submit(_run, v, f"{design['label']}_B_{v['label']}_x_{zn}", only={zn}) for zn, *_ in zl])
    for lab, (full, pieces) in futs.items():
        f = full.result()
        ps = [p.result() for p in pieces]
        res[lab] = {"full_mepi": f["mepi"], "pieces_mepi": sum(p["electricity_kwh"] for p in ps) / f["floor_area"],
                    "full_unmet": f["unmet_cooling_hours"]}
    out = {"variants": res}
    for k in ("full", "pieces"):
        base = sum(res[f"baseline_{r}"][f"{k}_mepi"] for r in (0, 90, 180, 270)) / 4
        prop = res[design["label"]][f"{k}_mepi"]
        pes = 100 * (base - prop) / base
        out[k] = {"mepi": prop, "baseline_mepi": base, "pes": pes,
                  "level": "Super ECSBC" if pes >= 25 else "ECSBC+" if pes >= 15 else "ECSBC" if prop <= base else "does not comply"}
    return out


def building(design):
    CACHE.mkdir(exist_ok=True)
    f = CACHE / f"{design['label']}.json"
    if f.exists():
        return json.loads(f.read_text())
    r = {"design": design, "A": ideal_runs(design), "B": compliance_runs(design)}
    f.write_text(json.dumps(r, indent=1))
    print("done", design["label"], flush=True)
    return r


if __name__ == "__main__":
    designs = test_designs() + good_designs()
    with ThreadPoolExecutor(4) as ex:                  # 4 buildings at a time; their runs share the 30-run pool
        results = list(ex.map(building, designs))
    (HERE / "results.json").write_text(json.dumps(results, indent=1))
    print("all", len(results), "buildings done")
