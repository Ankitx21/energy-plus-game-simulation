# B4 experiment (see ../REPORT.md). Run from the project root with .venv/Scripts/python.
import sys, json; sys.path.insert(0, "surrogate")
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
from spec import spec_from_inputs
from simulate import run_spec
base = json.loads(open("surrogate/samples/test_homes.jsonl").readline())["inputs"]
base.update(cooling="ac", setpoint=24.0, ac_hours="nights_afternoons")
sweeps = {"area": np.linspace(150, 170, 11), "setpoint": np.linspace(23, 25, 11), "wall_u": np.linspace(1.8, 2.2, 11), "aspect": np.linspace(1.2, 1.5, 11)}
jobs = [(k, float(v)) for k, vs in sweeps.items() for v in vs]
def run(j):
    k, v = j; x = dict(base, **{k: v})
    r = run_spec(spec_from_inputs(x), Path(f"surrogate/runs/smooth/{k}_{v:.4f}"), settings="accurate")
    return k, v, sum(r["monthly_kwh"]["cooling_load"]) / x["area"]
if __name__ == "__main__":
    with ProcessPoolExecutor(30) as ex: res = list(ex.map(run, jobs))
    for k in sweeps:
        vals = np.array([c for kk, v, c in res if kk == k])
        steps = 100 * np.diff(vals) / vals[:-1]
        second = 100 * np.abs(np.diff(vals, 2)) / vals[1:-1]
        print(f"{k:9s} cooling {vals.min():.1f}-{vals.max():.1f} kWh/m2; step changes % {np.round(steps, 2)}; jaggedness (2nd diff) max {second.max():.2f}%")
