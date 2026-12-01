"""O6: simulate the full training set of pieces (new seed, so none repeat the pilot's 3,000).

    python office/o6_train/simulate.py 40000      -> office/o6_train/data/data.jsonl (resumable)
"""
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "o5_pilot"))
from pieces import sample, simulate_many  # noqa: E402

if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 40000
    simulate_many(sample(n, seed=1), HERE / "data")
