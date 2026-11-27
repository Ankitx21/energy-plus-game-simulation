"""
Train and score the surrogate: one LightGBM model per target (features.TARGETS).

fit(X, Y)              -> {target: model}
predict(models, X)     -> DataFrame like Y
score(inputs, Y, P)    -> accuracy in the plan's terms (STAGE2_BLR_PLAN.md section 4)
"""
import lightgbm as lgb
import numpy as np
import pandas as pd

from features import CATEGORICAL, LOG_TARGETS, TARGETS

# B4 pilot: slow learning rate + small trees beat the defaults on 1,600 buildings
PARAMS = dict(n_estimators=20000, learning_rate=0.01, num_leaves=15, min_child_samples=10, subsample=0.8,
              subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0, verbose=-1)


def fit(X: pd.DataFrame, Y: pd.DataFrame, targets=TARGETS, seed: int = 0, params: dict = None) -> dict:
    rng = np.random.default_rng(seed)
    val = rng.random(len(X)) < 0.1  # 10 % of the training rows decide when to stop adding trees
    models = {}
    for t in targets:
        y = np.log1p(Y[t].clip(lower=0)) if t in LOG_TARGETS else Y[t]
        m = lgb.LGBMRegressor(**{**PARAMS, **(params or {})}, random_state=seed)
        m.fit(X[~val], y[~val], eval_set=[(X[val], y[val])], categorical_feature=CATEGORICAL,
              callbacks=[lgb.early_stopping(200, verbose=False)])
        models[t] = m
    return models


def predict(models: dict, X: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({t: np.expm1(m.predict(X)) if t in LOG_TARGETS else m.predict(X) for t, m in models.items()},
                        index=X.index)


def _pct(p, t):
    return 100 * np.abs(p - t) / np.abs(t)


def _pairs_right(true, pred, min_gap, rel, rng, n=20000):
    """Share of building pairs put in the right order (pairs whose true values differ by at least min_gap)."""
    i, j = rng.integers(0, len(true), n), rng.integers(0, len(true), n)
    gap = np.abs(true[i] - true[j]) / (np.maximum(np.abs(true[i]), np.abs(true[j])) if rel else 1)
    keep = gap >= min_gap
    return float(np.mean(np.sign(true[i] - true[j])[keep] == np.sign(pred[i] - pred[j])[keep])) if keep.any() else np.nan


def score(inputs: list, Y: pd.DataFrame, P: pd.DataFrame) -> dict:
    mode = np.array([x["cooling"] for x in inputs])
    ac, mixed, cooled = mode == "ac", mode == "mixed", mode != "nv"
    rng = np.random.default_rng(0)
    s = {}
    e = _pct(P["cooling_year"][ac], Y["cooling_year"][ac])
    s["cooling_ac_within_5pct"] = float(np.mean(e <= 5))
    s["cooling_ac_p90_pct"] = float(np.percentile(e, 90))
    s["cooling_ac_median_pct"] = float(np.median(e))
    d = np.abs(P["cooling_year"][mixed] - Y["cooling_year"][mixed])
    s["cooling_mixed_p90_kwh_m2"] = float(np.percentile(d, 90)) if mixed.any() else np.nan
    months = [f"cooling_m{m}" for m in range(1, 13)]
    mt, mp = Y[months][ac].to_numpy().ravel(), P[months][ac].to_numpy().ravel()
    big = mt > 1.0  # months with at least 1 kWh/m² of cooling
    s["monthly_ac_within_8pct"] = float(np.mean(_pct(mp[big], mt[big]) <= 8))
    c = np.abs(P["comfort_pct"] - Y["comfort_pct"])
    s["comfort_within_3pts"] = float(np.mean(c <= 3))
    s["comfort_p90_pts"] = float(np.percentile(c, 90))
    pk = cooled & (Y["peak_w_m2"] > 5)
    pe = _pct(P["peak_w_m2"][pk], Y["peak_w_m2"][pk])
    s["peak_within_10pct"] = float(np.mean(pe <= 10))
    s["peak_p90_pct"] = float(np.percentile(pe, 90))
    s["rank_cooling"] = _pairs_right(Y["cooling_year"][cooled].to_numpy(), P["cooling_year"][cooled].to_numpy(), 0.05, True, rng)
    s["rank_comfort"] = _pairs_right(Y["comfort_pct"].to_numpy(), P["comfort_pct"].to_numpy(), 2.0, False, rng)
    for t in ["gain_roof", "gain_air", "wall_side_a", "window_solar_side_a", "fans_year", "max_indoor_c"]:
        s[f"r2_{t}"] = float(1 - np.sum((P[t] - Y[t]) ** 2) / np.sum((Y[t] - Y[t].mean()) ** 2))
    return s


# The plan's targets (STAGE2_BLR_PLAN.md section 4)
GOALS = {"cooling_ac_within_5pct": 0.9, "monthly_ac_within_8pct": 0.9, "comfort_within_3pts": 0.9,
         "peak_within_10pct": 0.9, "rank_cooling": 0.95, "rank_comfort": 0.95}
