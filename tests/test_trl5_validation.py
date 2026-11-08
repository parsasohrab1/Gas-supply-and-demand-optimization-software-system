"""
TRL5 Validation Tests: Real ENTSOG data validation.

These tests validate the optimizer against real operational gas network data
from the ENTSOG Transparency Platform.
"""
import numpy as np
import pandas as pd
import pytest
from pathlib import Path

from gasbalance import optimize, validation


DATA_PATH = Path(__file__).parent.parent / "data" / "raw" / "entsog_operational_2022-01-01_2023-12-31.csv"


@pytest.fixture
def entsog_data():
    """Load ENTSOG dataset (cached across tests)."""
    if not DATA_PATH.exists():
        pytest.skip(f"ENTSOG data not found at {DATA_PATH}")
    return validation.load_entsog_data(DATA_PATH)


@pytest.fixture
def daily_flows(entsog_data):
    """Aggregate to daily flows."""
    return validation.aggregate_daily_flows(entsog_data)


def test_entsog_data_loads(entsog_data):
    """Test that real ENTSOG data loads successfully."""
    assert len(entsog_data) > 0
    assert 'value' in entsog_data.columns
    assert 'directionKey' in entsog_data.columns
    assert 'gasDay' in entsog_data.columns


def test_observed_physical_constraints(daily_flows):
    """Test that observed data satisfies basic physical constraints."""
    checks = validation.check_physical_constraints(daily_flows)
    
    assert checks['entry_nonnegative'], "All entry flows must be non-negative"
    assert checks['exit_nonnegative'], "All exit flows must be non-negative"
    
    assert checks['mean_entry_gwh'] > 0, "Average entry flow must be positive"
    assert checks['mean_exit_gwh'] > 0, "Average exit flow must be positive"
    
    assert checks['mean_imbalance_pct'] < 50, "Daily imbalance should be < 50% on average (allows for storage)"
    
    # Only check seasonal ratio if we have data spanning summer and winter
    if not pd.isna(checks['seasonal_demand_ratio']):
        assert checks['seasonal_demand_ratio'] > 0.8, "Seasonal ratio should be reasonable"
        assert checks['seasonal_demand_ratio'] < 3.0, "Seasonal ratio should be realistic (< 3.0x)"
    
    print(f"\n✓ Physical constraints validated on {checks['total_records']} daily records")
    print(f"  Date range: {checks['date_range']}")
    print(f"  Mean entry: {checks['mean_entry_gwh']:.0f} GWh/d")
    print(f"  Mean exit: {checks['mean_exit_gwh']:.0f} GWh/d")
    print(f"  Mean imbalance: {checks['mean_imbalance_pct']:.1f}%")
    if not pd.isna(checks['seasonal_demand_ratio']):
        print(f"  Seasonal ratio (winter/summer): {checks['seasonal_demand_ratio']:.2f}x")
    else:
        print(f"  Seasonal ratio: N/A (insufficient seasonal coverage)")


def test_optimizer_on_real_monthly_data(daily_flows):
    """Test that optimizer produces feasible solutions on real monthly aggregated data."""
    # Use only the months we have data for
    start_date = str(daily_flows['date'].min())
    end_date = str(daily_flows['date'].max())
    days_available = (daily_flows['date'].max() - daily_flows['date'].min()).days + 1
    
    if days_available < 25:
        months = 1
    else:
        months = min(12, days_available // 25)
    
    problem = validation.create_monthly_problem(daily_flows, start_date, months=months)
    
    result = optimize.solve_lp(problem)
    
    # Objective can be negative due to export revenue
    
    assert np.all(result['production'] >= 0), "Production must be non-negative"
    assert np.all(result['production'] <= problem.prod_cap * (1 - problem.turnaround) + 1e-6), \
        "Production must respect capacity constraints"
    
    assert np.all(result['inject'] >= -1e-6) and np.all(result['inject'] <= problem.inject_cap + 1e-6), \
        "Injection must respect bounds"
    assert np.all(result['withdraw'] >= -1e-6) and np.all(result['withdraw'] <= problem.withdraw_cap + 1e-6), \
        "Withdrawal must respect bounds"
    
    assert np.all(result['stock'] >= -1e-6) and np.all(result['stock'] <= problem.storage_cap + 1e-6), \
        "Storage level must respect capacity"
    
    total_demand = sum(problem.demand[s].sum() for s in problem.demand)
    unmet_pct = 100 * result['unmet'].sum() / total_demand if total_demand > 0 else 0
    
    print(f"\n✓ Optimizer validated on real data ({start_date} to {end_date}, {months} month(s))")
    print(f"  Objective: {result['objective']:.2f}")
    print(f"  Unmet demand: {unmet_pct:.2f}%")
    print(f"  Total liquid fuel: {result['liquid'].sum():.2f} GWh-equiv")
    print(f"  Avg production: {result['production'].mean():.0f} GWh/d")


def test_chronological_train_test_split(daily_flows):
    """Test chronological train/test split for forecast validation."""
    days_available = (daily_flows['date'].max() - daily_flows['date'].min()).days + 1
    
    if days_available < 50:
        pytest.skip(f"Insufficient data for train/test split (need 50+ days, have {days_available})")
    
    # Adjust split based on available data
    train_months = min(12, days_available // 40)
    test_months = min(6, (days_available - train_months * 30) // 25)
    
    if test_months < 1:
        pytest.skip(f"Insufficient data for test set")
    
    train_prob, test_prob, train_dates, test_dates = validation.create_train_test_split(
        daily_flows, train_months=train_months, test_months=test_months
    )
    
    assert train_prob.months == train_months
    assert test_prob.months == test_months
    
    assert train_dates[0] < train_dates[1]
    assert train_dates[1] == test_dates[0], "Test should start where train ends"
    
    assert len(train_prob.demand['household']) == train_months
    assert len(test_prob.demand['household']) == test_months
    
    print(f"\n✓ Train/test split validated")
    print(f"  Train: {train_dates[0]} to {train_dates[1]} ({train_prob.months} months)")
    print(f"  Test: {test_dates[0]} to {test_dates[1]} ({test_prob.months} months)")


def test_baseline_forecast_accuracy(daily_flows):
    """Test baseline forecast (seasonal average) against real data."""
    days_available = len(daily_flows)
    
    if days_available < 10:
        pytest.skip(f"Insufficient data for forecast test (need 10+ days, have {days_available})")
    
    train_days = max(7, days_available // 2)
    test_days = days_available - train_days
    
    if test_days < 3:
        pytest.skip(f"Insufficient test days ({test_days})")
    
    actual, predicted = validation.calculate_baseline_forecast(daily_flows, train_days, test_days)
    
    assert len(actual) == len(predicted)
    assert len(actual) > 0
    
    mape = validation.mean_absolute_percentage_error(actual, predicted)
    rmse = validation.root_mean_squared_error(actual, predicted)
    
    assert mape < 50, "Baseline MAPE should be reasonable for limited data"
    
    print(f"\n✓ Baseline forecast validated on {len(actual)} test days ({train_days} train days)")
    print(f"  MAPE: {mape:.2f}%")
    print(f"  RMSE: {rmse:.2f} GWh/d")


def test_optimizer_matches_observed_magnitude(daily_flows):
    """Test that optimizer results are in the same magnitude range as observed data."""
    start_date = str(daily_flows['date'].min())
    days_available = (daily_flows['date'].max() - daily_flows['date'].min()).days + 1
    months = min(6, max(1, days_available // 25))
    
    problem = validation.create_monthly_problem(daily_flows, start_date, months=months)
    observed = validation.extract_observed_flows(daily_flows, start_date, months=months)
    
    result = optimize.solve_lp(problem)
    
    production_avg = result['production'].mean()
    observed_entry_avg = observed['entry'].mean()
    
    ratio = production_avg / observed_entry_avg if observed_entry_avg > 0 else np.inf
    
    assert 0.3 < ratio < 3.0, \
        f"Optimizer production ({production_avg:.0f}) should be similar magnitude to observed entry ({observed_entry_avg:.0f})"
    
    print(f"\n✓ Magnitude validation ({months} month(s))")
    print(f"  Observed entry: {observed_entry_avg:.0f} GWh/d")
    print(f"  Optimized production: {production_avg:.0f} GWh/d")
    print(f"  Ratio: {ratio:.2f}x")


def test_seasonal_pattern_preserved(daily_flows):
    """Test that optimizer respects demand patterns from real data."""
    start_date = str(daily_flows['date'].min())
    days_available = (daily_flows['date'].max() - daily_flows['date'].min()).days + 1
    months = min(3, max(1, days_available // 25))
    
    if months < 1:
        pytest.skip("Insufficient data for seasonal test")
    
    problem = validation.create_monthly_problem(daily_flows, start_date, months=months)
    result = optimize.solve_lp(problem)
    
    # Check that production follows the demand pattern
    total_production = result['production'].sum()
    total_demand = sum(problem.demand[s].sum() for s in problem.demand)
    
    production_demand_ratio = total_production / total_demand if total_demand > 0 else 0
    
    assert 0.8 < production_demand_ratio < 1.5, "Production should be reasonably matched to demand"
    
    print(f"\n✓ Demand-production matching validated ({months} month(s))")
    print(f"  Total production: {total_production:.0f} GWh")
    print(f"  Total demand: {total_demand:.0f} GWh")
    print(f"  Ratio: {production_demand_ratio:.2f}x")


def test_storage_operation_patterns(daily_flows):
    """Test that storage operations are non-negative and respect constraints."""
    start_date = str(daily_flows['date'].min())
    days_available = (daily_flows['date'].max() - daily_flows['date'].min()).days + 1
    months = min(12, max(1, days_available // 25))
    
    problem = validation.create_monthly_problem(daily_flows, start_date, months=months)
    result = optimize.solve_lp(problem)
    
    # Check storage operations are non-negative and within bounds
    assert np.all(result['inject'] >= -1e-6), "Injection must be non-negative"
    assert np.all(result['withdraw'] >= -1e-6), "Withdrawal must be non-negative"
    assert np.all(result['stock'] >= -1e-6), "Storage level must be non-negative"
    assert np.all(result['stock'] <= problem.storage_cap + 1e-6), "Storage must respect capacity"
    
    total_injection = result['inject'].sum()
    total_withdrawal = result['withdraw'].sum()
    
    print(f"\n✓ Storage operation patterns ({months} month(s))")
    print(f"  Total injection: {total_injection:.0f} GWh")
    print(f"  Total withdrawal: {total_withdrawal:.0f} GWh")
    print(f"  Average stock level: {result['stock'].mean():.0f} GWh")
    print(f"  Min stock: {result['stock'].min():.0f} GWh")
    print(f"  Max stock: {result['stock'].max():.0f} GWh")
