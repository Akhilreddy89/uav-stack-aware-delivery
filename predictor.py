"""Lagged-window LightGBM-style quantile regressor (sklearn HistGradientBoosting) for conservative capacity C_q."""
import time, numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor


def fit_quantile(train_data, q):
    X = pd.concat([d["X"].iloc[:-30] for d in train_data]); y = np.concatenate([d["future_true"][:-30] for d in train_data])
    m = HistGradientBoostingRegressor(loss="quantile", quantile=q, max_iter=150, learning_rate=0.1,
                                      max_depth=6, random_state=0)
    return m.fit(X, y)


def predict(model, d):
    return np.clip(model.predict(d["X"]), 0.0, None)


def pinball(y, p, q):
    e = y - p
    return float(np.mean(np.maximum(q * e, (q - 1) * e)))


def inference_ms(model, d, reps=200):
    x = d["X"].iloc[[300]]
    t0 = time.perf_counter()
    for _ in range(reps):
        model.predict(x)
    return (time.perf_counter() - t0) / reps * 1000.0
