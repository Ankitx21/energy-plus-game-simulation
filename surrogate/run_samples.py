"""
Simulate every building in a sample file (from sample.py or test_homes.py) with EnergyPlus.
Safe to stop and restart: buildings already in the results file are skipped; failed ones are retried.

Usage:
  .venv/Scripts/python surrogate/run_samples.py surrogate/samples/lhs_2000_s1.jsonl [--workers 30] [--settings accurate]
Results: surrogate/runs/<sample file name>/results.jsonl, one line per building: id, inputs, EnergyPlus results.
"""
import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "sim"))
from run_batch import fmt_time, keep_awake  # noqa: E402
from simulate import run_spec  # noqa: E402
from spec import spec_from_inputs  # noqa: E402


def _worker(item: dict, tmp: str, settings: str) -> dict:
    try:
        r = run_spec(spec_from_inputs(item["inputs"]), Path(tmp) / item["id"], settings=settings, label=item["id"])
        return {**item, "settings": settings, "results": r}
    except Exception as e:  # report, don't crash the batch
        return {**item, "settings": settings, "error": f"{type(e).__name__}: {e}"[:500]}


def main():
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    ap = argparse.ArgumentParser()
    ap.add_argument("samples", type=Path)
    ap.add_argument("--workers", type=int, default=30)
    ap.add_argument("--settings", default="accurate", choices=["fast", "accurate"])
    a = ap.parse_args()

    items = [json.loads(line) for line in a.samples.read_text(encoding="utf-8").splitlines() if line.strip()]
    out_dir = HERE / "runs" / a.samples.stem
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "results.jsonl"
    done = set()
    if out.exists():
        for line in out.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if "error" not in r and r.get("settings") == a.settings:
                done.add(r["id"])
    todo = [it for it in items if it["id"] not in done]
    print(f"{len(items)} buildings, {len(done)} already done, {len(todo)} to run ({a.settings}, {a.workers} workers)")

    keep_awake(True)
    t0, n_ok, n_err = time.time(), 0, 0
    try:
        with ProcessPoolExecutor(a.workers) as ex, out.open("a", encoding="utf-8") as f:
            futures = [ex.submit(_worker, it, str(out_dir / "tmp"), a.settings) for it in todo]
            for k, fut in enumerate(as_completed(futures), 1):
                r = fut.result()
                f.write(json.dumps(r) + "\n")
                f.flush()
                n_err += "error" in r
                n_ok += "error" not in r
                if "error" in r:
                    print(f"  ERROR {r['id']}: {r['error'][:200]}")
                if k % 200 == 0 or k == len(todo):
                    el = time.time() - t0
                    print(f"  {k}/{len(todo)} done, {60 * k / el:.0f}/min, elapsed {fmt_time(el)}, "
                          f"remaining ~{fmt_time(el / k * (len(todo) - k))}")
    finally:
        keep_awake(False)
    print(f"Finished: {n_ok} ok, {n_err} errors in {fmt_time(time.time() - t0)}. Results: {out}")
    if n_err:
        print("Run the same command again to retry the failed ones.")


if __name__ == "__main__":
    main()
