"""System layer v2 (made after O7 showed a bias): refit on the fitting buildings (o6_train/sysdata, NOT the O7 offices)
using what the tool actually feeds it - the piece model's cooling profile and zone peaks - and a setpoint term.

  v1: features from EnergyPlus's exact cooling profile; compressor = (a cooling + b hot) / COP
  v2: features from the piece model (as in the tool);  compressor = (a cooling + b hot + g cooling x (setpoint-24)) / COP

    python office/o7_validate/refit_system_layer.py      -> cross-check both, save v2 into o6_train/system_layer.json
"""
import json
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import nnls

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import fast  # noqa: E402
from system_layer import SYSTEMS, recs_y, system_features  # noqa: E402

SYSDIR = HERE.parent / "o6_train"


def fit(F, Y, setpoint_term):
    cols = [0, 1, 3] if setpoint_term else [0, 1]
    comp = np.linalg.lstsq(F[:, cols], Y[:, 0] * Y[:, 3], rcond=None)[0] if setpoint_term else nnls(F[:, cols], Y[:, 0] * Y[:, 3])[0]
    return {"compressor": [float(x) for x in comp], "fans": [float(x) for x in nnls(F[:, [2, 0]], Y[:, 1])[0]],
            "pumps": [float(x) for x in nnls(F[:, [2, 0]], Y[:, 2])[0]]}


def mepi_errors(coefs, F, Y, recs, s):
    out = []
    for f, y, r in zip(F, Y, recs):
        p = fast.predict_hvac({s: coefs}, s, f, y[3])
        other = r["systems"][s]["lighting"] + r["systems"][s]["equipment"]
        out.append(100 * ((sum(p.values()) + other) / (y[0] + y[1] + y[2] + other) - 1))
    return np.array(out)


if __name__ == "__main__":
    recs = [json.loads(f.read_text()) for f in sorted((SYSDIR / "sysdata").glob("*.json"))]
    F_true = np.array([system_features(r["profile_w"], r["zone_peak_sum_w"], r["design"]) for r in recs])
    pics = [fast.cooling_picture(r["design"]) for r in recs]
    F_ml = np.array([system_features(c["profile"], c["zone_peaks"], r["design"]) for c, r in zip(pics, recs)])
    idx = np.arange(len(recs))
    report = {"fitting_buildings": len(recs), "cross_check_3fold": {}}
    new = {}
    for s in SYSTEMS:
        Y = recs_y(recs, s)
        row = {}
        for name, F, sp in (("v1_exact_profile", F_true, False), ("v1_model_profile", F_ml, False), ("v2_model_profile_setpoint", F_ml, True)):
            e = np.zeros(len(recs))
            for k in range(3):
                te = idx[k::3]
                tr = np.setdiff1d(idx, te)
                e[te] = mepi_errors(fit(F[tr], Y[tr], sp), F[te], Y[te], [recs[i] for i in te], s)
            row[name] = {"signed_mean_%": round(float(e.mean()), 2), "median_abs_%": round(float(np.median(np.abs(e))), 2),
                         "p90_abs_%": round(float(np.percentile(np.abs(e), 90)), 2), "worst_%": round(float(np.abs(e).max()), 2)}
        report["cross_check_3fold"][s] = row
        new[s] = fit(F_ml, Y, True)
    print(json.dumps(report, indent=1))
    sl = json.loads((SYSDIR / "system_layer.json").read_text())
    sl.setdefault("coefficients_v1", sl["coefficients"])
    sl["coefficients"] = new
    sl["v2"] = {"note": "fitted on the piece model's profiles + setpoint term, after O7", **report}
    (SYSDIR / "system_layer.json").write_text(json.dumps(sl, indent=1))
    print("saved v2 coefficients:", json.dumps(new))
