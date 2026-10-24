"""Seasonal demand forecaster: ridge regression on Fourier terms and heating-degree days (a baseline; the SRS LSTM is not implemented)."""
import numpy as np


def _X(day_of_year, hdd):
    d = np.asarray(day_of_year, float); w = 2 * np.pi * d / 365.25
    return np.column_stack([np.ones_like(d), np.sin(w), np.cos(w), np.sin(2 * w), np.cos(2 * w), np.asarray(hdd, float)])


def fit(day_of_year, hdd, demand, alpha=1e-3):
    X = _X(day_of_year, hdd); I = np.eye(X.shape[1]); I[0, 0] = 0
    return np.linalg.solve(X.T @ X + alpha * I, X.T @ np.asarray(demand, float))


def predict(w, day_of_year, hdd):
    return _X(day_of_year, hdd) @ w


def synthetic_daily(years=3, seed=0):
    rng = np.random.default_rng(seed); n = int(365.25 * years); d = np.arange(n) % 365
    temp = 15 - 14 * np.cos(2 * np.pi * d / 365.25) + rng.normal(0, 2.5, n)
    hdd = np.clip(18 - temp, 0, None)
    demand = 300 + 14 * hdd + 10 * np.sin(2 * np.pi * d / 7) + rng.normal(0, 6, n)
    return d, hdd, demand


def mape(y, yhat):
    y = np.asarray(y, float); return float(np.mean(np.abs((y - np.asarray(yhat)) / y)))
