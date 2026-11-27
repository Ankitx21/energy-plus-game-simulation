"""
Physics direction checks: change ONE input and confirm the result moves the way physics says it must.

B5 uses them on EnergyPlus (sanity of the training data); B6 uses the same pairs on the trained model
(a model can be accurate on average and still get a direction wrong).

Usage (from the project root):
  .venv/Scripts/python surrogate/b5_full_run/physics_pairs.py make     -> surrogate/samples/physics_pairs.jsonl
  .venv/Scripts/python surrogate/run_samples.py surrogate/samples/physics_pairs.jsonl
  .venv/Scripts/python surrogate/b5_full_run/physics_pairs.py check    -> EnergyPlus directions
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SUR = HERE.parent
sys.path.insert(0, str(SUR))
from features import targets  # noqa: E402
from sample import problems, sample  # noqa: E402

PAIRS_FILE = SUR / "samples" / "physics_pairs.jsonl"
RESULTS = SUR / "runs" / "physics_pairs" / "results.jsonl"
TOL = 0.005  # changes smaller than 0.5 % count as "no change", which is acceptable

AC = lambda x: x["cooling"] == "ac"
NV = lambda x: x["cooling"] == "nv"
ANY = lambda x: True
# (name, which base buildings, the one change, output, expected direction)
CHANGES = [
    ("lower glass SHGC", AC, lambda x: {"glass_shgc": max(0.2, x["glass_shgc"] - 0.15)}, "cooling_year", -1),
    ("add a 0.9 m chajja", AC, lambda x: {"shading": "overhang", "chajja_depth": 0.9} if x["shading"] == "none" else None, "cooling_year", -1),
    ("add a 0.9 m chajja: window sun", ANY, lambda x: {"shading": "overhang", "chajja_depth": 0.9} if x["shading"] == "none" else None, "window_solar_side_a", -1),
    ("white roof (absorptance 0.25)", ANY, lambda x: {"roof_abs": 0.25} if x["roof_abs"] > 0.4 else None, "gain_roof", -1),
    ("insulate a darker roof (U 0.5)", ANY, lambda x: {"roof_u": 0.5} if x["roof_u"] > 1.5 and x["roof_abs"] >= 0.5 else None, "gain_roof", -1),
    ("lighter wall colour", ANY, lambda x: {"wall_abs": 0.3} if x["wall_abs"] > 0.45 else None, "wall_side_a", -1),
    ("AC setpoint 2 °C higher", AC, lambda x: {"setpoint": x["setpoint"] + 2} if x["setpoint"] <= 26 else None, "cooling_year", -1),
    ("two more occupants", AC, lambda x: {"occupants": x["occupants"] + 2}, "cooling_year", +1),
    ("lighting 2 W/m² lower", AC, lambda x: {"lighting_w_m2": x["lighting_w_m2"] - 2} if x["lighting_w_m2"] >= 4 else None, "cooling_year", -1),
    ("AC all day instead of nights", AC, lambda x: {"ac_hours": "all_day"} if x["ac_hours"] == "nights" else None, "cooling_year", +1),
    ("smaller windows (-0.1 each)", ANY, lambda x: {k: x[k] - 0.1 for k in ("wwr_n", "wwr_s", "wwr_e", "wwr_w")}
     if min(x[k] for k in ("wwr_n", "wwr_s", "wwr_e", "wwr_w")) >= 0.15 else None, "window_solar_side_a", -1),
    ("white roof: hottest indoor (fans only)", NV, lambda x: {"roof_abs": 0.25} if x["roof_abs"] > 0.4 else None, "max_indoor_c", -1),
]


def make():
    bases = sample(600, 5, [0.6, 0.25, 0.15])
    ac = [x for x in bases if AC(x)][:100]
    nv = [x for x in bases if NV(x)][:30]
    items = []
    for i, x in enumerate(ac + nv):
        items.append({"id": f"pair{i:03d}_base", "inputs": x})
        for j, (name, who, change, out, sign) in enumerate(CHANGES):
            c = change(x) if who(x) else None
            if c is None:
                continue
            y = {**x, **c}
            if not problems(y):
                items.append({"id": f"pair{i:03d}_c{j:02d}", "inputs": y})
    PAIRS_FILE.write_text("".join(json.dumps(it) + "\n" for it in items), encoding="utf-8")
    print(f"Wrote {len(items)} buildings ({len(ac) + len(nv)} bases + changes) to {PAIRS_FILE}")


def pairs(values: dict) -> list:
    """[(change name, output, expected sign, base value, changed value)] for every pair present in `values`
    (values: id -> targets dict)."""
    out = []
    for pid, base in values.items():
        if not pid.endswith("_base"):
            continue
        stem = pid[:-5]
        for j, (name, _, _, key, sign) in enumerate(CHANGES):
            if f"{stem}_c{j:02d}" in values:
                out.append((name, key, sign, base[key], values[f"{stem}_c{j:02d}"][key]))
    return out


def direction_table(rows: list) -> dict:
    """change name -> (pairs, share moving the right way or not at all)."""
    res = {}
    for name, key, sign, a, b in rows:
        ok = (b - a) * sign > 0 or abs(b - a) <= TOL * max(abs(a), 1e-9) or (key == "max_indoor_c" and abs(b - a) < 0.1)
        n, k = res.get(name, (0, 0))
        res[name] = (n + 1, k + ok)
    return {name: (n, k / n) for name, (n, k) in res.items()}


def check():
    values = {}
    for line in RESULTS.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if "error" not in r:
            values[r["id"]] = targets(r["inputs"], r["results"])
    table = direction_table(pairs(values))
    print("EnergyPlus physics direction checks (share moving the right way, or by less than 0.5 %):")
    for name, (n, share) in table.items():
        print(f"  {'PASS' if share == 1 else 'FAIL'}  {name:42s} {share:6.1%} of {n}")
    return table


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    {"make": make, "check": check}[sys.argv[1]]()
