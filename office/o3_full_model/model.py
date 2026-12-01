"""O3: full multi-zone EnergyPlus model of an office (proposed design) and its ECSBC 2024 baseline.

    design = default_design(template="L", sizes=dict(A1=60, A2=45, d=15), orientation=30, system="vrf")
    idf = build_idf(design)                      # the building as designed
    for b in baseline_designs(design): ...       # ECSBC Table 12-1 baseline, one per rotation (0/90/180/270)

Every number that comes from the code is marked [ECSBC <section>]; our own assumptions are marked [ASSUMPTION].
"""
import copy
import math
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "o2_geometry"))
sys.path.insert(0, str(HERE.parents[1] / "sim"))
from geometry import area, building_zones  # noqa: E402
from epw import monthly_means  # noqa: E402
from idd import idf_obj, plain  # noqa: E402

WEATHER = HERE.parents[1] / "sim" / "weather" / "IND_KA_Bengaluru.432950_TMYx.2011-2025.epw"
DDY = WEATHER.with_suffix(".ddy")
SITE = dict(name="Bengaluru", latitude=12.97, longitude=77.58, time_zone=5.5, elevation=920)

# ---------------- ECSBC office schedules (Table 12.13, Business - office, daytime; weekdays) ----------------
H = range(24)
SCHEDULES = {
    "occupancy": [0.20 if h == 8 else 0.95 if h in (9, 10, 11, 12, 14, 15, 16, 17) else 0.50 if h == 13 else 0.30 if h == 18 else 0.0 for h in H],
    "lighting": [0.90 if h in (8, 9, 10, 11, 12, 14, 15, 16) else 0.95 if h == 17 else 0.50 if h in (13, 18) else 0.30 if h == 19 else 0.10 for h in H],
    "equipment": [0.10 if h in (8, 19) else 0.90 if h in (9, 10, 11, 12, 14, 15, 16, 17) else 0.80 if h == 13 else 0.50 if h == 18 else 0.0 for h in H],
    "hvac": [1 if 7 <= h < 20 else 0 for h in H],
}
# [ASSUMPTION] weekends and holidays: building closed (night values, AC off). The code's table shows weekdays only.


def office_schedules(start=9, end=18, last=None):
    """The code's office day (Table 12.13) moved to other hours: people arrive at `start`, leave at `end`.
    Same shape as the code: arrival hour before `start`, lunch dip 13:00-14:00, last full hour, leaving hour,
    AC on 2 h before start until 2 h after end. `last` cuts the day short (Saturday half day)."""
    end_ = end if last is None else min(end, last)
    out = {k: [] for k in SCHEDULES}
    for h in H:
        arrive, occ, lunch = h == start - 1, start <= h < end_, h == 13 and start <= 13 < end_
        lastfull, leave, after = h == end_ - 1, h == end_, h == end_ + 1
        out["occupancy"].append(0.20 if arrive else 0.50 if lunch else 0.95 if occ else 0.30 if leave else 0.0)
        out["lighting"].append(0.90 if arrive else 0.50 if lunch else 0.95 if lastfull else 0.90 if occ else
                               0.50 if leave else 0.30 if after else 0.10)
        out["equipment"].append(0.10 if arrive or after else 0.80 if lunch else 0.90 if occ else 0.50 if leave else 0.0)
        out["hvac"].append(1 if start - 2 <= h < end_ + 2 else 0)
    return out


assert office_schedules(9, 18) == SCHEDULES, "the shifted schedule must reproduce ECSBC Table 12.13 at 9-18"

# ---------------- materials (conductivity W/mK, density kg/m3, specific heat J/kgK) ----------------
MAT = {
    "cement_plaster": (0.721, 1762, 840), "burnt_brick": (0.811, 1820, 880), "aac_block": (0.184, 642, 794),
    "rcc": (1.58, 2288, 880), "cement_screed": (0.72, 1800, 840), "ceramic_tile": (1.3, 2300, 840),
    "xps_insulation": (0.029, 35, 1470), "gypsum_board": (0.16, 800, 1090), "steel": (45.0, 7800, 500),
}   # values as in sim/inputs.py (ECBC/ENS material tables); gypsum and steel [ASSUMPTION, textbook values]
WALL_BASE = {   # inside -> outside (EnergyPlus lists outside first; reversed when written)
    "heavy": [("cement_plaster", 0.012), ("burnt_brick", 0.230), ("cement_plaster", 0.015)],
    "medium": [("cement_plaster", 0.012), ("aac_block", 0.200), ("cement_plaster", 0.015)],
    "light": [("gypsum_board", 0.0125)],          # + insulation + 1 mm steel skin outside (added in build_idf)
}
ROOF_BASE = [("cement_plaster", 0.012), ("rcc", 0.150), ("cement_screed", 0.040)]      # inside -> outside
R_SURF = {"wall": 0.17, "roof": 0.14}     # inside + outside film resistance, m2K/W (same convention as sim/inputs.py)

SYSTEMS = ("split", "vrf", "chiller_vav", "chiller_fcu")


def default_design(**changes):
    d = dict(
        template="rectangle", sizes=dict(L=40, W=20), orientation=0.0, floors=4, floor_height=3.6,
        wwr=dict(N=0.4, E=0.4, S=0.4, W=0.4), glass_u=2.8, glass_shgc=0.40, glass_vlt=0.5, overhang=0.0,
        wall_u=0.6, wall_mass="medium", roof_u=0.4, roof_reflectance=0.3, ach=0.3,
        lpd=9.5, epd=10.0, m2_per_person=20.0, oa_per_person=2.5, oa_per_area=0.3,   # O1 sign-off; ASHRAE 62.1 office
        system="vrf", cop=None, setpoint=24.0, self_shading=True, label="proposed",
        start=9, end=18, days=5,                       # office hours: code schedule at 9-18, 5 days (O5: editable)
        wall_absorptance=0.6, fins=0.0,                # wall colour (0.6 mid-tone) and side fin depth, m (O5)
    )
    d.update(changes)
    return d


# ---------------- ECSBC baseline (Table 12-1, §12.5.2) ----------------

def code_cop(system, cooling_kw):
    """Minimum efficiency used for the baseline (and as the proposed default). EnergyPlus wants a rated COP."""
    if system == "chiller_vav":                     # water-cooled chiller [ECSBC Table 12-4]
        return 4.7 if cooling_kw < 260 else 4.9 if cooling_kw < 530 else 5.4 if cooling_kw < 1050 else 5.8 if cooling_kw < 1580 else 6.3
    if system == "chiller_fcu":                     # air-cooled chiller [ECSBC Table 12-5]
        return 2.8 if cooling_kw < 260 else 3.0
    # VRF: the code gives ISEER 5.4-5.6 (Table 6.2) and a part-load curve (Table 12.4); a rated full-load COP is needed.
    # Split: BEE 3-star. [ASSUMPTION] rated COP 3.5 for both until the ISEER -> rated COP conversion is settled.
    return 3.5


def floor_area(design):
    return building_zones(design["template"], design["orientation"], design["floors"], **design["sizes"])["footprint_area"] * design["floors"]


def baseline_designs(design):
    """The four ECSBC baseline models (one per rotation); their results are averaged [ECSBC Table 12-1 4(a)]."""
    A = floor_area(design)
    g = gross_wall_by_group(design)
    total_wwr = sum(design["wwr"][k] * g[k] for k in g) / sum(g.values())
    scale = min(1.0, 0.40 / total_wwr) if total_wwr > 0 else 1.0          # window area: proposed or 40 %, smaller [4(c)]
    b = copy.deepcopy(design)
    b.update(
        wwr={k: v * scale for k, v in design["wwr"].items()},                 # same distribution over the facades [4(c)]
        glass_u=3.00, glass_shgc=0.25, overhang=0.0, fins=0.0,                # Table 5.9, Temperate, latitude < 15 N; no shading
        wall_u=0.63 if A < 10000 else 0.55,                                   # Table 5.6 (business < 10,000 m2 AGA)
        roof_u=0.26, roof_reflectance=0.70,                                   # Table 5.3; cool roof 0.70 [4(e)]
        lpd=9.5,                                                              # Table 7.1, office building
        system="vrf" if A <= 12500 else "chiller_vav", cop=None,              # Table 12.2 (conditioned area)
        self_shading=False,                                                   # "does not shade itself" [4(a)]
    )
    out = []
    for rot in (0, 90, 180, 270):
        r = copy.deepcopy(b)
        r["orientation"] = (design["orientation"] + rot) % 360
        r["label"] = f"baseline_{rot}"
        r["baseline"] = True
        out.append(r)
    return out


# ---------------- geometry helpers ----------------

def gross_wall_by_group(design):
    bz = building_zones(design["template"], design["orientation"], design["floors"], **design["sizes"])
    g = dict(N=0.0, E=0.0, S=0.0, W=0.0)
    for z in bz["plan"]:
        if z["kind"] == "perimeter":
            g[z["group"]] += z["wall_length"] * design["floor_height"] * design["floors"]
    return g


def _wall(p, q, z0, z1):
    """Wall on plan edge p->q (zone on the left). Vertices counter-clockwise seen from outside, upper-left first."""
    return [(p[0], p[1], z1), (p[0], p[1], z0), (q[0], q[1], z0), (q[0], q[1], z1)]


def _window(p, q, z0, H, wwr):
    """A centred horizontal band of glass with area = wwr x wall area. Returns (vertices, height) or None."""
    L = math.dist(p, q)
    if wwr <= 0 or L < 1.0:
        return None
    w = L - 0.2                                        # 10 cm of wall at each end
    h = wwr * L * H / w
    if h > H - 0.2:
        raise ValueError(f"WWR {wwr:.2f} does not fit on a {L:.1f} m wall")
    sill = max(0.1, min(0.9, H - 0.1 - h))             # [ASSUMPTION] 0.9 m sill, lowered if the band is tall
    a = (p[0] + (q[0] - p[0]) * 0.1 / L, p[1] + (q[1] - p[1]) * 0.1 / L)
    b = (q[0] - (q[0] - p[0]) * 0.1 / L, q[1] - (q[1] - p[1]) * 0.1 / L)
    return _wall(a, b, z0 + sill, z0 + sill + h), h


def _core_pieces(core):
    """Floor pieces of the core: one polygon, or for a courtyard ring four quads (EnergyPlus floors can't have holes)."""
    if not core["holes"]:
        return [core["polygon"]]
    outer, hole = core["polygon"], core["holes"][0]
    near = [min(hole, key=lambda h: math.dist(h, o)) for o in outer]
    return [[outer[k], outer[(k + 1) % len(outer)], near[(k + 1) % len(outer)], near[k]] for k in range(len(outer))]


# ---------------- IDF writing ----------------

def _construction(name, layers_in_out, absorptance=None, thermal_abs=0.9):
    """Material objects + a Construction (outside layer first)."""
    out, names = [], []
    for i, (m, t) in enumerate(reversed(layers_in_out)):
        k, rho, cp = MAT[m]
        outer = i == 0
        sa = absorptance if (outer and absorptance is not None) else 0.7
        mname = f"{name}_{i}_{m}"
        out.append(idf_obj("Material", name=mname, roughness="MediumRough", thickness=round(t, 5), conductivity=k,
                           density=rho, specific_heat=cp, thermal_absorptance=thermal_abs if outer else 0.9,
                           solar_absorptance=sa, visible_absorptance=sa))
        names.append(mname)
    out.append(plain("Construction", name, *names))
    return out


def _with_insulation(base, u, r_surf, outside=True):
    """Add XPS (outside the mass, as the code wants for roofs) so the assembly U-value hits `u`. Returns (layers, actual U)."""
    r_base = r_surf + sum(t / MAT[m][0] for m, t in base)
    t = MAT["xps_insulation"][0] * (1 / u - r_base)
    if t <= 0.001:                                    # bare assembly already at or below the target
        return base, 1 / r_base
    layers = base + [("xps_insulation", t)] if outside else [("xps_insulation", t)] + base
    return layers, u


def _day(values24):
    f = []
    for h in range(24):
        if h == 23 or values24[h + 1] != values24[h]:
            f += [f"Until: {h + 1:02d}:00", values24[h]]
    return f


def _schedule(name, values24, weekend=None, saturday=None):
    """Weekdays (and the summer design day) follow values24; Saturday its own day if given; other days closed."""
    weekend = values24[0] if weekend is None else weekend      # building closed: the night value all day
    f = [name, "Fraction", "Through: 12/31", "For: Weekdays SummerDesignDay", *_day(values24)]
    if saturday is not None:
        f += ["For: Saturday", *_day(saturday)]
    f += ["For: AllOtherDays", "Until: 24:00", weekend]
    return plain("Schedule:Compact", *f)


def design_schedules(design):
    """(weekday, saturday or None) per schedule: code hours by default; 5.5 days = Saturday until 13:00."""
    wk = office_schedules(design["start"], design["end"])
    sat = None
    if design["days"] == 6:
        sat = wk
    elif design["days"] == 5.5:
        sat = office_schedules(design["start"], design["end"], last=13)
    return {k: (wk[k], sat[k] if sat else None) for k in wk}


def _design_days():
    """Copy Bengaluru's 99.6 % heating and 1 % cooling design days from the .ddy file (sizing runs) [ECSBC 12.5.2(6)]."""
    lines = DDY.read_text(encoding="latin-1").splitlines()
    text = "\n".join(line.split("!")[0].rstrip() for line in lines)      # drop comments (one contains a ';')
    out = []
    # Annual 1 % days alone miss the south facade's winter-sun peak (low sun Dec-Feb), so add the 12 monthly 2 % days;
    # the humid (wet-bulb) day sizes moisture removal for the monsoon. Each zone is sized on its own worst day.
    months = "January February March April May June July August September October November December".split()
    for want in ("Ann Htg 99.6% Condns DB,", "Ann Clg 1% Condns DB=>MWB,", "Ann Clg 1% Condns WB=>MDB,",
                 *[f"{m} 2% Condns DB=>MCWB," for m in months]):
        i = text.index(want)
        start = text.rindex("SizingPeriod:DesignDay,", 0, i)
        out.append(text[start: text.index(";", i) + 1] + "\n")
    return out


def _hvac(design, zone_names, floors_of_zone, cooling_kw_guess):
    sysname = design["system"]
    big = floor_area(design) > 20000
    cop = design["cop"] or code_cop(sysname, cooling_kw_guess)
    oa = dict(outdoor_air_method="Sum", outdoor_air_flow_rate_per_person=design["oa_per_person"] / 1000,
              outdoor_air_flow_rate_per_zone_floor_area=design["oa_per_area"] / 1000)       # [ASHRAE 62.1 office]
    # DX fan power 0.176 W per m3/h = 633.6 W per m3/s [ECSBC 12.5.2(c)1]: 0.6 efficiency x 380.16 Pa
    dx_fan = dict(supply_fan_total_efficiency=0.6, supply_fan_delta_pressure=380.16)
    autosize = dict(cooling_coil_gross_rated_total_capacity="autosize", cooling_coil_gross_rated_sensible_heat_ratio="autosize")
    # Setpoint during AC hours, 32 C otherwise (AC is off then anyway). Without the night value EnergyPlus sizes the
    # equipment as if 24 C were held all night and never sees the 07:00 pull-down -> too small, unmet hours in the morning.
    wk, sat = design_schedules(design)["hvac"]
    setp = lambda day: [design["setpoint"] if on else 32.0 for on in day]
    out = [_schedule("CoolingSP", setp(wk), weekend=32.0, saturday=setp(sat) if sat else None).replace("Fraction", "Any Number", 1),
           idf_obj("HVACTemplate:Thermostat", name="Office", constant_heating_setpoint=10.0,
                   cooling_setpoint_schedule_name="CoolingSP")]
    if sysname == "ideal":       # removes exactly the heat needed, no equipment: pure building physics (O4 loads test)
        for z in zone_names:
            out.append(idf_obj("HVACTemplate:Zone:IdealLoadsAirSystem", zone_name=z, template_thermostat_name="Office",
                               system_availability_schedule_name="HVAC", **oa))
        out.append(plain("Output:Variable", "*", "Zone Ideal Loads Supply Air Total Cooling Energy", "Hourly"))
    elif sysname == "split":
        for z in zone_names:
            out.append(idf_obj("HVACTemplate:Zone:PTAC", zone_name=z, template_thermostat_name="Office",
                               system_availability_schedule_name="HVAC", supply_fan_operating_mode_schedule_name="HVAC",
                               cooling_coil_gross_rated_cooling_cop=cop, heating_coil_type="Electric", **oa, **dx_fan, **autosize))
    elif sysname == "vrf":
        out.append(idf_obj("HVACTemplate:System:VRF", name="VRF", system_availability_schedule_name="HVAC",
                           gross_rated_cooling_cop=cop, master_thermostat_priority_control_type="LoadPriority"))
        for z in zone_names:
            out.append(idf_obj("HVACTemplate:Zone:VRF", zone_name=z, template_vrf_system_name="VRF",
                               template_thermostat_name="Office", system_availability_schedule_name="HVAC",
                               supply_fan_operating_mode_schedule_name="HVAC", heat_pump_heating_coil_type="None", **oa, **dx_fan, **autosize))
    else:
        water = sysname == "chiller_vav"
        out.append(idf_obj("HVACTemplate:Plant:ChilledWaterLoop", name="CHW", pump_schedule_name="HVAC",
                           chilled_water_design_setpoint=6.7, loop_design_delta_temperature=6.6,          # [ECSBC 12.5.2(g)]
                           chilled_water_pump_configuration="ConstantPrimaryVariableSecondary",         # [12.5.2(i)]
                           condenser_water_design_setpoint=29.4))                                        # [12.5.2(j)]
        n = 1 if cooling_kw_guess < 1055 else 2                                                           # [Table 12-6]
        kind = "ElectricScrewChiller" if cooling_kw_guess <= 2110 else "ElectricCentrifugalChiller"
        if not water:
            kind = "ElectricScrewChiller"
        for i in range(n):
            out.append(idf_obj("HVACTemplate:Plant:Chiller", name=f"Chiller{i + 1}", chiller_type=kind, capacity="autosize",
                               nominal_cop=cop, condenser_type="WaterCooled" if water else "AirCooled", priority=i + 1,
                               sizing_factor=round(1 / n, 4)))
        if water:
            out.append(idf_obj("HVACTemplate:Plant:Tower", name="Tower", tower_type="TwoSpeed",                # [12.5.2(j)]
                               high_speed_nominal_capacity="autosize", high_speed_fan_power="autosize",
                               low_speed_nominal_capacity="autosize", low_speed_fan_power="autosize",
                               free_convection_capacity="autosize", priority=1))
            for fl in sorted(set(floors_of_zone.values())):                                               # one AHU per floor [Table 12.2 note 3]
                out.append(idf_obj("HVACTemplate:System:VAV", name=f"AHU_{fl}", system_availability_schedule_name="HVAC",
                                   supply_fan_total_efficiency=0.6, supply_fan_delta_pressure=622.0,    # [12.5.2(c)3] 622 Pa
                                   cooling_coil_type="ChilledWater", cooling_coil_design_setpoint=12.8,
                                   heating_coil_type="None",
                                   # air economizer only for buildings > 20,000 m2 built-up area, high limit 24 C [ECSBC 6.3.5]
                                   economizer_type="FixedDryBulb" if big else "NoEconomizer",
                                   economizer_upper_temperature_limit=24.0 if big else None,
                                   supply_fan_part_load_power_coefficients="ASHRAE90.1-2004AppendixG"))  # = ECSBC Table 12.5
            for z in zone_names:
                out.append(idf_obj("HVACTemplate:Zone:VAV", zone_name=z, template_vav_system_name=f"AHU_{floors_of_zone[z]}",
                                   template_thermostat_name="Office", constant_minimum_air_flow_fraction=0.3,  # [ASSUMPTION]
                                   reheat_coil_type="None", **oa,
                                   zone_cooling_design_supply_air_temperature_input_method="TemperatureDifference",
                                   zone_cooling_design_supply_air_temperature_difference=11.0))           # [12.5.2(d)]
        else:
            for z in zone_names:
                out.append(idf_obj("HVACTemplate:Zone:FanCoil", zone_name=z, template_thermostat_name="Office",
                                   system_availability_schedule_name="HVAC", capacity_control_method="CyclingFan",
                                   heating_coil_type="Electric", **oa, **dx_fan))
    return out


def build_idf(design, timestep=6, shadow_days=7, only=None, layout=None):
    """only: set of zone names to keep; their inside walls become adiabatic (a zone simulated on its own, O4).
    layout: (plan, floors) to use instead of the design's own zoning (standard shoebox pieces, O4)."""
    bz = building_zones(design["template"], design["orientation"], design["floors"], **design["sizes"])
    if layout:
        bz = {**bz, "plan": layout[0], "floors": layout[1]}
    plan, H = bz["plan"], design["floor_height"]
    core = plan[-1]
    has_core = core["area"] > 1e-3
    A_total = bz["footprint_area"] * design["floors"]
    add = []

    # --- simulation control ---
    add.append(plain("Version", "24.2"))
    add.append(idf_obj("SimulationControl", do_zone_sizing_calculation="Yes", do_system_sizing_calculation="Yes",
                       do_plant_sizing_calculation="Yes", run_simulation_for_sizing_periods="No",
                       run_simulation_for_weather_file_run_periods="Yes"))
    solar = "FullExterior" if design["self_shading"] else "MinimalShadowing"   # baseline: no self-shading [Table 12-1 4(a)]
    add.append(idf_obj("Building", name=design["label"], north_axis=0, terrain="City",
                       solar_distribution=solar, maximum_number_of_warmup_days=25, minimum_number_of_warmup_days=6))
    add.append(plain("ShadowCalculation", "PolygonClipping", "Periodic", shadow_days, 15000))
    add.append(plain("Timestep", timestep))
    add.append(plain("GlobalGeometryRules", "UpperLeftCorner", "Counterclockwise", "World"))
    add.append(plain("Site:Location", SITE["name"], SITE["latitude"], SITE["longitude"], SITE["time_zone"], SITE["elevation"]))
    add.append(plain("Site:GroundTemperature:BuildingSurface", *[round(t, 1) for t in monthly_means(WEATHER)]))  # as house model
    add.append(plain("RunPeriod", "Year", 1, 1, None, 12, 31, None, "Monday", "Yes", "No", "No", "Yes", "Yes"))
    add += _design_days()
    add.append(idf_obj("Sizing:Parameters", heating_sizing_factor=1.25, cooling_sizing_factor=1.15))  # [ECSBC 12.5.2(6)]

    # --- schedules ---
    add.append(plain("ScheduleTypeLimits", "Fraction", 0, 1, "Continuous"))
    add.append(plain("ScheduleTypeLimits", "Any Number"))
    for k, (wk, sat) in design_schedules(design).items():
        add.append(_schedule(k.upper() if k == "hvac" else k.capitalize(), wk, saturday=sat))
    add.append(plain("Schedule:Compact", "AlwaysOn", "Fraction", "Through: 12/31", "For: AllDays", "Until: 24:00", 1))
    add.append(plain("Schedule:Compact", "Activity", "Any Number", "Through: 12/31", "For: AllDays", "Until: 24:00", 120))  # [ASSUMPTION] W/person

    # --- constructions ---
    wall_layers, wall_u = _with_insulation(WALL_BASE[design["wall_mass"]], design["wall_u"], R_SURF["wall"])
    if design["wall_mass"] == "light":
        wall_layers = wall_layers + [("steel", 0.001)]      # metal skin outside the insulation; adds ~nothing to R
    roof_layers, roof_u = _with_insulation(ROOF_BASE, design["roof_u"], R_SURF["roof"])
    add += _construction("ExtWall", wall_layers, absorptance=design["wall_absorptance"])   # wall colour (default 0.6 mid-tone)
    add += _construction("Roof", roof_layers, absorptance=1 - design["roof_reflectance"], thermal_abs=0.75)  # emittance 0.75 [4(e)]
    add += _construction("Partition", [("gypsum_board", 0.025)])
    slab = [("ceramic_tile", 0.010), ("rcc", 0.150), ("cement_plaster", 0.012)]      # floor surface: room side (tile) -> below
    add += _construction("FloorSlab", slab)
    add += _construction("CeilingSlab", list(reversed(slab)))                        # ceiling surface: room side (plaster) -> above
    add += _construction("GroundSlab", [("ceramic_tile", 0.010), ("rcc", 0.150)])
    add.append(idf_obj("WindowMaterial:SimpleGlazingSystem", name="Glass", u_factor=design["glass_u"],
                       solar_heat_gain_coefficient=design["glass_shgc"], visible_transmittance=design["glass_vlt"]))
    add.append(plain("Construction", "Window", "Glass"))

    # --- zones, surfaces, loads ---
    floors = {"single": 0, "ground": 0, "middle": 1, "top": design["floors"] - 1}
    zone_names, floor_of = [], {}
    n_windows = 0
    for ftype, mult in bz["floors"]:
        z0 = floors[ftype] * H
        z1 = z0 + H
        ground = ftype in ("single", "ground")
        roof = ftype in ("single", "top")
        zones = [z for z in plan if z["kind"] == "perimeter"] + ([core] if has_core else [])
        for zi, z in enumerate(zones):
            zn = f"{ftype}_{'core' if z['kind'] == 'core' else 'p%d_%s' % (zi, z['group'])}"
            if only is not None and zn not in only:
                continue
            zone_names.append(zn)
            floor_of[zn] = ftype
            add.append(idf_obj("Zone", name=zn, multiplier=mult, ceiling_height=H))
            pieces = _core_pieces(z) if z["kind"] == "core" else [z["polygon"]]
            for pi, poly in enumerate(pieces):
                fl = [(x, y, z0) for x, y in reversed(poly)]
                ce = [(x, y, z1) for x, y in poly]
                add.append(_surface(f"{zn}_floor{pi}", "Floor", "GroundSlab" if ground else "FloorSlab", zn,
                                    "Ground" if ground else "Adiabatic", fl))
                add.append(_surface(f"{zn}_ceil{pi}", "Roof" if roof else "Ceiling", "Roof" if roof else "CeilingSlab", zn,
                                    "Outdoors" if roof else "Adiabatic", ce))
            # walls
            if z["kind"] == "perimeter":
                p, q, wq, wp = z["polygon"]
                ext = f"{zn}_ext"
                add.append(_surface(ext, "Wall", "ExtWall", zn, "Outdoors", _wall(p, q, z0, z1)))
                win = _window(p, q, z0, H, design["wwr"][z["group"]])
                if win:
                    verts, h = win
                    n_windows += 1
                    add.append(plain("FenestrationSurface:Detailed", f"{zn}_win", "Window", "Window", ext, None, None, None, 1, 4,
                                     *[c for v in verts for c in v]))
                    if design["fins"] >= 0.05:                   # a vertical fin on each side (thinner = none; EnergyPlus cannot draw it)
                        add.append(idf_obj("Shading:Fin", name=f"{zn}_fins", window_or_door_name=f"{zn}_win",
                                           left_extension_from_window_door=0, left_distance_above_top_of_window=0,
                                           left_distance_below_bottom_of_window=0, left_tilt_angle_from_window_door=90,
                                           left_depth=design["fins"], right_extension_from_window_door=0,
                                           right_distance_above_top_of_window=0, right_distance_below_bottom_of_window=0,
                                           right_tilt_angle_from_window_door=90, right_depth=design["fins"]))
                    if design["overhang"] >= 0.05:
                        add.append(idf_obj("Shading:Overhang", name=f"{zn}_overhang", window_or_door_name=f"{zn}_win",
                                           height_above_window_or_door=0, tilt_angle_from_window_door=90,
                                           left_extension_from_window_door_width=0, right_extension_from_window_door_width=0,
                                           depth=design["overhang"]))
                # internal edges: to neighbours (q->wq and wp->p) and to the core (wq->wp)
                for k, (a, b) in enumerate(((q, wq), (wq, wp), (wp, p))):
                    if math.dist(a, b) < 1e-6:
                        continue
                    add.append(_interior(zn, ftype, a, b, z0, z1, adiabatic=only is not None or (not has_core and k == 1)))
            else:
                rings = [z["polygon"], *z["holes"]]
                for r in rings:
                    for i in range(len(r)):
                        a, b = r[i], r[(i + 1) % len(r)]
                        if math.dist(a, b) > 1e-6:
                            add.append(_interior(zn, ftype, a, b, z0, z1, adiabatic=only is not None))
            # loads [O1 sign-off; ECSBC schedules]
            add.append(idf_obj("People", name=f"{zn}_people", zone_or_zonelist_or_space_or_spacelist_name=zn,
                               number_of_people_schedule_name="Occupancy", number_of_people_calculation_method="Area/Person",
                               floor_area_per_person=design["m2_per_person"], fraction_radiant=0.3,
                               activity_level_schedule_name="Activity"))
            add.append(idf_obj("Lights", name=f"{zn}_lights", zone_or_zonelist_or_space_or_spacelist_name=zn, schedule_name="Lighting",
                               design_level_calculation_method="Watts/Area", watts_per_floor_area=design["lpd"]))
            add.append(idf_obj("ElectricEquipment", name=f"{zn}_equip", zone_or_zonelist_or_space_or_spacelist_name=zn,
                               schedule_name="Equipment", design_level_calculation_method="Watts/Area",
                               watts_per_floor_area=design["epd"]))
            if z["kind"] == "perimeter":
                add.append(idf_obj("ZoneInfiltration:DesignFlowRate", name=f"{zn}_infil", zone_or_zonelist_or_space_or_spacelist_name=zn,
                                   schedule_name="AlwaysOn", design_flow_rate_calculation_method="AirChanges/Hour",
                                   air_changes_per_hour=design["ach"]))

    add += _hvac(design, zone_names, floor_of, cooling_kw_guess=0.12 * A_total)   # shortcut: chiller size guessed at 120 W/m2, refine with a sizing pass if it matters

    # --- outputs ---
    add.append(plain("Output:SQLite", "SimpleAndTabular"))
    add.append(plain("Output:Table:SummaryReports", "AllSummary"))
    add.append(plain("OutputControl:Table:Style", "Comma"))
    add.append(plain("Output:Diagnostics", "DisplayExtraWarnings"))
    meta = dict(floor_area=A_total, wall_u=wall_u, roof_u=roof_u, zones=len(zone_names), windows=n_windows,
                gross_wall=gross_wall_by_group(design))
    return "".join(add), meta


def _surface(name, kind, cons, zone, boundary, verts, other=None):
    sun = "SunExposed" if boundary == "Outdoors" else "NoSun"
    wind = "WindExposed" if boundary == "Outdoors" else "NoWind"
    return plain("BuildingSurface:Detailed", name, kind, cons, zone, None, boundary, other, sun, wind, None, len(verts),
                 *[round(c, 4) for v in verts for c in v])


def _edge_id(a, b):
    r = lambda p: f"{p[0]:.2f}_{p[1]:.2f}"
    return f"{r(a)}_{r(b)}"           # IDF names can't contain commas


def _interior(zn, ftype, a, b, z0, z1, adiabatic=False):
    """Partition on plan edge a->b of zone zn; paired by name with the surface on b->a of the zone on the other side.
    adiabatic: no zone on the other side (no core, or a zone simulated on its own) -> no heat through it."""
    if adiabatic:
        return _surface(f"{zn}_in{_edge_id(a, b)}", "Wall", "Partition", zn, "Adiabatic", _wall(a, b, z0, z1))
    me = f"{ftype}_E{_edge_id(a, b)}"
    other = f"{ftype}_E{_edge_id(b, a)}"
    return _surface(me, "Wall", "Partition", zn, "Surface", _wall(a, b, z0, z1), other)
