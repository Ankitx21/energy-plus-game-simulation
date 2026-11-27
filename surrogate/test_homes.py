"""
Real-home test set: typical Bengaluru homes, used ONLY to test the trained model (never to train it).

Random training buildings come from the same sampling as the random test buildings, so they can make
the model look better than it is on houses people actually build. These homes are realistic
combinations instead: 8 Bengaluru housing types x 8 homes each, drawn from narrow ranges per type.

How a type is written:  (lo, hi) = uniform between · [a, b, ...] = pick one, then resolve it ·
{...} = several inputs chosen together (a material package) · plain value = fixed.

Usage:  .venv/Scripts/python surrogate/test_homes.py   -> surrogate/samples/test_homes.jsonl
"""
import json
import random
from pathlib import Path

from sample import problems

HERE = Path(__file__).resolve().parent
PER_TYPE = 8

# ── material packages (U-value W/m²K, heat capacity kJ/m²K, outside solar absorptance) ──
BRICK_230 = {"wall_u": (1.95, 2.15), "wall_heat_capacity": (380, 410)}               # burnt clay brick, plastered
CONCRETE_BLOCK = {"wall_u": (2.3, 2.7), "wall_heat_capacity": (330, 400)}            # solid concrete block 200 mm
HOLLOW_BLOCK = {"wall_u": (2.1, 2.5), "wall_heat_capacity": (220, 280)}              # hollow concrete block 200 mm
FLY_ASH_BRICK = {"wall_u": (1.9, 2.3), "wall_heat_capacity": (340, 390)}
AAC_200 = {"wall_u": (0.7, 0.95), "wall_heat_capacity": (125, 160)}                  # AAC block, plastered
RAMMED_EARTH = {"wall_u": (1.9, 2.3), "wall_heat_capacity": (470, 540)}              # 300 mm stabilised
CSEB_230 = {"wall_u": (2.1, 2.5), "wall_heat_capacity": (400, 440)}                  # compressed stabilised earth block
PAINT_LIGHT, PAINT_MID = {"wall_abs": (0.30, 0.45)}, {"wall_abs": (0.45, 0.60)}
EXPOSED_BRICK, EARTH = {"wall_abs": (0.65, 0.75)}, {"wall_abs": (0.60, 0.70)}

ROOF_BARE = {"roof_u": 3.25, "roof_abs": (0.65, 0.80)}                               # RCC + screed, grey
ROOF_BBC = {"roof_u": (2.0, 2.4), "roof_abs": (0.60, 0.75)}                          # + brick-bat coba weathering course
ROOF_COOL = {"roof_u": (2.0, 3.25), "roof_abs": (0.25, 0.35)}                        # white / reflective coating
ROOF_INSULATED = {"roof_u": (0.45, 0.9), "roof_abs": (0.30, 0.70)}                   # XPS / PUF over the slab

SINGLE_CLEAR = {"glass_u": 5.8, "glass_shgc": (0.78, 0.82)}
SINGLE_TINTED = {"glass_u": 5.8, "glass_shgc": (0.55, 0.65)}
SINGLE_REFLECTIVE = {"glass_u": (5.2, 5.8), "glass_shgc": (0.30, 0.40)}
DOUBLE_CLEAR = {"glass_u": (2.7, 3.0), "glass_shgc": (0.65, 0.72)}
DOUBLE_LOWE = {"glass_u": (1.6, 2.0), "glass_shgc": (0.25, 0.42)}

FACING = [(0, 8), (172, 180), (82, 98)]   # Bengaluru streets: plots face N-S or E-W, long axis within ~8°
NO_AC = {"cooling": "nv", "setpoint": 26, "ac_hours": "nights"}
AC_NIGHTS = {"cooling": "ac", "setpoint": (23, 26), "ac_hours": "nights"}
AC_EVENINGS = {"cooling": "ac", "setpoint": (22, 25), "ac_hours": "nights_afternoons"}
AC_ALL_DAY = {"cooling": "ac", "setpoint": (22, 24), "ac_hours": "all_day"}
MIXED = {"cooling": "mixed", "setpoint": 28, "ac_hours": ["nights", "nights_afternoons"]}

TYPES = {
    "site_30x40_g1": {  # the commonest independent house: 30x40 ft site, ground + 1
        "about": "30x40 ft site, G+1 family house, brick or concrete block, chajjas, fans or bedroom AC",
        "area": (140, 190), "floors": 2, "aspect": (1.2, 1.5), "orientation": FACING,
        "wwr_n": (0.12, 0.22), "wwr_s": (0.12, 0.22), "wwr_e": (0.12, 0.22), "wwr_w": (0.12, 0.22),
        "glass": [SINGLE_CLEAR, SINGLE_CLEAR, SINGLE_TINTED], "shading": "overhang", "chajja_depth": (0.45, 0.6),
        "wall": [{**BRICK_230, **PAINT_MID}, {**CONCRETE_BLOCK, **PAINT_MID}], "roof": [ROOF_BARE, ROOF_BBC],
        "ach": (0.8, 1.2), "cool": [NO_AC, AC_NIGHTS], "openable": (0.45, 0.55), "occupants": (4, 6),
        "lighting_w_m2": (2.5, 4.0),
    },
    "site_20x30_narrow": {  # small urban plot built up 3-4 floors
        "about": "20x30 ft site, G+2 / G+3 narrow house, concrete block, small side windows",
        "area": (110, 165), "floors": [3, 4], "aspect": (1.3, 1.6), "orientation": FACING,
        "wwr_n": (0.15, 0.25), "wwr_s": (0.15, 0.25), "wwr_e": (0.05, 0.10), "wwr_w": (0.05, 0.10),
        "glass": SINGLE_CLEAR, "shading": "overhang", "chajja_depth": (0.45, 0.6),
        "wall": [{**CONCRETE_BLOCK, **PAINT_MID}, {**HOLLOW_BLOCK, **PAINT_MID}], "roof": ROOF_BARE,
        "ach": (0.8, 1.2), "cool": [NO_AC, AC_NIGHTS], "openable": (0.45, 0.55), "occupants": (4, 7),
        "lighting_w_m2": (3.0, 5.0),
    },
    "villa_40x60": {  # larger modern house
        "about": "40x60 ft site, modern G+1 villa, AAC, better glass, deep overhangs, AC evenings",
        "area": (280, 400), "floors": 2, "aspect": (1.3, 1.8), "orientation": FACING,
        "wwr_n": (0.25, 0.40), "wwr_s": (0.25, 0.40), "wwr_e": (0.20, 0.35), "wwr_w": (0.20, 0.35),
        "glass": [DOUBLE_CLEAR, DOUBLE_LOWE, SINGLE_TINTED],
        "shade": [{"shading": "overhang", "chajja_depth": (0.6, 1.0)}, {"shading": "louvres", "chajja_depth": 0.6}],
        "wall": {**AAC_200, **PAINT_LIGHT}, "roof": [ROOF_INSULATED, ROOF_COOL],
        "ach": (0.4, 0.7), "cool": [AC_EVENINGS, AC_ALL_DAY, AC_NIGHTS], "openable": (0.3, 0.5), "occupants": (4, 6),
        "lighting_w_m2": (2.0, 3.0),
    },
    "gated_villa_glass": {  # glass-heavy gated-community villa
        "about": "gated-community villa, large glazing, double low-e, AAC, cool roof, AC most of the day",
        "area": (300, 500), "floors": [2, 3], "aspect": (1.2, 2.0), "orientation": (0, 180),
        "wwr_n": (0.35, 0.45), "wwr_s": (0.35, 0.45), "wwr_e": (0.25, 0.40), "wwr_w": (0.25, 0.40),
        "glass": [DOUBLE_LOWE, SINGLE_REFLECTIVE], "shade": [{"shading": "louvres", "chajja_depth": 0.6},
                                                           {"shading": "none", "chajja_depth": 0.6},
                                                           {"shading": "overhang", "chajja_depth": (0.9, 1.2)}],
        "wall": {**AAC_200, **PAINT_LIGHT}, "roof": [ROOF_COOL, ROOF_INSULATED],
        "ach": (0.4, 0.6), "cool": [AC_EVENINGS, AC_ALL_DAY], "openable": (0.25, 0.4), "occupants": (4, 8),
        "lighting_w_m2": (2.0, 3.0),
    },
    "compact_older": {  # small single-storey home, older or low-income
        "about": "compact single-storey older home, exposed or painted brick, bare roof, leaky, fans only",
        "area": (60, 100), "floors": 1, "aspect": (1.0, 1.6), "orientation": FACING,
        "wwr_n": (0.08, 0.15), "wwr_s": (0.08, 0.15), "wwr_e": (0.05, 0.12), "wwr_w": (0.05, 0.12),
        "glass": SINGLE_CLEAR, "shade": [{"shading": "overhang", "chajja_depth": (0.3, 0.45)},
                                         {"shading": "none", "chajja_depth": 0.45}],
        "wall": [{**BRICK_230, **EXPOSED_BRICK}, {**BRICK_230, **PAINT_MID}], "roof": ROOF_BARE,
        "ach": (1.0, 1.5), "cool": NO_AC, "openable": (0.45, 0.55), "occupants": (3, 6),
        "lighting_w_m2": (4.0, 6.0),
    },
    "eco_earth": {  # passive / earth-built home
        "about": "eco home: rammed earth or CSEB, deep overhangs, insulated or brick-bat coba roof, fans or mixed",
        "area": (120, 250), "floors": [1, 2], "aspect": (1.3, 2.5), "orientation": [(80, 100), (0, 10)],
        "wwr_n": (0.18, 0.28), "wwr_s": (0.15, 0.25), "wwr_e": (0.08, 0.15), "wwr_w": (0.08, 0.15),
        "glass": SINGLE_CLEAR, "shading": "overhang", "chajja_depth": (0.75, 1.2),
        "wall": [{**RAMMED_EARTH, **EARTH}, {**CSEB_230, **EARTH}], "roof": [ROOF_INSULATED, ROOF_BBC, ROOF_COOL],
        "ach": (0.8, 1.2), "cool": [NO_AC, NO_AC, MIXED], "openable": (0.6, 0.8), "occupants": (3, 5),
        "lighting_w_m2": (2.0, 3.0),
    },
    "builder_g2_rental": {  # owner + rental floors, simulated as one building
        "about": "builder G+2 with rental floors, concrete block, many occupants, some bedroom AC",
        "area": (250, 400), "floors": 3, "aspect": (1.2, 1.6), "orientation": FACING,
        "wwr_n": (0.15, 0.25), "wwr_s": (0.15, 0.25), "wwr_e": (0.10, 0.20), "wwr_w": (0.10, 0.20),
        "glass": [SINGLE_CLEAR, SINGLE_TINTED], "shading": "overhang", "chajja_depth": (0.45, 0.6),
        "wall": [{**CONCRETE_BLOCK, **PAINT_MID}, {**HOLLOW_BLOCK, **PAINT_MID}, {**FLY_ASH_BRICK, **PAINT_MID}],
        "roof": [ROOF_BARE, ROOF_BBC], "ach": (0.8, 1.0), "cool": [NO_AC, AC_NIGHTS],
        "openable": (0.45, 0.55), "occupants": (8, 10), "lighting_w_m2": (3.0, 5.0),
    },
    "modern_midsize_mixed": {  # newer mid-size house that runs fans first, AC when hot
        "about": "newer mid-size house, AAC or fly ash brick, chajjas, mixed-mode (fans first, AC above 28 °C)",
        "area": (150, 250), "floors": 2, "aspect": (1.3, 2.0), "orientation": FACING,
        "wwr_n": (0.18, 0.30), "wwr_s": (0.18, 0.30), "wwr_e": (0.12, 0.22), "wwr_w": (0.12, 0.22),
        "glass": [SINGLE_CLEAR, DOUBLE_CLEAR], "shading": "overhang", "chajja_depth": (0.6, 0.9),
        "wall": [{**AAC_200, **PAINT_LIGHT}, {**FLY_ASH_BRICK, **PAINT_LIGHT}], "roof": [ROOF_COOL, ROOF_INSULATED],
        "ach": (0.6, 0.9), "cool": MIXED, "openable": (0.5, 0.7), "occupants": (3, 5),
        "lighting_w_m2": (2.0, 3.0),
    },
}


def resolve(v, rng):
    if isinstance(v, list):
        return resolve(rng.choice(v), rng)
    if isinstance(v, tuple):
        return rng.uniform(*v)
    if isinstance(v, dict):
        return {k: resolve(x, rng) for k, x in v.items()}
    return v


def test_homes(seed: int = 7) -> list:
    rng = random.Random(seed)
    homes = []
    for name, t in TYPES.items():
        for i in range(PER_TYPE):
            x = {}
            for k, v in t.items():
                if k == "about":
                    continue
                r = rng.randint(*v) if k == "occupants" else resolve(v, rng)
                x.update(r if isinstance(r, dict) else {k: r})
            x = {k: round(v, 4) if isinstance(v, float) else v for k, v in x.items()}
            assert not problems(x), (name, problems(x))
            homes.append({"id": f"{name}_{i + 1}", "type": name, "inputs": x})
    return homes


if __name__ == "__main__":
    out = HERE / "samples" / "test_homes.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    homes = test_homes()
    out.write_text("".join(json.dumps(h) + "\n" for h in homes), encoding="utf-8")
    print(f"Wrote {len(homes)} test homes ({len(TYPES)} types x {PER_TYPE}) to {out}")
