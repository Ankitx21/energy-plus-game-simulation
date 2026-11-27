"""
The surrogate's inputs (agreed in B1, surrogate/b1_inputs/INPUTS.md) and how they become an EnergyPlus model.

  inputs  = 23 values a designer chooses (area, floors, window ratios, U-values, ...)
  spec    = physical description sim/make_idf.py builds from (sizes, layers, schedules, ...)

  spec_from_inputs(x)       inputs -> spec
  inputs_from_design(d)     stage 1 game design -> inputs (to test against the 20,736 exact results)
  random_inputs(rng)        one random, physically sensible building (B3 replaces this with Latin hypercube)
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sim"))
import inputs as I  # noqa: E402

# name: (low, high) for numbers, or a list of choices
INPUTS = {
    "area": (60, 500),                 # total floor area, m²
    "floors": [1, 2, 3, 4],
    "aspect": (1.0, 3.0),              # long side / short side
    "orientation": (0, 180),           # bearing of the long axis, degrees clockwise from north
    "wwr_n": (0.05, 0.45), "wwr_s": (0.05, 0.45), "wwr_e": (0.05, 0.45), "wwr_w": (0.05, 0.45),
    "glass_u": (1.5, 5.8),             # W/m²K
    "glass_shgc": (0.20, 0.85),
    "shading": ["none", "overhang", "louvres"],
    "chajja_depth": (0.3, 1.2),        # m, used when shading = overhang
    "wall_u": (0.4, 3.0),              # W/m²K
    "wall_heat_capacity": (20, 550),   # kJ/m²K (AAC wall ~140, brick ~390, rammed earth ~520)
    "wall_abs": (0.3, 0.8),            # solar absorptance (colour)
    "roof_u": (0.4, 3.25),             # W/m²K; 3.25 = bare 150 mm RCC slab
    "roof_abs": (0.2, 0.8),
    "ach": (0.3, 1.5),                 # air leakage, air changes per hour
    "cooling": ["ac", "mixed", "nv"],
    "setpoint": (22, 28),              # °C, used when cooling = ac
    "ac_hours": ["nights", "nights_afternoons", "all_day"],
    "openable": (0.2, 0.8),            # share of glass that opens
    "occupants": list(range(1, 11)),
    "lighting_w_m2": (2, 8),
}
FOOTPRINT_M2 = (30, 250)  # area / floors must fall in here, or the building is redrawn

AC_HOURS = {
    "nights": [1] * 7 + [0] * 15 + [1] * 2,     # 22:00-07:00
    "nights_afternoons": I.AC_AVAILABLE_HOURS,  # + 13:00-17:00 (stage 1)
    "all_day": [1] * 24,
}
assert AC_HOURS["nights"] == [a if h < 7 or h >= 22 else 0 for h, a in enumerate(I.AC_AVAILABLE_HOURS)]

WALL_R_SURFACES = 0.17   # m²K/W, inside + outside, same convention as inputs.u_value
ROOF_R_SURFACES = 0.14
WALL_CORE_M = 0.2        # a uniform layer behaves the same at any thickness for the same R and heat capacity
M2_PER_FAN = I.GEOMETRY["floor_area_total_m2"] / I.FANS["count"]  # stage 1: 6 fans for 220 m²


def heat_capacity(layers) -> float:
    """kJ/m²K of a stage 1 layer list."""
    return sum(t * I.MATERIALS[m][1] * I.MATERIALS[m][2] for m, t in layers) / 1000


def roof_layers(u: float) -> list:
    """Stage 1 roof build-up (screed, RCC, plaster) with XPS above the slab, thick enough to reach U."""
    bare = I.ROOFS["bare"]["layers"]
    t = I.MATERIALS["xps_insulation"][0] * (1 / u - 1 / I.u_value(bare, ROOF_R_SURFACES))
    if t <= 1e-6:  # bare slab already meets the target
        return bare
    return [bare[0], ("xps_insulation", t), *bare[1:]]


def spec_from_inputs(x: dict) -> dict:
    fp = x["area"] / x["floors"]
    length = math.sqrt(fp * x["aspect"])
    r_core = 1 / x["wall_u"] - WALL_R_SURFACES
    c = x["wall_heat_capacity"] * 1000  # J/m²K
    return {
        "length": length, "width": fp / length, "floors": x["floors"], "bearing": x["orientation"],
        "wwr": {"N": x["wwr_n"], "S": x["wwr_s"], "E": x["wwr_e"], "W": x["wwr_w"]},
        "glass_u": x["glass_u"], "glass_shgc": x["glass_shgc"], "glass_vt": None,  # no daylighting: VT not used
        "shading": x["shading"], "chajja_depth": x["chajja_depth"],
        "wall_layers": [("wall_core", WALL_CORE_M)], "wall_abs": x["wall_abs"],
        "materials": {"wall_core": (WALL_CORE_M / r_core, c / (1000 * WALL_CORE_M), 1000, "uniform layer from U and C")},
        "roof_layers": roof_layers(x["roof_u"]), "roof_abs": x["roof_abs"],
        "ach": x["ach"], "cooling": x["cooling"],
        "setpoint": {"ac": x["setpoint"], "mixed": I.NATURAL_VENT["mixed_mode_ac_takes_over_c"], "nv": None}[x["cooling"]],
        "ac_hours": AC_HOURS[x["ac_hours"]], "openable": x["openable"], "occupants": x["occupants"],
        "lighting_w_m2": x["lighting_w_m2"], "fans": max(1, round(x["area"] / M2_PER_FAN)),
    }


def inputs_from_design(design: dict) -> dict:
    g = I.GEOMETRY
    ns, ew = int(design["wwr_ns"]) / 100, int(design["wwr_ew"]) / 100
    gl, wall, cool = I.GLAZING[design["glazing"]], I.WALLS[design["wall"]], I.COOLING[design["cooling"]]
    return {
        "area": g["floor_area_total_m2"], "floors": g["floors"], "aspect": g["length_m"] / g["width_m"],
        "orientation": I.ORIENTATION_DEG[design["orientation"]],
        "wwr_n": ns, "wwr_s": ns, "wwr_e": ew, "wwr_w": ew,
        "glass_u": gl["u"], "glass_shgc": gl["shgc"],
        "shading": design["shading"], "chajja_depth": I.SHADING["overhang"]["depth_m"],
        "wall_u": I.u_value(wall["layers"], WALL_R_SURFACES), "wall_heat_capacity": heat_capacity(wall["layers"]),
        "wall_abs": wall["outer_solar_absorptance"],
        "roof_u": min(I.u_value(I.ROOFS[design["roof"]]["layers"], ROOF_R_SURFACES), INPUTS["roof_u"][1]),  # bare 3.255 -> 3.25
        "roof_abs": I.ROOF_FINISHES[design["roof_finish"]]["solar_absorptance"],
        "ach": I.INFILTRATION_ACH,
        "cooling": "ac" if not cool["fans"] else ("mixed" if cool["ac"] else "nv"),
        "setpoint": cool["cool_setpoint"] or 26, "ac_hours": "nights_afternoons",
        "openable": I.NATURAL_VENT["openable_fraction"], "occupants": I.PEOPLE["count"],
        "lighting_w_m2": I.LIGHTING[design["lighting"]]["w_per_m2"],
    }


def random_inputs(rng) -> dict:
    """Uniform random building inside the ranges, redrawn until the footprint is sensible."""
    while True:
        x = {k: rng.choice(v) if isinstance(v, list) else rng.uniform(*v) for k, v in INPUTS.items()}
        if FOOTPRINT_M2[0] <= x["area"] / x["floors"] <= FOOTPRINT_M2[1]:
            return x
