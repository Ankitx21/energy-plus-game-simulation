"""
Build the EnergyPlus model (IDF text) for ONE design.

A "design" is a dict with one choice per option (stage 1 game), e.g.
  {"orientation": "ns", "wwr_ns": "40", "wwr_ew": "30", "glazing": "single_clear", "shading": "none",
   "wall": "brick", "roof": "bare", "roof_finish": "normal", "cooling": "ac24", "lighting": "fluorescent"}

A "spec" is the physical description the model is built from (sizes, window ratios per direction,
U-values, layers...). `spec_from_design(design)` turns a game design into a spec; the stage 2
surrogate makes specs for any box-shaped home (surrogate/spec.py). `make_idf_spec(spec)` and
`geometry(spec)` build from a spec; `make_idf(design)` and `building_geometry(design)` are the
stage 1 entry points.

`geometry()` is the single source of truth for the shape: the same numbers are
exported to the 3D scene, so the game shows exactly what was simulated.

Usage (writes a sample IDF you can open in EnergyPlus' IDF Editor):
  python sim/make_idf.py              -> sim/sample/base.idf  (developer's draft)
"""
import math
from pathlib import Path

import inputs as I
from epw import monthly_means

OPTION_KEYS = [k for k, _, _ in I.OPTIONS]
CHOICES = {k: list(c.keys()) for k, _, c in I.OPTIONS}

# The developer's energy-hungry draft that every level starts from
BASE_DESIGN = {"orientation": "ns", "wwr_ns": "40", "wwr_ew": "30", "glazing": "single_clear",
               "shading": "none", "wall": "brick", "roof": "bare", "roof_finish": "normal",
               "cooling": "ac24", "lighting": "fluorescent"}


# ─────────────────────────────── design <-> row number ───────────────────────────────
def index_of(design: dict) -> int:
    """Row number of a design in the results table (mixed radix, last option changes fastest)."""
    i = 0
    for k in OPTION_KEYS:
        i = i * len(CHOICES[k]) + CHOICES[k].index(design[k])
    return i


def design_from_index(i: int) -> dict:
    d = {}
    for k in reversed(OPTION_KEYS):
        n = len(CHOICES[k])
        d[k] = CHOICES[k][i % n]
        i //= n
    return {k: d[k] for k in OPTION_KEYS}


# ─────────────────────────────── geometry ───────────────────────────────
COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]


def compass(az: float) -> str:
    return COMPASS[int(((az % 360) + 22.5) // 45) % 8]


def spec_from_design(design: dict) -> dict:
    """Stage 1 game design -> physical spec (see module docstring)."""
    g = I.GEOMETRY
    ns, ew = int(design["wwr_ns"]) / 100, int(design["wwr_ew"]) / 100
    gl, wall, cool = I.GLAZING[design["glazing"]], I.WALLS[design["wall"]], I.COOLING[design["cooling"]]
    return {"length": g["length_m"], "width": g["width_m"], "floors": g["floors"],
            "bearing": I.ORIENTATION_DEG[design["orientation"]], "wwr": {"N": ns, "S": ns, "E": ew, "W": ew},
            "glass_u": gl["u"], "glass_shgc": gl["shgc"], "glass_vt": gl["vt"],
            "shading": design["shading"], "chajja_depth": I.SHADING["overhang"]["depth_m"],
            "wall_layers": wall["layers"], "wall_abs": wall["outer_solar_absorptance"],
            "roof_layers": I.ROOFS[design["roof"]]["layers"],
            "roof_abs": I.ROOF_FINISHES[design["roof_finish"]]["solar_absorptance"],
            "ach": I.INFILTRATION_ACH, "cooling": "ac" if not cool["fans"] else ("mixed" if cool["ac"] else "nv"),
            "setpoint": cool["cool_setpoint"], "ac_hours": I.AC_AVAILABLE_HOURS,
            "openable": I.NATURAL_VENT["openable_fraction"], "occupants": I.PEOPLE["count"],
            "lighting_w_m2": I.LIGHTING[design["lighting"]]["w_per_m2"], "fans": I.FANS["count"]}


def building_geometry(design: dict) -> dict:
    """Geometry of a stage 1 game design."""
    return geometry(spec_from_design(design))


COMPASS4 = (("N", 0), ("E", 90), ("S", 180), ("W", 270))


def geometry(spec: dict) -> dict:
    """World coordinates (x = east, y = north, z = up, metres), footprint centred on the origin.

    The building is first laid out with its long axis along local +y, then rotated clockwise
    by the bearing. Returns facades (with windows) and shading polygons."""
    g = I.GEOMETRY
    W, L, floors = spec["width"], spec["length"], spec["floors"]
    ftf = g["floor_to_floor_m"]
    H = ftf * floors
    th = math.radians(spec["bearing"])
    c, s = math.cos(th), math.sin(th)

    def rot(x, y):  # clockwise rotation by the compass bearing
        return (round(x * c + y * s, 4), round(-x * s + y * c, 4))

    P = [(-W / 2, -L / 2), (W / 2, -L / 2), (W / 2, L / 2), (-W / 2, L / 2)]  # counter-clockwise from above
    # (name, start corner, end corner, kind, local outward bearing)
    edges = [("end_a", 0, 1, "short", 180), ("side_a", 1, 2, "long", 90),
             ("end_b", 2, 3, "short", 0), ("side_b", 3, 0, "long", 270)]

    facades = []
    for name, i0, i1, kind, local_az in edges:
        az = (local_az + spec["bearing"]) % 360
        # each wall takes the window ratio of the direction it faces most closely
        (d1, k1), (d2, k2) = sorted((min(abs(az - a), 360 - abs(az - a)), k) for k, a in COMPASS4)[:2]
        if d2 - d1 < 1e-6:  # exactly between two directions (45° orientations): tie-break rule
            ns_first = (kind == "long") == (I.WWR_TIE_BREAK == "long")
            k1 = k1 if (k1 in "NS") == ns_first else k2
        group = "ns" if k1 in "NS" else "ew"
        wwr = spec["wwr"][k1]
        length = L if kind == "long" else W
        A, B = rot(*P[i0]), rot(*P[i1])
        t = ((B[0] - A[0]) / length, (B[1] - A[1]) / length)  # along the wall, left -> right seen from outside
        n = (math.sin(math.radians(az)), math.cos(math.radians(az)))  # outward normal

        # Windows: equal size and equal gaps, same layout on each floor
        count = max(1, math.ceil(length / g["window_spacing_m"] - 1e-9))
        wh = g["window_height_m"]
        w = wwr * length * ftf / wh / count
        gap = (length - count * w) / (count + 1)
        windows = []
        for f in range(floors):
            for k in range(count):
                windows.append({"name": f"{name}_f{f+1}_w{k+1}", "x0": round(gap + k * (w + gap), 4),
                                "z0": round(f * ftf + g["window_sill_m"], 4), "w": round(w, 4), "h": wh})
        facades.append({"name": name, "kind": kind, "length": length, "azimuth": az, "compass": compass(az),
                        "wwr_group": group, "wwr": wwr, "A": A, "B": B, "t": t, "n": n, "height": H,
                        "windows": windows, "window_area": round(sum(x["w"] * x["h"] for x in windows), 3)})

    shading = []  # list of {"window", "type", "polygon": [(x,y,z)...]}
    sh, kind_sh = I.SHADING[spec["shading"]], spec["shading"]
    for fa in facades:
        def pt(sx, z, d):  # wall-local (along, height, out from wall) -> world
            return (round(fa["A"][0] + fa["t"][0] * sx + fa["n"][0] * d, 4),
                    round(fa["A"][1] + fa["t"][1] * sx + fa["n"][1] * d, 4), round(z, 4))

        for win in fa["windows"]:
            head = win["z0"] + win["h"]
            if kind_sh == "overhang":
                z, e, dep = head + sh["height_above_head_m"], sh["side_extension_m"], spec["chajja_depth"]
                slats = [(z, 0.0, dep)]
            elif kind_sh == "louvres":
                e, off, dep, nsl = sh["side_extension_m"], sh["offset_from_wall_m"], sh["slat_depth_m"], sh["slat_count"]
                slats = [(head - k * win["h"] / nsl, off, off + dep) for k in range(nsl)]
            else:
                slats = []
            for j, (z, d0, d1) in enumerate(slats):
                x0, x1 = win["x0"] - e, win["x0"] + win["w"] + e
                shading.append({"window": win["name"], "type": kind_sh, "id": f"{win['name']}_sh{j}",
                                "polygon": [pt(x0, z, d1), pt(x0, z, d0), pt(x1, z, d0), pt(x1, z, d1)]})

    corners = [rot(*p) for p in P]
    return {"facades": facades, "shading": shading, "corners": corners, "height": H,
            "width": W, "length": L, "bearing": spec["bearing"]}


# ─────────────────────────────── IDF writing helpers ───────────────────────────────
def obj(kind: str, *fields) -> str:
    vals = ["" if f is None else (f"{f:.6g}" if isinstance(f, float) else str(f)) for f in fields]
    if not vals:
        return f"{kind};\n"
    return f"{kind},\n" + "".join(f"  {v},\n" for v in vals[:-1]) + f"  {vals[-1]};\n"


def hourly_schedule(name: str, limits: str, values24) -> str:
    fields = [name, limits, "Through: 12/31", "For: AllDays"]
    for h in range(24):
        if h == 23 or values24[h + 1] != values24[h]:
            fields += [f"Until: {h+1:02d}:00", values24[h]]
    return obj("Schedule:Compact", *fields)


def constant_schedule(name: str, limits: str, value) -> str:
    return obj("Schedule:Compact", name, limits, "Through: 12/31", "For: AllDays", "Until: 24:00", value)


def material(name, k, rho, cp, thick, solar_abs=0.7):
    return obj("Material", name, "MediumRough", thick, k, rho, cp, 0.9, solar_abs, solar_abs)


def layered_construction(cname, layers, seen: set, outer_abs=None, materials=None):
    """Returns (new materials text, construction text). Each layer becomes a Material at its thickness;
    materials already written (names in `seen`) are not repeated. `materials` adds to I.MATERIALS."""
    mats, names = "", []
    for idx, (m, thick) in enumerate(layers):
        k, rho, cp, _ = {**I.MATERIALS, **(materials or {})}[m]
        sa = outer_abs if (idx == 0 and outer_abs is not None) else 0.7
        mname = f"{m}_{int(round(thick*1000))}mm" + (f"_abs{int(round(sa*100))}" if idx == 0 and outer_abs is not None else "")
        if mname not in seen:
            seen.add(mname)
            mats += material(mname, k, rho, cp, thick, sa)
        names.append(mname)
    return mats, obj("Construction", cname, *names)


def vertices(pts):
    out = []
    for p in pts:
        out += [p[0], p[1], p[2]]
    return out


# ─────────────────────────────── the model ───────────────────────────────
SETTINGS = {
    # "fast": 2 timesteps/hour, sunlight tracked to exterior surfaces only, shadows updated every 20 days.
    # Task 3 test on 8 designs: annual cooling within ±0.8% and comfort within ±0.5 points of "accurate",
    # peak cooling up to 10% lower; about 2.5x faster than "accurate".
    "fast":     {"timestep": 2, "solar": "FullExterior", "shadow_days": 20},
    # "accurate": 6 timesteps/hour, sunlight followed onto interior surfaces, shadows updated weekly
    "accurate": {"timestep": 6, "solar": "FullInteriorAndExterior", "shadow_days": 7},
}


def make_idf(design: dict, detailed_outputs: bool = False, settings: str = "fast") -> str:
    """EnergyPlus model of a stage 1 game design."""
    return make_idf_spec(spec_from_design(design), detailed_outputs, settings)


def make_idf_spec(spec: dict, detailed_outputs: bool = False, settings: str = "fast") -> str:
    geo = geometry(spec)
    mode = spec["cooling"]  # "ac", "mixed" or "nv"
    H, ftf = geo["height"], I.GEOMETRY["floor_to_floor_m"]
    footprint = spec["length"] * spec["width"]
    st = SETTINGS[settings]
    parts = []
    add = parts.append

    # --- simulation settings (no sizing runs; ideal loads need none) ---
    add(obj("Version", "24.2"))
    add(obj("SimulationControl", "No", "No", "No", "No", "Yes", "No", 1))
    add(obj("Building", "NetZeroHome", 0, "Suburbs", 0.04, 0.4, st["solar"], 25, 6))
    add(obj("ShadowCalculation", "PolygonClipping", "Periodic", st["shadow_days"], 15000))
    add(obj("Timestep", st["timestep"]))
    add(obj("GlobalGeometryRules", "UpperLeftCorner", "Counterclockwise", "Relative"))
    add(obj("Site:Location", I.CITY["name"], I.CITY["lat"], I.CITY["lon"], I.CITY["timezone"], I.CITY["elevation_m"]))
    # Ground under the slab: monthly mean outdoor air temperature (reasonable for a tropical slab-on-grade)
    add(obj("Site:GroundTemperature:BuildingSurface", *[round(t, 1) for t in monthly_means(I.CITY["weather_file"])]))
    add(obj("RunPeriod", "Year", 1, 1, None, 12, 31, None, "Monday", "Yes", "No", "No", "Yes", "Yes"))

    # --- schedules ---
    add(obj("ScheduleTypeLimits", "Fraction", 0, 1, "Continuous"))
    add(obj("ScheduleTypeLimits", "Temperature", -60, 200, "Continuous"))
    add(obj("ScheduleTypeLimits", "AnyNumber"))
    add(hourly_schedule("Occupancy", "Fraction", I.SCHEDULES["occupancy"]))
    add(hourly_schedule("Lighting", "Fraction", I.SCHEDULES["lighting"]))
    add(hourly_schedule("Equipment", "Fraction", I.SCHEDULES["equipment"]))
    add(hourly_schedule("ACAvailable", "Fraction", spec["ac_hours"]))
    add(constant_schedule("AlwaysOn", "Fraction", 1))
    add(constant_schedule("Activity", "AnyNumber", I.PEOPLE["activity_w_per_person"]))

    # --- constructions ---
    seen = set()
    extra = spec.get("materials")
    m, c = layered_construction("Wall", spec["wall_layers"], seen, spec["wall_abs"], extra); add(m); add(c)
    m, c = layered_construction("Roof", spec["roof_layers"], seen, spec["roof_abs"], extra); add(m); add(c)
    m, c = layered_construction("GroundFloor", I.GROUND_FLOOR, seen); add(m); add(c)
    for key, im in I.INTERNAL_MASS.items():
        # Both faces sit inside the zone (symmetric 3-layer build-up): model half of it with twice the area
        (m1, t1), (m2, t2), _ = im["layers"]
        m, c = layered_construction(f"Mass_{key}", [(m1, t1), (m2, t2 / 2)], seen); add(m); add(c)
    add(obj("WindowMaterial:SimpleGlazingSystem", "Glass", spec["glass_u"], spec["glass_shgc"], spec["glass_vt"]))
    add(obj("Construction", "Window", "Glass"))

    # --- zone and surfaces ---
    add(obj("Zone", "House", 0, 0, 0, 0, 1, 1, None, None, footprint * spec["floors"], None, None, "Yes"))
    for fa in geo["facades"]:
        A, B = fa["A"], fa["B"]
        pts = [(A[0], A[1], H), (A[0], A[1], 0), (B[0], B[1], 0), (B[0], B[1], H)]
        add(obj("BuildingSurface:Detailed", fa["name"], "Wall", "Wall", "House", None, "Outdoors", None,
                "SunExposed", "WindExposed", "autocalculate", 4, *vertices(pts)))
        for win in fa["windows"]:
            add(obj("Window", win["name"], "Window", fa["name"], None, 1, win["x0"], win["z0"], win["w"], win["h"]))
    C = geo["corners"]
    add(obj("BuildingSurface:Detailed", "roof", "Roof", "Roof", "House", None, "Outdoors", None,
            "SunExposed", "WindExposed", "autocalculate", 4,
            *vertices([(C[3][0], C[3][1], H), (C[0][0], C[0][1], H), (C[1][0], C[1][1], H), (C[2][0], C[2][1], H)])))
    add(obj("BuildingSurface:Detailed", "ground_floor", "Floor", "GroundFloor", "House", None, "Ground", None,
            "NoSun", "NoWind", "autocalculate", 4,
            *vertices([(C[2][0], C[2][1], 0), (C[1][0], C[1][1], 0), (C[0][0], C[0][1], 0), (C[3][0], C[3][1], 0)])))
    mass_area = {"first_floor_slab": footprint * (spec["floors"] - 1), "partitions": footprint * spec["floors"]}
    for key, im in I.INTERNAL_MASS.items():
        area = mass_area[key] * im["m2_per_m2"]
        if area > 0:
            add(obj("InternalMass", f"mass_{key}", f"Mass_{key}", "House", None, 2 * area))
    for shd in geo["shading"]:
        add(obj("Shading:Building:Detailed", shd["id"], None, 4, *vertices(shd["polygon"])))

    # --- internal gains ---
    add(obj("People", "Family", "House", "Occupancy", "People", spec["occupants"], None, None, 0.3, "autocalculate", "Activity"))
    add(obj("Lights", "Lights", "House", "Lighting", "Watts/Area", None, spec["lighting_w_m2"],
            None, 0, 0.37, 0.18, 1, "Lighting"))
    add(obj("ElectricEquipment", "Plugs", "House", "Equipment", "Watts/Area", None, I.EQUIPMENT_W_PER_M2, None, 0, 0.3, 0, "Plugs"))

    # --- air leakage and openable windows ---
    add(obj("ZoneInfiltration:DesignFlowRate", "Leakage", "House", "AlwaysOn", "AirChanges/Hour", None, None, None,
            spec["ach"], 1, 0, 0, 0))
    nv = I.NATURAL_VENT
    if mode == "ac":
        add(hourly_schedule("WindowsOpenable", "Fraction", [1 - a for a in spec["ac_hours"]]))  # closed while AC runs
    else:
        add(constant_schedule("WindowsOpenable", "Fraction", 1))
    max_in = nv["mixed_mode_ac_takes_over_c"] if mode == "mixed" else 100
    for fa in geo["facades"]:
        if fa["window_area"] > 0:
            add(obj("ZoneVentilation:WindandStackOpenArea", f"Vent_{fa['name']}", "House",
                    round(fa["window_area"] * spec["openable"], 3), "WindowsOpenable", "autocalculate",
                    round(fa["azimuth"], 1) % 360, ftf / 2, nv["discharge_coefficient"],
                    nv["open_when_indoor_above_c"], None, max_in, None, nv["open_when_cooler_outside_by_c"], None,
                    -100, None, nv["close_when_outdoor_above_c"], None, 40))

    # --- cooling: ideal loads (EnergyPlus reports the heat to remove; AC efficiency is applied in the game) ---
    if mode != "nv":
        add(constant_schedule("CoolSetpoint", "Temperature", spec["setpoint"]))
        add(constant_schedule("HeatSetpoint", "Temperature", I.HEATING_SETPOINT_C))
        add(constant_schedule("DualSetpointType", "AnyNumber", 4))
        add(obj("ThermostatSetpoint:DualSetpoint", "Setpoints", "HeatSetpoint", "CoolSetpoint"))
        add(obj("ZoneControl:Thermostat", "Thermostat", "House", "DualSetpointType", "ThermostatSetpoint:DualSetpoint", "Setpoints"))
        add(obj("ZoneHVAC:EquipmentConnections", "House", "HouseEquipment", "House Inlet", None, "House Air", "House Return"))
        add(obj("ZoneHVAC:EquipmentList", "HouseEquipment", "SequentialLoad", "ZoneHVAC:IdealLoadsAirSystem", "AC", 1, 1, None, None))
        add(obj("ZoneHVAC:IdealLoadsAirSystem", "AC", "ACAvailable", "House Inlet", None, None, 50, 13, 0.0156, 0.0077,
                "NoLimit", None, None, "NoLimit", None, None, "ACAvailable", "ACAvailable", "ConstantSensibleHeatRatio", 0.7, "None"))

    # --- outputs (SQLite only, to keep runs fast and small) ---
    yes_no = lambda b: "Yes" if b else "No"
    add(obj("OutputControl:Files", "No", "No", "No", yes_no(detailed_outputs), yes_no(detailed_outputs), "Yes", "No", "No",
            "No", "No", "No", "No", "No", "No", "No", "No", "Yes", "No", "No", "No", "No", "No", "No", "No", "No", "No",
            "No", "No", "No", "No", "No", "No"))  # 32 fields = EnergyPlus 24.2 IDD (26.2 has 33)
    add(obj("Output:SQLite", "Simple"))
    out = lambda key, var, freq: add(obj("Output:Variable", key, var, freq))
    for v in ["Zone Ideal Loads Supply Air Total Cooling Energy", "Zone Ideal Loads Supply Air Total Heating Energy"]:
        out("*", v, "Monthly")
    for v in ["Zone Lights Electricity Energy", "Zone Electric Equipment Electricity Energy"]:
        out("*", v, "Monthly")
    out("*", "Zone Operative Temperature", "Hourly")
    out("*", "Zone Ideal Loads Supply Air Total Cooling Rate", "Hourly")
    # Annual average rate (W) of conduction heat entering through each wall/roof; x 8.76 = kWh/yr
    out("*", "Surface Inside Face Conduction Heat Gain Rate", "RunPeriod")
    for v in ["Surface Window Transmitted Solar Radiation Energy",
              "Surface Window Heat Gain Energy", "Zone Infiltration Sensible Heat Gain Energy",
              "Zone Ventilation Sensible Heat Gain Energy", "Zone People Total Heating Energy",
              "Zone Lights Total Heating Energy", "Zone Electric Equipment Total Heating Energy"]:
        out("*", v, "RunPeriod")
    return "".join(parts)


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    outdir = I.ROOT / "sample"
    outdir.mkdir(exist_ok=True)
    p = outdir / "base.idf"
    p.write_text(make_idf(BASE_DESIGN, detailed_outputs=True), encoding="utf-8")
    geo = building_geometry(BASE_DESIGN)
    print(f"Wrote {p}  (row {index_of(BASE_DESIGN)})")
    for fa in geo["facades"]:
        print(f"  {fa['name']:7} faces {fa['compass']:2} ({fa['azimuth']:5.1f}°) {fa['kind']:5} "
              f"WWR {fa['wwr']:.0%} ({fa['wwr_group']}), window area {fa['window_area']:.1f} m²")
