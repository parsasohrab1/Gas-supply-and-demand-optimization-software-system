"""Twelve-month-ahead demand intervals on the pinned EIA end-use series."""

from __future__ import annotations

from typing import Any

import numpy as np

from research.eia import (
    DATA_LICENSE,
    DATASET_NAME,
    DOWNLOAD_URL,
    RELEASE_DATE,
    SERIES,
    SOURCE_PAGE,
    UNIT,
    WORKBOOK_SHA256,
    load_end_use,
)

ALPHA = 0.1
HORIZON = 12
CITATION = "Lei et al., JASA 2018; Vovk, Gammerman and Shafer, 2005"


def split_bounds(n_months: int) -> tuple[int, int]:
    """First 3/5 train, next 1/5 calibration, last 1/5 test, by integer arithmetic."""
    train_end = n_months * 3 // 5
    calibration_end = n_months * 4 // 5
    if train_end <= HORIZON or calibration_end <= train_end or calibration_end >= n_months:
        raise ValueError("split does not leave train, calibration, and test months")
    return train_end, calibration_end


def conformal_quantile(scores: np.ndarray, alpha: float = ALPHA) -> float:
    """Finite-sample split-conformal quantile of absolute residuals."""
    ordered = np.sort(np.asarray(scores, dtype=np.float64))
    n_scores = int(ordered.size)
    if n_scores == 0:
        raise ValueError("no scores")
    rank = int(np.ceil((n_scores + 1) * (1.0 - alpha)))
    rank = min(n_scores, max(1, rank))
    return float(ordered[rank - 1])


def month_of_year_means(values: list[int], months: list[str], train_end: int) -> dict[int, float]:
    grouped: dict[int, list[int]] = {month: [] for month in range(1, 13)}
    for index in range(train_end):
        grouped[int(months[index][5:7])].append(values[index])
    means = {}
    for month, samples in grouped.items():
        if not samples:
            raise RuntimeError(f"training window has no calendar month {month}")
        means[month] = sum(samples) / len(samples)
    return means


def _counts(actual: list[int], predicted: list[float], quantile: float) -> dict[str, float | int]:
    covered = 0
    negative_lower = 0
    absolute = 0.0
    level = 0
    for observed, forecast in zip(actual, predicted, strict=True):
        if abs(observed - forecast) <= quantile:
            covered += 1
        if forecast - quantile < 0:
            negative_lower += 1
        absolute += abs(observed - forecast)
        level += observed
    n_test = len(actual)
    return {
        "n_test": n_test,
        "n_covered": covered,
        "n_negative_lower": negative_lower,
        "mae_mmcf": absolute / n_test,
        "mean_test_mmcf": level / n_test,
    }


def _coverage_spread(coverages: list[float]) -> dict[str, float]:
    ordered = sorted(coverages)
    midpoint = len(ordered) // 2
    if len(ordered) % 2 == 1:
        median = ordered[midpoint]
    else:
        median = (ordered[midpoint - 1] + ordered[midpoint]) / 2
    return {"min": ordered[0], "median": median, "max": ordered[-1]}


def _number(value: float) -> int | float:
    numeric = float(value)
    if numeric.is_integer():
        return int(numeric)
    return numeric


def _score_span(
    actual: list[int],
    predicted: list[float],
    quantile: float,
) -> dict[str, int | float]:
    counts = _counts(actual, predicted, quantile)
    width = quantile * 2.0
    mean_level = float(counts["mean_test_mmcf"])
    if mean_level == 0:
        raise RuntimeError("mean test level is zero")
    return {
        "n_covered": int(counts["n_covered"]),
        "n_test": int(counts["n_test"]),
        "coverage": int(counts["n_covered"]) / int(counts["n_test"]),
        "absolute_residual_quantile_mmcf": _number(quantile),
        "interval_width_mmcf": _number(width),
        "mae_mmcf": _number(float(counts["mae_mmcf"])),
        "mean_test_mmcf": _number(mean_level),
        "width_over_mean": width / mean_level,
        "n_negative_lower": int(counts["n_negative_lower"]),
    }


def run() -> dict[str, Any]:
    frame = load_end_use()
    months: list[str] = frame["months"]
    n_months = len(months)
    train_end, calibration_end = split_bounds(n_months)
    calibration_index = range(train_end, calibration_end)
    test_index = range(calibration_end, n_months)
    series_rows = []
    for series_id, eia_key in SERIES:
        values: list[int] = frame["values"][series_id]
        calibration_errors = [
            abs(values[index] - values[index - HORIZON]) for index in calibration_index
        ]
        train_errors = [
            abs(values[index] - values[index - HORIZON])
            for index in range(HORIZON, train_end)
        ]
        quantile = conformal_quantile(np.asarray(calibration_errors, dtype=np.float64))
        train_quantile = conformal_quantile(np.asarray(train_errors, dtype=np.float64))
        test_actual = [values[index] for index in test_index]
        seasonal_forecast = [values[index - HORIZON] for index in test_index]
        primary = _score_span(test_actual, seasonal_forecast, quantile)
        train_reference = _score_span(test_actual, seasonal_forecast, train_quantile)
        means = month_of_year_means(values, months, train_end)
        reference_forecast = [means[int(months[index][5:7])] for index in test_index]
        reference_errors = [
            abs(values[index] - means[int(months[index][5:7])]) for index in calibration_index
        ]
        reference_quantile = conformal_quantile(np.asarray(reference_errors, dtype=np.float64))
        reference = _score_span(test_actual, reference_forecast, reference_quantile)
        series_rows.append(
            {
                "series_id": series_id,
                "eia_key": eia_key,
                "primary": primary,
                "train_residual_quantile": {
                    "n_covered": train_reference["n_covered"],
                    "coverage": train_reference["coverage"],
                    "interval_width_mmcf": train_reference["interval_width_mmcf"],
                },
                "month_of_year_reference": {
                    "n_covered": reference["n_covered"],
                    "coverage": reference["coverage"],
                    "interval_width_mmcf": reference["interval_width_mmcf"],
                    "mae_mmcf": reference["mae_mmcf"],
                    "width_over_mean": reference["width_over_mean"],
                },
            }
        )
    return _document(
        frame,
        train_end,
        calibration_end,
        series_rows,
    )


def _pool(rows: list[dict[str, Any]], section: str) -> dict[str, Any]:
    covered = sum(int(row[section]["n_covered"]) for row in rows)
    points = sum(int(row[section]["n_test"]) for row in rows)
    spread = _coverage_spread([float(row[section]["coverage"]) for row in rows])
    return {
        "n_covered": covered,
        "n_points": points,
        "coverage": covered / points,
        "coverage_min": spread["min"],
        "coverage_median": spread["median"],
        "coverage_max": spread["max"],
    }


def _document(frame: dict, train_end: int, calibration_end: int, series_rows: list[dict]) -> dict:
    months: list[str] = frame["months"]
    primary_pool = _pool(series_rows, "primary")
    reference_covered = sum(int(row["month_of_year_reference"]["n_covered"]) for row in series_rows)
    reference_points = primary_pool["n_points"]
    reference_spread = _coverage_spread(
        [float(row["month_of_year_reference"]["coverage"]) for row in series_rows]
    )
    train_covered = sum(int(row["train_residual_quantile"]["n_covered"]) for row in series_rows)
    train_spread = _coverage_spread(
        [float(row["train_residual_quantile"]["coverage"]) for row in series_rows]
    )
    return {
        "dataset": {
            "name": DATASET_NAME,
            "source_page": SOURCE_PAGE,
            "download_url": DOWNLOAD_URL,
            "license": DATA_LICENSE,
            "eia_release_date": RELEASE_DATE,
            "workbook_sha256": WORKBOOK_SHA256,
            "unit": UNIT,
            "series": [
                {"series_id": series_id, "eia_key": eia_key} for series_id, eia_key in SERIES
            ],
            "n_months": frame["n_months"],
            "month_start": frame["month_start"],
            "month_end": frame["month_end"],
            "window_rule": (
                "Keep a month only when residential, commercial, industrial, and "
                "electric-power deliveries are all present. The pinned release first "
                "has all four in 2001-01 and ends in 2026-08."
            ),
        },
        "protocol": {
            "name": "inductive_split_conformal_absolute_residual",
            "point_model": "same_calendar_month_previous_year",
            "horizon_months": HORIZON,
            "reference_point_model": "month_of_year_mean_from_train_only",
            "split": "chronological",
            "train_end_rule": "n_months * 3 // 5",
            "calibration_end_rule": "n_months * 4 // 5",
            "alpha": ALPHA,
            "nominal_coverage": 1.0 - ALPHA,
            "citation": CITATION,
        },
        "split": {
            "n_train_months": train_end,
            "n_calibration_months": calibration_end - train_end,
            "n_test_months": len(months) - calibration_end,
            "train_last_month": months[train_end - 1],
            "calibration_first_month": months[train_end],
            "calibration_last_month": months[calibration_end - 1],
            "test_first_month": months[calibration_end],
            "test_last_month": months[-1],
        },
        "metrics": {
            "primary_pooled": primary_pool,
            "train_residual_pooled": {
                "n_covered": train_covered,
                "n_points": primary_pool["n_points"],
                "coverage": train_covered / primary_pool["n_points"],
                "coverage_min": train_spread["min"],
                "coverage_median": train_spread["median"],
                "coverage_max": train_spread["max"],
            },
            "month_of_year_pooled": {
                "n_covered": reference_covered,
                "n_points": reference_points,
                "coverage": reference_covered / reference_points,
                "coverage_min": reference_spread["min"],
                "coverage_median": reference_spread["median"],
                "coverage_max": reference_spread["max"],
            },
            "series": series_rows,
        },
    }


def results_block(payload: dict[str, Any]) -> str:
    """Prose rendered only from a results document."""
    dataset = payload["dataset"]
    protocol = payload["protocol"]
    split = payload["split"]
    metrics = payload["metrics"]
    primary = metrics["primary_pooled"]
    train_pool = metrics["train_residual_pooled"]
    reference = metrics["month_of_year_pooled"]
    lines = [
        (
            f"EIA {dataset['name']}, release {dataset['eia_release_date']}, "
            f"{dataset['month_start']} through {dataset['month_end']} "
            f"({dataset['n_months']} months, four end-use series, {dataset['unit']})."
        ),
        (
            f"Chronological split: train through {split['train_last_month']} "
            f"({split['n_train_months']} months), calibration "
            f"{split['calibration_first_month']} through {split['calibration_last_month']} "
            f"({split['n_calibration_months']} months), test {split['test_first_month']} "
            f"through {split['test_last_month']} ({split['n_test_months']} months)."
        ),
        (
            "Same-month-last-year point forecast, split-conformal absolute residual, "
            f"nominal coverage {protocol['nominal_coverage']:.4f}, horizon "
            f"{protocol['horizon_months']} months."
        ),
        (
            f"Pooled test points inside the interval: {primary['n_covered']}/{primary['n_points']} "
            f"({primary['coverage']:.4f}). Per series, coverage min {primary['coverage_min']:.4f}, "
            f"median {primary['coverage_median']:.4f}, max {primary['coverage_max']:.4f}."
        ),
    ]
    for series in metrics["series"]:
        row = series["primary"]
        lines.append(
            f"{series['series_id']}: {row['n_covered']}/{row['n_test']} "
            f"({row['coverage']:.4f}), width {float(row['interval_width_mmcf']):.4f} "
            f"{dataset['unit']}, MAE {float(row['mae_mmcf']):.4f}, mean test "
            f"{float(row['mean_test_mmcf']):.4f}, width/mean {row['width_over_mean']:.4f}, "
            f"lower bounds below zero {row['n_negative_lower']}."
        )
    lines.append(
        "Train-residual quantile on the same test months: "
        f"{train_pool['n_covered']}/{train_pool['n_points']} ({train_pool['coverage']:.4f}), "
        f"per series coverage min {train_pool['coverage_min']:.4f}, "
        f"median {train_pool['coverage_median']:.4f}, max {train_pool['coverage_max']:.4f}."
    )
    lines.append(
        "Month-of-year mean fit on the training months only, same test months: "
        f"{reference['n_covered']}/{reference['n_points']} ({reference['coverage']:.4f}), "
        f"per series coverage min {reference['coverage_min']:.4f}, "
        f"median {reference['coverage_median']:.4f}, max {reference['coverage_max']:.4f}."
    )
    return "\n".join(lines)


def replace_results_block(text: str, block: str) -> str:
    start = "<!-- results:start -->"
    end = "<!-- results:end -->"
    if start not in text or end not in text:
        raise ValueError("results markers are missing")
    prefix, rest = text.split(start, 1)
    _, suffix = rest.split(end, 1)
    return f"{prefix}{start}\n{block}\n{end}{suffix}"
