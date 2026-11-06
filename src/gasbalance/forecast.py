"""Seasonal demand forecaster on synthetic days.

Ridge regression on Fourier terms and heating-degree days. This is a baseline.
The requirements document names a neural forecaster; that model is not implemented.
"""

import numpy as np


def design(day_of_year, heating_degree_days):
    day = np.asarray(day_of_year, dtype=float)
    angle = 2 * np.pi * day / 365.25
    return np.column_stack(
        [
            np.ones_like(day),
            np.sin(angle),
            np.cos(angle),
            np.sin(2 * angle),
            np.cos(2 * angle),
            np.asarray(heating_degree_days, dtype=float),
        ]
    )


def fit(day_of_year, heating_degree_days, demand, alpha=1e-3):
    matrix = design(day_of_year, heating_degree_days)
    penalty = np.eye(matrix.shape[1])
    penalty[0, 0] = 0.0
    target = np.asarray(demand, dtype=float)
    return np.linalg.solve(matrix.T @ matrix + alpha * penalty, matrix.T @ target)


def predict(weights, day_of_year, heating_degree_days):
    return design(day_of_year, heating_degree_days) @ weights


def synthetic_daily(years=3, seed=0):
    generator = np.random.default_rng(seed)
    n_days = int(365.25 * years)
    day = np.arange(n_days) % 365
    temperature = 15 - 14 * np.cos(2 * np.pi * day / 365.25)
    temperature = temperature + generator.normal(0, 2.5, n_days)
    heating = np.clip(18 - temperature, 0, None)
    weekly = 10 * np.sin(2 * np.pi * day / 7)
    demand = 300 + 14 * heating + weekly + generator.normal(0, 6, n_days)
    return day, heating, demand


def mape(observed, predicted):
    observed = np.asarray(observed, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    return float(np.mean(np.abs((observed - predicted) / observed)))
