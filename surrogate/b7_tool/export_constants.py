"""
Everything the browser tool needs besides the network, exported from the Python sources so the two never drift:
input ranges and realism rules (spec.py, sample.py), geometry rules (inputs.py), schedules for lighting and
appliance electricity, solar yield (pvlib, same weather file), AC efficiencies, tariff, and the material
packages of the test homes (as the tool's material picker).

Usage: .venv/Scripts/python surrogate/b7_tool/export_constants.py   -> tool/model/constants.json
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SUR = HERE.parent
sys.path.insert(0, str(SUR))
import spec  # noqa: E402  (puts sim/ on the path)
import inputs as I  # noqa: E402
import sample as S  # noqa: E402
import test_homes as H  # noqa: E402
from export_table import solar_yield_per_kwp  # noqa: E402
from features import PER_M2  # noqa: E402
from make_idf import BASE_DESIGN  # noqa: E402

OUT = SUR.parent / "tool" / "model" / "constants.json"
mid = lambda v: round((v[0] + v[1]) / 2, 3) if isinstance(v, tuple) else v


def package(label, *parts):
    d = {}
    for p in parts:
        d.update({k: mid(v) for k, v in p.items()})
    return {"label": label, **d}


def main():
    g = I.GEOMETRY
    c = {
        "inputs": {k: ({"range": list(v)} if isinstance(v, tuple) else {"choices": v}) for k, v in spec.INPUTS.items()},
        "rules": {"footprint_m2": list(spec.FOOTPRINT_M2), "m2_per_person": list(S.M2_PER_PERSON),
                  "shgc_max": [[2.2, 0.62], [3.5, 0.78], [99, spec.INPUTS["glass_shgc"][1]]],
                  "light_wall_c": S.LIGHT_WALL_C, "light_wall_max_u": S.LIGHT_WALL_MAX_U},
        "geometry": {"floor_to_floor_m": g["floor_to_floor_m"], "window_height_m": g["window_height_m"],
                     "window_spacing_m": g["window_spacing_m"], "wwr_tie_break": I.WWR_TIE_BREAK},
        "ac_hours": spec.AC_HOURS, "mixed_setpoint": I.NATURAL_VENT["mixed_mode_ac_takes_over_c"],
        "schedules": I.SCHEDULES, "equipment_w_m2": I.EQUIPMENT_W_PER_M2,
        "per_m2_targets": PER_M2,
        "days_in_month": [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31],
        "ac_efficiency": {k: {"label": v["label"], "cop": v["cop"]} for k, v in I.AC_EFFICIENCY.items() if k != "source"},
        "solar": {"kwh_per_kwp_monthly": solar_yield_per_kwp(), "kwp_per_m2": I.SOLAR_PV["kwp_per_m2"],
                  "usable_roof_fraction": I.SOLAR_PV["usable_roof_fraction"]},
        "tariff_rs_per_kwh": I.TARIFF["flat_rs_per_kwh"], "grid_kg_co2_per_kwh": I.GRID_EMISSION_KG_PER_KWH,
        "walls": [package("Burnt clay brick 230 mm, plastered", H.BRICK_230, H.PAINT_MID),
                  package("Exposed brick 230 mm", H.BRICK_230, H.EXPOSED_BRICK),
                  package("Solid concrete block 200 mm", H.CONCRETE_BLOCK, H.PAINT_MID),
                  package("Hollow concrete block 200 mm", H.HOLLOW_BLOCK, H.PAINT_MID),
                  package("Fly ash brick 230 mm", H.FLY_ASH_BRICK, H.PAINT_MID),
                  package("AAC block 200 mm, light paint", H.AAC_200, H.PAINT_LIGHT),
                  package("Rammed earth 300 mm", H.RAMMED_EARTH, H.EARTH),
                  package("Compressed earth block (CSEB) 230 mm", H.CSEB_230, H.EARTH)],
        "roofs": [package("Bare RCC slab, grey", H.ROOF_BARE), package("RCC + brick-bat coba", H.ROOF_BBC),
                  package("RCC + white reflective coat", H.ROOF_COOL), package("RCC + insulation (XPS/PUF)", H.ROOF_INSULATED)],
        "glass": [package("Single clear", H.SINGLE_CLEAR), package("Single tinted", H.SINGLE_TINTED),
                  package("Single reflective", H.SINGLE_REFLECTIVE), package("Double clear", H.DOUBLE_CLEAR),
                  package("Double low-e", H.DOUBLE_LOWE)],
        "start_designs": {"game_house": {"label": "The game's house: 220 m², G+1, brick, AC 24 °C (developer's draft)",
                                         **spec.inputs_from_design(BASE_DESIGN)},
                          **{name: {"label": t["about"], **_first_home(name)} for name, t in H.TYPES.items()}},
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(c, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {OUT}")


def _first_home(name):
    return next(h["inputs"] for h in H.test_homes() if h["type"] == name)


if __name__ == "__main__":
    main()
