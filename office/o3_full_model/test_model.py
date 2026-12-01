"""O3 gate: full EnergyPlus models for every template and every AC system, plus two ECSBC compliance checks.

    python office/o3_full_model/test_model.py        (~5-10 min on 32 cores)

Per run: no severe errors (run() raises), floor area and window-to-wall ratios as designed,
unmet occupied cooling hours <= 300 (ECSBC 12.5.2(7)), EnergyPlus heat balance closes.
"""
import json
import math
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from model import default_design, floor_area  # noqa: E402
from run import compliance, run  # noqa: E402

D = default_design
CASES = {
    # every AC system on the default 40 x 20 m, 4-floor rectangle
    "rect_split": D(system="split"),
    "rect_vrf": D(system="vrf"),
    "rect_chiller_vav": D(system="chiller_vav"),
    "rect_chiller_fcu": D(system="chiller_fcu"),
    # every template, rotated, with unequal glass per facade and overhangs
    "L_vrf": D(template="L", sizes=dict(A1=60, A2=45, d=15), orientation=30, wwr=dict(N=0.3, E=0.5, S=0.4, W=0.6), overhang=0.6),
    "U_split": D(template="U", sizes=dict(L=60, arm=40, d=15), orientation=10, floors=3, wwr=dict(N=0.5, E=0.2, S=0.3, W=0.2)),
    "courtyard_fcu": D(template="courtyard", sizes=dict(L=60, W=45, d=15), orientation=15, floors=2, system="chiller_fcu"),
    "octagon_vrf": D(template="octagon", sizes=dict(D=40), floors=5, wall_mass="heavy", wall_u=2.0, glass_u=5.8, glass_shgc=0.8),
    # edge cases: no core (10 m deep block), single storey, light wall; a big building on chillers
    "narrow_1floor_split": D(sizes=dict(L=60, W=10), floors=1, orientation=70, wall_mass="light", wall_u=0.4),
    "big_courtyard_vav": D(template="courtyard", sizes=dict(L=100, W=80, d=20), floors=6, system="chiller_vav"),
}
DEMOS = {   # proposed designs for the ECSBC compliance calculation (each = 1 proposed + 4 baseline runs)
    "good_office": D(template="L", sizes=dict(A1=60, A2=45, d=15), orientation=0, wwr=dict(N=0.35, E=0.25, S=0.3, W=0.25),
                     glass_u=1.8, glass_shgc=0.22, overhang=0.9, wall_u=0.4, roof_u=0.2, roof_reflectance=0.7, lpd=5.0, cop=4.5),
    "glass_box": D(wwr=dict(N=0.7, E=0.7, S=0.7, W=0.7), glass_u=5.8, glass_shgc=0.6, wall_u=1.5, roof_u=1.0, lpd=11.0),
}


def check(name, d, r):
    problems = []
    if not math.isclose(r["floor_area"], floor_area(d), rel_tol=1e-3):
        problems.append(f"floor area {r['floor_area']:.0f} vs {floor_area(d):.0f}")
    g = r["meta"]["gross_wall"]
    want_total = sum(d["wwr"][k] * g[k] for k in g) / sum(g.values())
    if abs(r["wwr"]["T"] - want_total) > 0.005:
        problems.append(f"total WWR {r['wwr']['T']:.3f} vs {want_total:.3f}")
    if d["template"] != "octagon":               # octagon walls sit exactly on the 45-degree group boundaries
        for k in "NESW":
            if g[k] > 0 and abs(r["wwr"][k] - d["wwr"][k]) > 0.005:
                problems.append(f"WWR {k} {r['wwr'][k]:.3f} vs {d['wwr'][k]:.3f}")
    if r["unmet_cooling_hours"] > 300:
        problems.append(f"unmet cooling hours {r['unmet_cooling_hours']:.0f} > 300")
    if abs(r["heat_balance"]["imbalance_pct"]) > 1:
        problems.append(f"heat balance off by {r['heat_balance']['imbalance_pct']:.2f} %")
    return problems


def summary(r):
    return dict(mepi=round(r["mepi"], 1), unmet=r["unmet_cooling_hours"], zones=r["meta"]["zones"], windows=r["meta"]["windows"],
                seconds=r["seconds"], warnings=r["warnings"], wwr_total=r["wwr"]["T"],
                end_uses=dict((k, round(v / r["floor_area"], 1)) for k, v in r["end_uses_kwh"].items()))


if __name__ == "__main__":
    out = {"cases": {}, "demos": {}}
    def safe(kv):
        try:
            return run(kv[1], HERE / "runs" / kv[0], keep=False)
        except Exception as e:          # keep going; report every failing case at the end
            return e

    with ThreadPoolExecutor(10) as ex:
        results = dict(zip(CASES, ex.map(safe, CASES.items())))
    failed = 0
    for name, r in results.items():
        if isinstance(r, Exception):
            failed += 1
            out["cases"][name] = {"problems": [str(r)[:1500]]}
            print(f"{name:22s} RUN FAILED: {str(r)[:800]}")
            continue
        p = check(name, CASES[name], r)
        failed += bool(p)
        out["cases"][name] = {**summary(r), "problems": p}
        print(f"{name:22s} MEPI {r['mepi']:6.1f} kWh/m2  unmet {r['unmet_cooling_hours']:5.0f} h  zones {r['meta']['zones']:3d}  "
              f"{r['seconds']:5.1f} s  {'OK' if not p else 'FAIL ' + '; '.join(p)}")
    for name, d in DEMOS.items():
        c = compliance(d, HERE / "runs" / name)
        for r, dd in [(c["proposed"], d)]:
            p = check(name, dd, r)
            failed += bool(p)
        out["demos"][name] = dict(proposed=summary(c["proposed"]), baselines=[summary(b) for b in c["baselines"]],
                                  baseline_mepi=round(c["baseline_mepi"], 1), pes=round(c["pes"], 1), level=c["level"],
                                  unmet_ok=c["unmet_ok"])
        print(f"{name:22s} proposed {c['proposed']['mepi']:.1f}  baseline {c['baseline_mepi']:.1f} "
              f"(rotations {[round(b['mepi'], 1) for b in c['baselines']]})  PES {c['pes']:.1f} %  -> {c['level']}  unmet ok: {c['unmet_ok']}")
    (HERE / "gate_results.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("FAILED" if failed else "ALL CHECKS PASSED")
