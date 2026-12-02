"""Variable by variable: each EnergyPlus output next to the fast method's value (averages, typical and worst error).
  A. cooling load (yearly, monthly, hourly, peaks) on the 150 o6_train/sysdata buildings (never seen by the piece model)
  B. electricity by end use on the 150 O7 offices
    python office/o7_validate/variables.py
"""
import glob
import json
import sys
from pathlib import Path

import numpy as np

O = str(Path(__file__).resolve().parents[1])
sys.path.insert(0, O + "/o7_validate")
import fast
DAYS = fast.DAYS
def stats(name, f, e, unit):
    f, e = np.array(f), np.array(e)
    ok = np.abs(e) > 0.5 * np.median(np.abs(e[e != 0])) if (e != 0).any() else e != 0
    p = 100 * (f[ok] / e[ok] - 1)
    a = np.abs(p)
    print(f"{name:34s} E+ {np.mean(e):7.2f}  model {np.mean(f):7.2f} {unit:7s} median {np.median(a):5.1f}%  90% within {np.percentile(a,90):5.1f}%  worst {a.max():5.1f}%  bias {np.mean(p):+5.1f}%  avg abs {np.mean(np.abs(f-e)):.2f} {unit}  n={ok.sum()}")
print("== A. Cooling load (thermal, ideal AC) - 150 buildings the piece model never saw ==")
recs = [json.load(open(f)) for f in sorted(glob.glob(O + "/o6_train/sysdata/*.json"))]
F = {k: [] for k in ("ann", "mon", "zpk", "dpk", "prof", "profr")}; E = {k: [] for k in F}
for r in recs:
    c = fast.cooling_picture(r["design"])
    pe, pf = np.array(r["profile_w"]), c["profile"]
    me, mf = pe.sum(1) * DAYS / 1000, pf.sum(1) * DAYS / 1000
    F["ann"].append(c["cooling"]); E["ann"].append(me.sum())
    F["mon"] += list(mf); E["mon"] += list(me)
    F["zpk"].append(c["zone_peaks"]); E["zpk"].append(r["zone_peak_sum_w"])
    F["dpk"].append(pf.max()); E["dpk"].append(pe.max())
    F["prof"] += list(pf[pe > 2]); E["prof"] += list(pe[pe > 2])
stats("yearly cooling", F["ann"], E["ann"], "kWh/m2")
stats("monthly cooling (1800 months)", F["mon"], E["mon"], "kWh/m2")
stats("sum of zone peaks (sizing)", F["zpk"], E["zpk"], "W/m2")
stats("typical-day peak hour", F["dpk"], E["dpk"], "W/m2")
stats("hourly typical-day values", F["prof"], E["prof"], "W/m2")
pf, pe = np.array(F["prof"]), np.array(E["prof"])
print(f"   hourly profile R2 = {1 - ((pf-pe)**2).sum()/((pe-pe.mean())**2).sum():.4f}")
print("\n== B. Electricity by end use, real AC - 150 O7 offices (never used for any fitting) ==")
R = [json.load(open(f)) for f in sorted(glob.glob(O + "/o7_validate/cache/*.json"))]
eu = lambda r, k: r["full"]["end_uses"].get(k, 0)
rows = [("AC compressor (Cooling)", lambda r: r["fast"]["parts"]["hvac"]["compressor"], lambda r: eu(r, "Cooling")),
        ("Fans", lambda r: r["fast"]["parts"]["hvac"]["fans"], lambda r: eu(r, "Fans")),
        ("Pumps + heat rejection (chillers)", lambda r: r["fast"]["parts"]["hvac"]["pumps"], lambda r: eu(r, "Pumps") + eu(r, "Heat Rejection")),
        ("Total HVAC", lambda r: sum(r["fast"]["parts"]["hvac"].values()), lambda r: eu(r, "Cooling") + eu(r, "Fans") + eu(r, "Pumps") + eu(r, "Heat Rejection")),
        ("Lighting", lambda r: r["fast"]["parts"]["lighting"], lambda r: eu(r, "Interior Lighting")),
        ("Equipment", lambda r: r["fast"]["parts"]["equipment"], lambda r: eu(r, "Interior Equipment")),
        ("MEPI (total)", lambda r: r["fast"]["mepi"], lambda r: r["full"]["mepi"]),
        ("Baseline MEPI", lambda r: r["fast"]["baseline_mepi"], lambda r: r["full"]["baseline_mepi"])]
for name, f, e in rows:
    sel = [r for r in R if e(r) > 0]
    stats(name, [f(r) for r in sel], [e(r) for r in sel], "kWh/m2")
print("\nby system (median |%|):")
for s in ("split", "vrf", "chiller_vav", "chiller_fcu"):
    rs = [r for r in R if r["design"]["system"] == s]
    out = []
    for name, f, e in rows[:4]:
        v = [abs(100 * (f(r) / e(r) - 1)) for r in rs if e(r) > 0]
        out.append(f"{name.split(' (')[0]} {np.median(v):.1f}%" if v else f"{name} -")
    print(f"  {s:12s}", " | ".join(out))
