"""O6 system layer: building cooling (heat to remove) -> AC electricity, for split, VRF and the two chiller systems.

Physics-shaped formulas, a few coefficients per system fitted on full EnergyPlus runs (same building with the ideal
AC and with the real system), then checked on buildings left out of the fit:

  compressor/chiller kWh = (a * cooling + b * cooling-in-hot-hours) / rated COP     efficiency drops when hot outside
  fan kWh                = c * peak x AC hours + d * cooling                        fans run whenever the AC is on
  pumps + tower kWh      = e * peak x AC hours + f * cooling                        (chillers only)

Inputs are exactly what the browser will have: the typical-day cooling profile per month (from the piece model),
the peak, the AC hours, the rated COP and the Bengaluru weather.

    python office/o6_train/system_layer.py data     # simulate the fitting buildings (ideal + 4 systems each)
    python office/o6_train/system_layer.py fit      # fit and test the coefficients -> system_layer.json
"""
import copy
import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from scipy.optimize import nnls

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "o3_full_model"))
sys.path.insert(0, str(HERE.parent / "o2_geometry"))
from geometry import building_zones  # noqa: E402
from model import WEATHER, code_cop, default_design, design_schedules  # noqa: E402
from run import run  # noqa: E402
from test_geometry import random_case  # noqa: E402

SYSTEMS = ("split", "vrf", "chiller_vav", "chiller_fcu")
DAYS = np.array([31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])
T_REF = 24.0          # outdoor temperature above which the compressor works noticeably harder [ASSUMPTION, fitted weight]


def weather_profile():
    """Typical-day outdoor dry-bulb per month (12 x 24, deg C) from the Bengaluru EPW."""
    t = [float(l.split(",")[6]) for l in WEATHER.read_text().splitlines()[8:]]
    t = np.array(t[:8760])
    edges = np.cumsum([0, *(24 * DAYS)])
    return np.array([t[edges[m]: edges[m + 1]].reshape(-1, 24).mean(axis=0) for m in range(12)])


T_OUT = weather_profile()


def ac_hours_per_year(design):
    wk, sat = design_schedules(design)["hvac"]
    weeks = 365 / 7
    return (sum(wk) * 5 + (sum(sat) if sat else 0)) * weeks


def system_features(profile_w, peak_w, design):
    """profile_w: 12 x 24 typical-day cooling, W/m2 (mean over all days of the month); peak_w: sum of the zones' own
    peaks per m2 (each zone's unit is sized for its own peak). Returns per-m2 features."""
    p = np.asarray(profile_w)
    cooling = float((p.sum(axis=1) * DAYS).sum() / 1000)                                  # kWh/m2 per year
    hot = float(((p * np.maximum(T_OUT - T_REF, 0)).sum(axis=1) * DAYS).sum() / 1000)     # kWh/m2 x K
    fan = peak_w * ac_hours_per_year(design) / 1000                                       # kWh/m2 if fans ran at peak size
    warm = cooling * (design["setpoint"] - 24.0)          # a warmer setpoint lets the compressor work more efficiently
    return np.array([cooling, hot, fan, warm])


def predict_hvac(coefs, system, feats, cop):
    comp = coefs[system]["compressor"]                     # [a, b] (v1) or [a, b, g] (v2, with the setpoint term)
    c, d = coefs[system]["fans"]
    e, f = coefs[system]["pumps"]
    cooling, hot, fan, warm = feats
    compressor = (comp[0] * cooling + comp[1] * hot + (comp[2] * warm if len(comp) > 2 else 0.0)) / cop
    return {"compressor": compressor, "fans": c * fan + d * cooling, "pumps": e * fan + f * cooling}


# ---------------- fitting data ----------------

def designs(n=60, seed=11):
    rng = random.Random(seed)
    out = []
    while len(out) < n:
        t, orient, sizes = random_case(rng)
        d = default_design(
            template=t, sizes={k: round(v, 1) for k, v in sizes.items()}, orientation=round(orient, 1),
            floors=rng.randint(1, 8), wwr={k: round(rng.uniform(0.15, 0.7), 2) for k in "NESW"},
            glass_u=round(rng.uniform(1.5, 5.8), 2), glass_shgc=round(rng.uniform(0.2, 0.8), 2),
            overhang=rng.choice([0, 0.6, 1.2]), fins=rng.choice([0, 0, 0.5]), wall_u=round(rng.uniform(0.3, 2.0), 2),
            wall_mass=rng.choice(["light", "medium", "heavy"]), roof_u=round(rng.uniform(0.2, 2.0), 2),
            roof_reflectance=round(rng.uniform(0.2, 0.7), 2), lpd=round(rng.uniform(4, 12), 1),
            epd=round(rng.uniform(6, 18), 1), start=rng.randint(7, 10), end=rng.randint(17, 21), days=rng.choice([5, 5.5, 6]),
            setpoint=rng.choice([23, 24, 25, 26]), label=f"s{len(out):03d}")
        if len(out) >= 60:     # added after O7: also vary people, wall colour and fresh air (the first 60 stay as they were)
            d.update(m2_per_person=round(rng.uniform(6, 22), 1), wall_absorptance=round(rng.uniform(0.25, 0.85), 2),
                     oa_per_person=round(2.5 * rng.uniform(0.7, 1.5), 2))
            d["oa_per_area"] = round(0.3 * d["oa_per_person"] / 2.5, 3)
        A = building_zones(t, d["orientation"], d["floors"], **d["sizes"])["footprint_area"] * d["floors"]
        if A > 20000:              # above 20,000 m2 the chiller system gets an economizer (ECSBC 6.3.5): a different system
            continue
        d["area"] = A
        out.append(d)
    return out


def one_building(d):
    f = HERE / "sysdata" / f"{d['label']}.json"
    if f.exists():
        return json.loads(f.read_text())
    ideal = run({**d, "system": "ideal"}, HERE / "sysruns" / f"{d['label']}_ideal", keep="none")
    h = np.sum([v for v in ideal["hourly_cooling_kwh"].values()], axis=0) / ideal["floor_area"]   # kWh/m2 per hour
    edges = np.cumsum([0, *(24 * DAYS)])
    prof = [list(h[edges[m]: edges[m + 1]].reshape(-1, 24).mean(axis=0) * 1000) for m in range(12)]
    zone_peaks = sum(max(v) for v in ideal["hourly_cooling_kwh"].values()) / ideal["floor_area"] * 1000   # W/m2
    rec = {"design": d, "profile_w": prof, "peak_w": float(h.max() * 1000), "zone_peak_sum_w": zone_peaks, "systems": {}}
    for s in SYSTEMS:
        r = run({**d, "system": s}, HERE / "sysruns" / f"{d['label']}_{s}", keep="none")
        e = {k: v / r["floor_area"] for k, v in r["end_uses_kwh"].items()}
        rec["systems"][s] = {"cop": code_cop(s, 0.12 * d["area"]), "compressor": e["Cooling"], "fans": e["Fans"],
                             "pumps": e["Pumps"] + e["Heat Rejection"], "unmet": r["unmet_cooling_hours"],
                             "lighting": e["Interior Lighting"], "equipment": e["Interior Equipment"]}
    f.parent.mkdir(exist_ok=True)
    f.write_text(json.dumps(rec))
    return rec


def fit(recs):
    coefs = {}
    for s in SYSTEMS:
        F = np.array([system_features(r["profile_w"], r["zone_peak_sum_w"], r["design"]) for r in recs])
        Y = recs_y(recs, s)
        coefs[s] = {"compressor": list(nnls(F[:, [0, 1]], Y[:, 0] * Y[:, 3])[0]),
                    "fans": list(nnls(F[:, [2, 0]], Y[:, 1])[0]),
                    "pumps": list(nnls(F[:, [2, 0]], Y[:, 2])[0])}
    return coefs


def recs_y(recs, s):
    return np.array([[r["systems"][s][k] for k in ("compressor", "fans", "pumps", "cop")] for r in recs])


def test(coefs, recs):
    out = {}
    for s in SYSTEMS:
        errs_hvac, errs_total = [], []
        for r in recs:
            y = r["systems"][s]
            p = predict_hvac(coefs, s, system_features(r["profile_w"], r["zone_peak_sum_w"], r["design"]), y["cop"])
            hv_t = y["compressor"] + y["fans"] + y["pumps"]
            hv_p = sum(p.values())
            other = y["lighting"] + y["equipment"]
            errs_hvac.append(100 * (hv_p / hv_t - 1))
            errs_total.append(100 * ((hv_p + other) / (hv_t + other) - 1))
        a, b = np.abs(errs_hvac), np.abs(errs_total)
        out[s] = {"hvac_median_%": round(float(np.median(a)), 1), "hvac_worst_%": round(float(a.max()), 1),
                  "mepi_median_%": round(float(np.median(b)), 2), "mepi_worst_%": round(float(b.max()), 2),
                  "mepi_within5": f"{int((b <= 5).sum())}/{len(b)}"}
    return out


if __name__ == "__main__":
    if sys.argv[1] == "data":
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 60     # the first 60 are the original fitting set (same seed)
        with ThreadPoolExecutor(12) as ex:
            list(ex.map(one_building, designs(n)))
        print("data done")
    else:
        recs = [json.loads(f.read_text()) for f in sorted((HERE / "sysdata").glob("*.json"))]
        cut = int(len(recs) * 0.7)
        coefs = fit(recs[:cut])
        result = {"coefficients": coefs, "fit_on": cut, "tested_on": len(recs) - cut,
                  "test": test(coefs, recs[cut:]), "train": test(coefs, recs[:cut]),
                  "max_unmet_hours": {s: max(r["systems"][s]["unmet"] for r in recs) for s in SYSTEMS}}
        (HERE / "system_layer.json").write_text(json.dumps(result, indent=1))
        print(json.dumps(result, indent=1))
