"""Maturity level 5: real-data pipeline, held-out forecasts, LP vs baseline."""
from pathlib import Path
import json
import subprocess
import sys

import numpy as np
import pytest

from gasbalance.netherlands_validation import (
    aggregate_daily_netherlands,
    compare_optimizer_to_baseline,
    create_netherlands_problem,
    evaluate_demand_forecasts,
    load_netherlands_data,
    calculate_cost_eur,
)
from gasbalance import optimize


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results" / "results.json"


@pytest.fixture(scope="module")
def daily():
    return aggregate_daily_netherlands(load_netherlands_data())


def test_cost_eur_reads_lp_import_export_keys(daily):
    problem = create_netherlands_problem(daily, "2023-01-01", months=3)
    lp = optimize.solve_lp(problem)
    costs = calculate_cost_eur(lp, problem)
    assert costs["import_gwh"] == pytest.approx(float(lp["imports"].sum()))
    assert costs["export_gwh"] == pytest.approx(float(lp["exports"].sum()))
    assert costs["import_gwh"] > 0 or costs["export_gwh"] > 0


def test_held_out_forecast_baselines(daily):
    forecasts = evaluate_demand_forecasts(daily, train_end_date="2023-01-01")
    assert forecasts["persistence"]["mape_pct"] < 20.0
    assert forecasts["seasonal_month_mean"]["n"] >= 300
    assert forecasts["year_over_year_doy"]["mape_pct"] > 0


def test_optimizer_beats_baseline_q1(daily):
    problem = create_netherlands_problem(daily, "2023-01-01", months=3)
    comparison = compare_optimizer_to_baseline(problem)
    assert comparison["optimizer"]["cost_eur"] > 0
    assert comparison["baseline"]["cost_eur"] > 0
    assert comparison["optimizer"]["import_gwh"] >= 0
    assert comparison["improvement"]["cost_reduction_pct"] >= 5.0
    assert comparison["improvement"]["cost_reduction_pct"] < 50.0
    assert comparison["optimizer"]["unmet_pct"] <= 5.0


def test_pipeline_script_writes_results(tmp_path=None):
    """Run the one-command pipeline and check results.json schema."""
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_maturity5_pipeline.py")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert RESULTS.exists()
    data = json.loads(RESULTS.read_text())
    assert data["maturity_level"] == 5
    assert "TRL4" not in json.dumps(data)
    assert data["dataset"]["sha256"]
    assert data["headline_metrics"]["persistence_mape_pct_2023"] < 20
    assert data["headline_metrics"]["mean_cost_reduction_pct_2023_quarters"] >= 5
    assert len(data["figures"]) >= 3
    for rel in data["figures"]:
        assert (ROOT / rel).exists()
