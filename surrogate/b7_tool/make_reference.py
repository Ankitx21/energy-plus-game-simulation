"""
Reference cases for the browser tool: inputs, Python features and Python predictions of the exported model.
tool/dev/check.mjs runs the JavaScript version on the same inputs and must match.

Usage: .venv/Scripts/python surrogate/b7_tool/make_reference.py [--pkl surrogate/b6_train/models/final.pkl]
Writes tool/model/reference_cases.json
"""
import argparse
import json
import pickle
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SUR = HERE.parent
sys.path.insert(0, str(SUR))
from features import features  # noqa: E402
from nn import predict_ensemble  # noqa: E402
from sample import sample  # noqa: E402
from spec import inputs_from_design  # noqa: E402
from test_homes import test_homes  # noqa: E402
from make_idf import BASE_DESIGN  # noqa: E402
import pandas as pd  # noqa: E402

OUT = SUR.parent / "tool" / "model" / "reference_cases.json"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pkl", type=Path, default=SUR / "b6_train" / "models" / "final.pkl")
    a = ap.parse_args()
    ens = pickle.loads(a.pkl.read_bytes())["ens"]
    for net in ens["nets"]:  # predict with the float32 weights the browser actually gets
        net.coefs_ = [W.astype("float32").astype(float) for W in net.coefs_]
        net.intercepts_ = [b.astype("float32").astype(float) for b in net.intercepts_]
    homes = test_homes()
    xs = [h["inputs"] for h in random.Random(3).sample(homes, 20)] + sample(25, 9, [0.6, 0.25, 0.15])
    xs.append(inputs_from_design(BASE_DESIGN))
    F = pd.DataFrame([features(x) for x in xs])
    P, S = predict_ensemble(ens, F)
    cases = [{"inputs": x, "features": {k: (None if pd.isna(v) else float(v)) for k, v in F.iloc[i].items()},
              "predicted": P.iloc[i].to_dict(), "spread": S.iloc[i].to_dict()} for i, x in enumerate(xs)]
    OUT.write_text(json.dumps(cases, indent=1), encoding="utf-8")
    print(f"Wrote {len(cases)} reference cases to {OUT}")


if __name__ == "__main__":
    main()
