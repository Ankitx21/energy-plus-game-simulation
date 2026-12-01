"""O7: final check of the whole fast method against full EnergyPlus on offices it has never seen.

Per office: FULL = O3 model, proposed + 4 baseline rotations with the real AC system (5 EnergyPlus runs);
            FAST = fast.compliance() (zones -> piece model -> system layer). Compare MEPI, PES, level, ranking.

    python office/o7_validate/validate.py run        # simulate (resumable, cached per office)
    python office/o7_validate/validate.py report     # numbers for REPORT.md
"""
import json
import random
import shutil
import statistics as st
import sys
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "o2_geometry"))
sys.path.insert(0, str(HERE.parent / "o3_full_model"))
from geometry import building_zones  # noqa: E402
from model import default_design  # noqa: E402
from run import compliance as full_compliance  # noqa: E402
from test_geometry import random_case  # noqa: E402

CACHE = HERE / "cache"
SYSTEMS = ("split", "vrf", "chiller_vav", "chiller_fcu")


def offices(n_random=130, n_good=20, seed=2027):
    rng = random.Random(seed)
    out = []
    while len(out) < n_random + n_good:
        good = len(out) >= n_random
        t, orient, sizes = random_case(rng)
        u = rng.uniform
        d = default_design(
            template=t, sizes={k: round(v, 1) for k, v in sizes.items()}, orientation=round(orient, 1),
            floors=rng.randint(1, 10), system=rng.choice(SYSTEMS),
            start=rng.randint(7, 10), end=rng.randint(17, 21), days=rng.choice([5, 5, 5.5, 6]),
            setpoint=rng.choice([23, 24, 24, 25, 26]), wall_mass=rng.choice(["light", "medium", "heavy"]),
            wall_absorptance=round(u(0.25, 0.85), 2), epd=round(u(6, 16), 1), m2_per_person=round(u(8, 20), 1))
        if good:      # efficient designs, so ECSBC+ and Super ECSBC appear
            d.update(wwr={k: round(u(0.2, 0.4), 2) for k in "NESW"}, glass_u=round(u(1.5, 2.6), 2),
                     glass_shgc=round(u(0.18, 0.3), 2), overhang=rng.choice([0.6, 0.9, 1.2]), fins=rng.choice([0, 0.3, 0.6]),
                     wall_u=round(u(0.3, 0.5), 2), roof_u=round(u(0.15, 0.3), 2), roof_reflectance=0.7,
                     lpd=round(u(4, 7.5), 1), cop=None)
        else:
            d.update(wwr={k: round(u(0.15, 0.75), 2) for k in "NESW"}, glass_u=round(u(1.5, 5.8), 2),
                     glass_shgc=round(u(0.2, 0.8), 2), overhang=rng.choice([0, 0, 0.6, 1.2]), fins=rng.choice([0, 0, 0.4]),
                     wall_u=round(u(0.3, 2.0), 2), roof_u=round(u(0.2, 2.0), 2), roof_reflectance=round(u(0.2, 0.7), 2),
                     lpd=round(u(5, 12), 1))
        A = building_zones(t, d["orientation"], d["floors"], **d["sizes"])["footprint_area"] * d["floors"]
        if A > 20000:          # system layer fitted up to 20,000 m2 (above: economizer, ECSBC 6.3.5)
            continue
        d["label"] = f"{'g' if good else 'r'}{len(out):03d}_{t}_{d['system']}"
        out.append(d)
    return out


def one(d):
    f = CACHE / f"{d['label']}.json"
    if f.exists():
        return json.loads(f.read_text())
    from fast import compliance as fast_compliance        # imported here: loads the trained model
    c = full_compliance(d, HERE / "runs" / d["label"], workers=5)
    shutil.rmtree(HERE / "runs" / d["label"], ignore_errors=True)       # results are read; free the disk
    fa = fast_compliance(d)
    p = c["proposed"]
    rec = {"design": d,
           "full": {"mepi": p["mepi"], "baseline_mepi": c["baseline_mepi"], "pes": c["pes"], "level": c["level"],
                    "unmet": p["unmet_cooling_hours"], "end_uses": {k: v / p["floor_area"] for k, v in p["end_uses_kwh"].items()}},
           "fast": {"mepi": fa["proposed"]["mepi"], "baseline_mepi": fa["baseline_mepi"], "pes": fa["pes"], "level": fa["level"],
                    "near_boundary": fa["near_boundary"], "uncertainty_%": fa["proposed"]["uncertainty_%"],
                    "parts": {k: fa["proposed"][k] for k in ("hvac", "lighting", "equipment", "cooling_load")}}}
    CACHE.mkdir(exist_ok=True)
    f.write_text(json.dumps(rec, indent=1, default=float))
    print("done", d["label"], flush=True)
    return rec


def report():
    R = [json.loads(f.read_text()) for f in sorted(CACHE.glob("*.json"))]
    pct = lambda a, b: 100 * (a / b - 1)
    me = [abs(pct(r["fast"]["mepi"], r["full"]["mepi"])) for r in R]
    be = [abs(pct(r["fast"]["baseline_mepi"], r["full"]["baseline_mepi"])) for r in R]
    pe = [abs(r["fast"]["pes"] - r["full"]["pes"]) for r in R]
    same = [r["fast"]["level"] == r["full"]["level"] for r in R]
    near = [r["fast"]["near_boundary"] for r in R]
    out = {"n": len(R),
           "mepi": {"median_%": st.median(me), "p90_%": sorted(me)[int(0.9 * (len(me) - 1))], "worst_%": max(me),
                    "within5": sum(x <= 5 for x in me), "within10": sum(x <= 10 for x in me)},
           "baseline_mepi": {"median_%": st.median(be), "worst_%": max(be), "within5": sum(x <= 5 for x in be)},
           "pes_pp": {"median": st.median(pe), "p90": sorted(pe)[int(0.9 * (len(pe) - 1))], "worst": max(pe),
                      "within3": sum(x <= 3 for x in pe)},
           "level_same": sum(same), "level_same_not_near_boundary": f"{sum(s for s, n in zip(same, near) if not n)}/{sum(not n for n in near)}",
           "near_boundary": sum(near),
           "levels_full": {lv: sum(r["full"]["level"] == lv for r in R) for lv in ("does not comply", "ECSBC", "ECSBC+", "Super ECSBC")},
           "max_unmet_full": max(r["full"]["unmet"] for r in R),
           "lighting_check_%": st.median(abs(pct(r["fast"]["parts"]["lighting"], r["full"]["end_uses"]["Interior Lighting"])) for r in R),
           "equipment_check_%": st.median(abs(pct(r["fast"]["parts"]["equipment"], r["full"]["end_uses"]["Interior Equipment"])) for r in R)}
    for s in SYSTEMS:
        rs = [x for x, r in zip(me, R) if r["design"]["system"] == s]
        out[f"mepi_{s}"] = {"n": len(rs), "median_%": st.median(rs), "worst_%": max(rs)}
    for t in ("rectangle", "L", "U", "courtyard", "octagon"):
        rs = [x for x, r in zip(me, R) if r["design"]["template"] == t]
        out[f"mepi_{t}"] = {"n": len(rs), "median_%": st.median(rs), "worst_%": max(rs)}
    for key, gap, name in (("mepi", 0.05, "ranking_mepi"), ("pes", 2.0, "ranking_pes")):
        pairs = right = 0
        for a, b in combinations(R, 2):
            fa, fb = a["full"][key], b["full"][key]
            g = abs(fa - fb) / abs(fb) if key == "mepi" else abs(fa - fb)
            if g < gap:
                continue
            pairs += 1
            right += (fa > fb) == (a["fast"][key] > b["fast"][key])
        out[name] = f"{right}/{pairs}"
    flagged = sorted(R, key=lambda r: -r["fast"]["uncertainty_%"])[: max(1, len(R) // 10)]
    fl = {r["design"]["label"] for r in flagged}
    out["uncertain_flag"] = {"flagged_median_%": st.median(abs(pct(r["fast"]["mepi"], r["full"]["mepi"])) for r in flagged),
                             "others_median_%": st.median(abs(pct(r["fast"]["mepi"], r["full"]["mepi"])) for r in R if r["design"]["label"] not in fl)}
    out["worst"] = sorted(([round(pct(r["fast"]["mepi"], r["full"]["mepi"]), 1), r["design"]["label"], r["full"]["level"], r["fast"]["level"],
                           round(r["full"]["pes"], 1), round(r["fast"]["pes"], 1)] for r in R), key=lambda x: -abs(x[0]))[:10]
    out["mismatches"] = [[r["design"]["label"], r["full"]["level"], r["fast"]["level"], round(r["full"]["pes"], 1),
                          round(r["fast"]["pes"], 1), r["fast"]["near_boundary"]] for r, s in zip(R, same) if not s]
    (HERE / "results.json").write_text(json.dumps(out, indent=1, default=float))
    print(json.dumps(out, indent=1, default=lambda x: round(float(x), 2)))


def rescore():
    """Recompute only the FAST side for every cached office (e.g. after a new system layer); FULL stays as simulated."""
    from fast import compliance as fast_compliance
    for f in sorted(CACHE.glob("*.json")):
        rec = json.loads(f.read_text())
        fa = fast_compliance(rec["design"])
        rec.setdefault("fast_v1", rec["fast"])
        rec["fast"] = {"mepi": fa["proposed"]["mepi"], "baseline_mepi": fa["baseline_mepi"], "pes": fa["pes"], "level": fa["level"],
                       "near_boundary": fa["near_boundary"], "uncertainty_%": fa["proposed"]["uncertainty_%"],
                       "parts": {k: fa["proposed"][k] for k in ("hvac", "lighting", "equipment", "cooling_load")}}
        f.write_text(json.dumps(rec, indent=1, default=float))


if __name__ == "__main__":
    if sys.argv[1] == "rescore":
        rescore()
        report()
    elif sys.argv[1] == "run":
        def safe(d):
            try:
                return one(d)
            except Exception as e:                          # log and keep going; failures are listed in the report
                print("FAILED", d["label"], str(e)[:300], flush=True)

        with ThreadPoolExecutor(6) as ex:                   # 6 offices x 5 runs = 30 EnergyPlus runs at once
            list(ex.map(safe, offices()))
        print("all done")
    else:
        report()
