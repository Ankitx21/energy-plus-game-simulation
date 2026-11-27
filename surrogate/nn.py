"""
Neural-network surrogate: one small network predicts all targets at once; 5 networks with different seeds
form an ensemble, and their disagreement tells the tool where it is less certain.

fit_ensemble(X, Y)        -> ensemble (dict with scalers and networks)
predict_ensemble(e, X)    -> (mean DataFrame like Y, spread DataFrame: std across networks, in log units for log targets)
export(e, path)           -> path.json (description) + path.bin (all weights as float32) for the browser
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.neural_network import MLPRegressor

from features import CATEGORICAL, LOG_TARGETS, TARGETS

ONEHOT = {"shading": [0, 1, 2], "cooling": [0, 1, 2], "ac_hours": [0, 1, 2]}  # NaN ac_hours (no AC) -> all zero
HIDDEN = (256, 256, 128)


def _design(X: pd.DataFrame, e: dict) -> np.ndarray:
    num = X[e["numeric"]].fillna(e["fill"]).to_numpy(float)
    num = (num - e["x_mean"]) / e["x_std"]
    hot = [(X[c].to_numpy() == v).astype(float)[:, None] for c, vals in ONEHOT.items() for v in vals]
    return np.hstack([num] + hot)


def fit_ensemble(X: pd.DataFrame, Y: pd.DataFrame, n: int = 5, targets=TARGETS, max_iter: int = 400, verbose=False) -> dict:
    numeric = [c for c in X.columns if c not in CATEGORICAL]
    fill = {c: float(X[c].median()) for c in numeric}  # setpoint is NaN without AC: fill, the cooling one-hot tells the rest
    num = X[numeric].fillna(fill).to_numpy(float)
    e = {"numeric": numeric, "fill": fill, "x_mean": num.mean(0), "x_std": num.std(0) + 1e-9, "targets": list(targets)}
    y = np.column_stack([np.log1p(Y[t].clip(lower=0)) if t in LOG_TARGETS else Y[t] for t in targets])
    e["y_mean"], e["y_std"] = y.mean(0), y.std(0) + 1e-9
    A, B = _design(X, e), (y - e["y_mean"]) / e["y_std"]
    e["nets"] = []
    for seed in range(n):
        net = MLPRegressor(hidden_layer_sizes=HIDDEN, alpha=1e-5, batch_size=256, learning_rate_init=1e-3,
                           max_iter=max_iter, early_stopping=True, validation_fraction=0.1, n_iter_no_change=25,
                           random_state=seed, verbose=verbose)
        e["nets"].append(net.fit(A, B))
    return e


def predict_ensemble(e: dict, X: pd.DataFrame) -> tuple:
    A = _design(X, e)
    raw = np.stack([net.predict(A) * e["y_std"] + e["y_mean"] for net in e["nets"]])  # networks x rows x targets
    mean, spread = raw.mean(0), raw.std(0)
    out = pd.DataFrame(mean, columns=e["targets"], index=X.index)
    for t in e["targets"]:
        if t in LOG_TARGETS:
            out[t] = np.expm1(out[t])
    return out, pd.DataFrame(spread, columns=e["targets"], index=X.index)


def export(e: dict, path: Path, extra: dict = None) -> int:
    """Writes path.json + path.bin; returns total bytes. Each layer's W (inputs x outputs, row-major) then b,
    net after net, as little-endian float32; the JSON lists every layer's shape in that order."""
    path = Path(path)
    arrays, shapes = [], []
    for net in e["nets"]:
        layers = []
        for W, b in zip(net.coefs_, net.intercepts_):
            arrays += [W.astype("<f4").ravel(), b.astype("<f4")]
            layers.append(list(W.shape))
        shapes.append(layers)
    np.concatenate(arrays).tofile(path.with_suffix(".bin"))
    f = lambda a: [float(x) for x in a]
    meta = {"numeric": e["numeric"], "fill": e["fill"], "x_mean": f(e["x_mean"]), "x_std": f(e["x_std"]),
            "onehot": ONEHOT, "targets": e["targets"], "log_targets": [t for t in e["targets"] if t in LOG_TARGETS],
            "y_mean": f(e["y_mean"]), "y_std": f(e["y_std"]), "layers": shapes, "activation": "relu", **(extra or {})}
    path.with_suffix(".json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return path.with_suffix(".json").stat().st_size + path.with_suffix(".bin").stat().st_size
