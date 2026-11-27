"""
B3 checks: sampler, real-home test set and batch runner.

  1. Pilot sample (2,000): every building inside the ranges and realistic; every input's range evenly
     covered; independent inputs not accidentally correlated
  2. Test homes (64): all inside the training ranges and realistic; summary per housing type
  3. Runner smoke test: 30 buildings run, then the same command again runs nothing (resume works)

Usage:  .venv/Scripts/python surrogate/b3_sampler/check_sampler.py
"""
import json
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SUR = HERE.parent
sys.path.insert(0, str(SUR))
from sample import INPUTS, problems, sample  # noqa: E402
from test_homes import TYPES, test_homes  # noqa: E402

PY = sys.executable


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    xs = sample(2000, 1)
    bad = [p for x in xs for p in problems(x)]
    print(f"1. Pilot sample: {len(xs)} buildings, {len(bad)} problems")
    nums = [k for k, v in INPUTS.items() if isinstance(v, tuple)]
    worst = []
    for k in nums:
        lo, hi = INPUTS[k]
        counts = np.histogram([x[k] for x in xs], bins=10, range=(lo, hi))[0]
        worst.append((counts.min() / counts.mean(), k, counts.min(), counts.max()))
    worst.sort()
    print("   emptiest tenth of each range vs average (1.0 = perfectly even):")
    for ratio, k, mn, mx in worst[:6]:
        print(f"     {k:20s} {ratio:.2f}  (fewest {mn}, most {mx} of 200 per tenth)")
    print(f"     all other inputs >= {worst[6][0]:.2f}")
    free = [k for k in nums if k not in ("area", "glass_shgc", "wall_u")]  # these depend on another input by design
    m = np.corrcoef(np.array([[x[k] for k in free] for x in xs]).T)
    np.fill_diagonal(m, 0)
    i, j = np.unravel_index(np.abs(m).argmax(), m.shape)
    print(f"   largest accidental correlation: {free[i]} vs {free[j]} = {m[i, j]:+.3f}")
    for k in ["floors", "cooling", "shading", "ac_hours"]:
        print(f"   {k:9s} " + ", ".join(f"{v}: {c}" for v, c in sorted(Counter(x[k] for x in xs).items())))
    ppl = [x["area"] / x["occupants"] for x in xs]
    print(f"   m² per person {min(ppl):.0f}-{max(ppl):.0f}; glass U<2.2 with SHGC>0.62: "
          f"{sum(x['glass_u'] < 2.2 and x['glass_shgc'] > 0.62 for x in xs)}")

    homes = test_homes()
    bad = [p for h in homes for p in problems(h["inputs"])]
    print(f"\n2. Test homes: {len(homes)} homes in {len(TYPES)} types, {len(bad)} problems")
    for t, spec in TYPES.items():
        hs = [h["inputs"] for h in homes if h["type"] == t]
        cool = Counter(f"{h['cooling']}" + (f"/{h['ac_hours']}" if h["cooling"] != "nv" else "") for h in hs)
        print(f"   {t:22s} {min(h['area'] for h in hs):4.0f}-{max(h['area'] for h in hs):3.0f} m², "
              f"wall U {min(h['wall_u'] for h in hs):.1f}-{max(h['wall_u'] for h in hs):.1f}, "
              f"{dict(cool)}")

    print("\n3. Runner smoke test")
    smoke = SUR / "samples" / "b3_smoke.jsonl"
    smoke.write_text("".join(json.dumps({"id": f"smoke_{i:03d}", "inputs": x}) + "\n" for i, x in enumerate(xs[:30])),
                     encoding="utf-8")
    shutil.rmtree(SUR / "runs" / "b3_smoke", ignore_errors=True)
    for attempt in (1, 2):
        r = subprocess.run([PY, str(SUR / "run_samples.py"), str(smoke)], capture_output=True, text=True, encoding="utf-8")
        print(f"   run {attempt}: " + " | ".join(l.strip() for l in r.stdout.splitlines() if "buildings" in l or "Finished" in l))
    lines = [json.loads(l) for l in (SUR / "runs" / "b3_smoke" / "results.jsonl").read_text(encoding="utf-8").splitlines()]
    ok = [l for l in lines if "error" not in l]
    print(f"   results file: {len(lines)} lines, {len(ok)} ok; keys per result: {sorted(ok[0]['results'])[:6]}...")
    shutil.rmtree(SUR / "runs" / "b3_smoke", ignore_errors=True)
    smoke.unlink()


if __name__ == "__main__":
    main()
