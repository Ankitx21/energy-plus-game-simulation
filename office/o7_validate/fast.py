"""The fast method (what the browser tool will do), in Python: design -> ECSBC result in well under a second.

  design --O2 zoning--> zones (per floor type) --> pieces --O6 piece model--> cooling per zone (yearly, monthly, peak, day shape)
         --> building cooling profile --O6 system layer--> AC electricity  + lighting and equipment from the schedules
         --> MEPI;  the same for the 4 ECSBC baseline rotations --> PES and compliance level

    from fast import evaluate, compliance
"""
import json
import pickle
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
OFFICE = HERE.parent
for sub in ("o2_geometry", "o3_full_model", "o5_pilot", "o6_train"):
    sys.path.insert(0, str(OFFICE / sub))
from geometry import building_zones  # noqa: E402
from model import baseline_designs, code_cop, design_schedules  # noqa: E402
from train_pilot import features  # noqa: E402
from train import predict  # noqa: E402
from system_layer import predict_hvac, system_features  # noqa: E402

DAYS = np.array([31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])
WEEKDAYS, SATURDAYS, SUNDAYS = 261, 52, 52          # the simulated year starts on a Monday (365 days)
LEVEL_BOUNDARIES = (0.0, 15.0, 25.0)                 # PES thresholds: ECSBC (no worse), ECSBC+, Super ECSBC (Temperate office)

_M = pickle.load(open(OFFICE / "o6_train" / "models" / "pieces_model.pkl", "rb"))
_SYS = json.loads((OFFICE / "o6_train" / "system_layer.json").read_text())["coefficients"]


def pieces_of(design):
    """Each zone of each floor type as a piece (the inputs the model was trained on) + its floor area incl. multiplier."""
    bz = building_zones(design["template"], design["orientation"], design["floors"], **design["sizes"])
    plan, core = bz["plan"], bz["plan"][-1]
    ps, areas = [], []
    for ftype, mult in bz["floors"]:
        zs = [z for z in plan if z["kind"] == "perimeter"] + ([core] if core["area"] > 1e-3 else [])
        for z in zs:
            peri = z["kind"] == "perimeter"
            ps.append(dict(
                kind=z["kind"], floor=ftype, facing=z["facing"] if peri else 0.0,
                depth=min(5.0, max(2.5, z["area"] / z["wall_length"])) if peri else 5.0,
                floor_height=design["floor_height"], wwr=design["wwr"][z["group"]] if peri else 0.0,
                glass_u=design["glass_u"], glass_shgc=design["glass_shgc"], overhang=design["overhang"],
                fins=design["fins"], wall_u=design["wall_u"], wall_mass=design["wall_mass"],
                wall_absorptance=design["wall_absorptance"], roof_u=design["roof_u"],
                roof_reflectance=design["roof_reflectance"], ach=design["ach"], lpd=design["lpd"], epd=design["epd"],
                m2_per_person=design["m2_per_person"], oa_factor=design["oa_per_person"] / 2.5,
                setpoint=design["setpoint"], start=design["start"], end=design["end"], days=design["days"]))
            areas.append(z["area"] * mult)
    return ps, np.array(areas), bz["footprint_area"] * design["floors"]


def schedule_kwh_per_m2(design, key, w_per_m2):
    """Lighting or equipment energy straight from the schedule (no model needed)."""
    wk, sat = design_schedules(design)[key]
    night = wk[0]
    sat_sum = sum(sat) if sat else night * 24
    closed_days = SUNDAYS + (0 if sat else 0)
    return w_per_m2 * (sum(wk) * WEEKDAYS + sat_sum * SATURDAYS + night * 24 * closed_days) / 1000


def cooling_picture(design):
    """Piece model only: the building's typical-day cooling profile (W/m2), yearly cooling, sum of zone peaks, spread."""
    ps, areas, A = pieces_of(design)
    X = np.array([[features(p)[k] for k in _M["features"]] for p in ps])
    tot, sd = predict(_M["totals"], X)                       # per zone: annual, peak, 12 monthly
    shape, _ = predict(_M["shape"], X)                       # per zone: 12 x 24 day shape (each month sums to 1)
    shape = np.clip(shape, 0, None).reshape(len(ps), 12, 24)
    shape /= np.maximum(shape.sum(axis=2, keepdims=True), 1e-9)
    monthly = np.clip(tot[:, 2:], 0, None)                   # kWh/m2 per month, per zone
    zone_prof = shape * (monthly * 1000 / DAYS)[:, :, None]  # W/m2, typical day per month, per zone
    w = areas / A
    profile = (zone_prof * w[:, None, None]).sum(axis=0)     # building, W/m2
    cooling = float((tot[:, 0] * w).sum())                   # kWh/m2 per year (yearly model, the most accurate)
    zone_peaks = float((np.clip(tot[:, 1], 0, None) * w).sum())
    unc = float(100 * np.sqrt(((sd[:, 0] * w) ** 2).sum()) / max(cooling, 1e-9))
    return {"profile": profile, "cooling": cooling, "zone_peaks": zone_peaks, "A": A, "uncertainty_%": unc, "zones": len(ps)}


def evaluate(design):
    """MEPI and its parts for one design (kWh/m2 per year), plus the cooling picture and an uncertainty signal."""
    c = cooling_picture(design)
    profile, cooling, zone_peaks, A = c["profile"], c["cooling"], c["zone_peaks"], c["A"]
    cop = design["cop"] or code_cop(design["system"], 0.12 * A)
    hv = predict_hvac(_SYS, design["system"], system_features(profile, zone_peaks, design), cop)
    light = schedule_kwh_per_m2(design, "lighting", design["lpd"])
    equip = schedule_kwh_per_m2(design, "equipment", design["epd"])
    mepi = sum(hv.values()) + light + equip
    return {"mepi": mepi, "floor_area": A, "cooling_load": cooling, "zone_peak_sum_w": zone_peaks,
            "hvac": hv, "lighting": light, "equipment": equip, "cop": cop,
            "uncertainty_%": c["uncertainty_%"], "zones": c["zones"]}


def compliance(design):
    prop = evaluate(design)
    bases = [evaluate(b) for b in baseline_designs(design)]
    base = sum(b["mepi"] for b in bases) / 4
    pes = 100 * (base - prop["mepi"]) / base
    level = ("Super ECSBC" if pes >= 25 else "ECSBC+" if pes >= 15 else "ECSBC" if prop["mepi"] <= base else "does not comply")
    near = bool(min(abs(pes - t) for t in LEVEL_BOUNDARIES) < 3.0)     # within 3 points of a level boundary (O7: level right on 99% of the rest)
    return {"proposed": prop, "baseline_mepi": base, "pes": pes, "level": level, "near_boundary": near}
