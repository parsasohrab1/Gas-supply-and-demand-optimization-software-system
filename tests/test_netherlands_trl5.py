"""
Netherlands TRL 5 validation tests.

Implements predeclared criteria from docs/NL_TRL5_CRITERIA.md

DO NOT MODIFY THRESHOLDS TO MAKE TESTS PASS.
If tests fail, TRL 5 is NOT achieved.
"""
import pytest
import pandas as pd
import numpy as np
from pathlib import Path

from gasbalance.netherlands_validation import (
    load_netherlands_data,
    aggregate_daily_netherlands,
    create_netherlands_problem,
    naive_dispatch_baseline,
    compare_optimizer_to_baseline,
    calculate_forecast_baseline_netherlands
)


# PREDECLARED THRESHOLDS - DO NOT MODIFY
NL_THRESHOLDS = {
    'temporal_coverage_pct': 95.0,  # Minimum % of days with data
    'outlier_threshold_gwh': 5000,  # GWh/d (2x typical Netherlands flow)
    'max_outlier_pct': 5.0,  # % of records that can be outliers
    'max_mean_imbalance_pct': 30.0,  # % mean daily imbalance
    'max_forecast_mape': 20.0,  # % for persistence baseline
    'max_unmet_demand_pct': 5.0,  # % unmet demand (SRS requirement)
    'min_cost_improvement_pct': -5.0,  # Negative = cost reduction (optimizer better)
    'liquid_fuel_reduction_pct': 10.0,  # % reduction vs baseline (SRS objective)
}


@pytest.fixture
def netherlands_data():
    """Load Netherlands data once for all tests."""
    try:
        df = load_netherlands_data()
        return df
    except FileNotFoundError:
        pytest.skip("Netherlands data not available")


@pytest.fixture
def daily_aggregated(netherlands_data):
    """Aggregate to daily flows."""
    return aggregate_daily_netherlands(netherlands_data)


def test_geographic_coherence(netherlands_data):
    """
    PREDECLARED: Single operator/zone
    
    RATIONALE: Must represent coherent geographic system.
    """
    operators = netherlands_data['operatorKey'].unique()
    
    print(f"\nGeographic Coherence:")
    print(f"  Operators: {operators}")
    print(f"  Count: {len(operators)}")
    print(f"  THRESHOLD: 1 operator")
    
    assert len(operators) == 1, \
        f"Multiple operators ({len(operators)}) - not a single coherent zone"
    assert operators[0] == 'NL-TSO-0001', \
        f"Expected NL-TSO-0001, got {operators[0]}"


def test_temporal_coverage(netherlands_data):
    """
    PREDECLARED: ≥95% temporal coverage (693/730 days for 2022-2023)
    
    RATIONALE: Need nearly complete data for seasonal validation.
    """
    unique_days = netherlands_data['gasDay'].nunique()
    total_days = 730  # 2022-2023
    coverage_pct = 100 * unique_days / total_days
    
    print(f"\nTemporal Coverage:")
    print(f"  Unique days: {unique_days} / {total_days}")
    print(f"  Coverage: {coverage_pct:.1f}%")
    print(f"  THRESHOLD: {NL_THRESHOLDS['temporal_coverage_pct']}%")
    
    assert coverage_pct >= NL_THRESHOLDS['temporal_coverage_pct'], \
        f"Coverage {coverage_pct:.1f}% < {NL_THRESHOLDS['temporal_coverage_pct']}% threshold"


def test_outlier_rate(netherlands_data):
    """
    PREDECLARED: <5% outlier rate (threshold: 5000 GWh/d)
    
    RATIONALE: Physical plausibility check.
    Threshold set from domain knowledge: 2x typical Netherlands daily flow.
    """
    outliers = netherlands_data[netherlands_data['value_gwh'] > NL_THRESHOLDS['outlier_threshold_gwh']]
    outlier_pct = 100 * len(outliers) / len(netherlands_data)
    
    print(f"\nOutlier Rate:")
    print(f"  Outliers (>{NL_THRESHOLDS['outlier_threshold_gwh']:,} GWh/d): {len(outliers)}")
    print(f"  Total records: {len(netherlands_data)}")
    print(f"  Outlier rate: {outlier_pct:.2f}%")
    print(f"  THRESHOLD: {NL_THRESHOLDS['max_outlier_pct']}%")
    
    assert outlier_pct <= NL_THRESHOLDS['max_outlier_pct'], \
        f"Outlier rate {outlier_pct:.2f}% > {NL_THRESHOLDS['max_outlier_pct']}% threshold"


def test_daily_balance(daily_aggregated):
    """
    PREDECLARED: Mean daily imbalance ≤30%
    
    RATIONALE: Ensures data represents balanced system.
    """
    daily = daily_aggregated.copy()
    daily['imbalance_pct'] = 100 * abs(
        daily['entry_gwh'] - daily['exit_gwh']
    ) / daily['exit_gwh'].replace(0, np.nan)
    
    mean_imbalance = daily['imbalance_pct'].mean()
    median_imbalance = daily['imbalance_pct'].median()
    high_imbalance_days = (daily['imbalance_pct'] > 50).sum()
    
    print(f"\nDaily Balance:")
    print(f"  Mean imbalance: {mean_imbalance:.1f}%")
    print(f"  Median imbalance: {median_imbalance:.1f}%")
    print(f"  Days >50% imbalance: {high_imbalance_days}")
    print(f"  THRESHOLD: {NL_THRESHOLDS['max_mean_imbalance_pct']}%")
    
    assert mean_imbalance <= NL_THRESHOLDS['max_mean_imbalance_pct'], \
        f"Mean imbalance {mean_imbalance:.1f}% > {NL_THRESHOLDS['max_mean_imbalance_pct']}% threshold"


def test_forecast_baseline_performance(daily_aggregated):
    """
    PREDECLARED: Persistence forecast MAPE ≤20%
    
    RATIONALE: Optimization requires reasonable forecasts.
    Train: 2022, Test: 2023 (chronological split).
    """
    actual, predicted, mape = calculate_forecast_baseline_netherlands(
        daily_aggregated, 
        train_end_date='2023-01-01'
    )
    
    print(f"\nForecast Baseline Performance:")
    print(f"  Method: Persistence (predict tomorrow = today)")
    print(f"  Train: 2022, Test: 2023")
    print(f"  Test days: {len(actual)}")
    print(f"  MAPE: {mape:.1f}%")
    print(f"  THRESHOLD: {NL_THRESHOLDS['max_forecast_mape']}%")
    
    assert mape <= NL_THRESHOLDS['max_forecast_mape'], \
        f"Forecast MAPE {mape:.1f}% > {NL_THRESHOLDS['max_forecast_mape']}% threshold. Data too noisy for optimization."


def test_optimizer_unmet_demand(daily_aggregated):
    """
    PREDECLARED: Optimizer unmet demand ≤5% (SRS Objective 1)
    
    RATIONALE: Product requirement from SRS.
    Test on Q1 2023 (Jan-Mar, 90 days).
    """
    problem = create_netherlands_problem(
        daily_aggregated,
        start_date='2023-01-01',
        months=3
    )
    
    comparison = compare_optimizer_to_baseline(problem)
    
    unmet_pct = comparison['optimizer']['unmet_pct']
    
    print(f"\nOptimizer Unmet Demand:")
    print(f"  Period: Q1 2023 (Jan-Mar)")
    print(f"  Unmet: {comparison['optimizer']['unmet_demand']:.0f} GWh")
    print(f"  Unmet %: {unmet_pct:.2f}%")
    print(f"  THRESHOLD: {NL_THRESHOLDS['max_unmet_demand_pct']}%")
    
    assert unmet_pct <= NL_THRESHOLDS['max_unmet_demand_pct'], \
        f"Unmet demand {unmet_pct:.2f}% > {NL_THRESHOLDS['max_unmet_demand_pct']}% (SRS requirement)"


def test_optimizer_vs_baseline_cost(daily_aggregated):
    """
    PREDECLARED: Optimizer cost ≤95% of baseline (5% improvement)
    
    RATIONALE: Must demonstrate economic value using real EUR costs.
    
    IMPORTANT: Problem uses objective weights (dimensionless), not EUR.
    This test uses real 2022-2023 gas prices for economic comparison.
    
    Test on Q1 2023.
    """
    problem = create_netherlands_problem(
        daily_aggregated,
        start_date='2023-01-01',
        months=3
    )
    
    comparison = compare_optimizer_to_baseline(problem)
    
    # Use EUR costs (not dimensionless objective)
    opt_cost_eur = comparison['optimizer']['cost_eur']
    baseline_cost_eur = comparison['baseline']['cost_eur']
    cost_reduction_pct = comparison['improvement']['cost_reduction_pct']
    cost_savings_eur = comparison['improvement']['cost_savings_eur']
    
    print(f"\nOptimizer vs Baseline - Cost (EUR):")
    print(f"  Period: Q1 2023")
    print(f"  Optimizer cost: {opt_cost_eur:,.0f} EUR")
    print(f"  Baseline cost: {baseline_cost_eur:,.0f} EUR")
    print(f"  Savings: {cost_savings_eur:,.0f} EUR")
    print(f"  Reduction: {cost_reduction_pct:.1f}%")
    print(f"  THRESHOLD: ≥5% reduction")
    
    # Sanity checks
    print(f"\n  Sanity checks:")
    print(f"    Optimizer cost > 0: {opt_cost_eur > 0}")
    print(f"    Baseline cost > 0: {baseline_cost_eur > 0}")
    print(f"    Improvement reasonable (<50%): {cost_reduction_pct < 50}")
    
    assert opt_cost_eur > 0, \
        "Optimizer cost is zero - indicates free resource loophole or solver failure"
    
    assert baseline_cost_eur > 0, \
        "Baseline cost is zero - baseline is invalid"
    
    assert 0 < cost_reduction_pct < 50, \
        f"Cost reduction {cost_reduction_pct:.1f}% outside reasonable range (0-50%). Check calculation."
    
    assert cost_reduction_pct >= 5.0, \
        f"Cost reduction {cost_reduction_pct:.1f}% < 5% threshold. Optimizer doesn't provide sufficient value."


def test_optimizer_vs_baseline_liquid_fuel(daily_aggregated):
    """
    PREDECLARED: Optimizer liquid fuel ≤90% of baseline (10% reduction, SRS Objective 2)
    
    RATIONALE: Product requirement from SRS.
    Test on Q1 2023.
    """
    problem = create_netherlands_problem(
        daily_aggregated,
        start_date='2023-01-01',
        months=3
    )
    
    comparison = compare_optimizer_to_baseline(problem)
    
    opt_liquid = comparison['optimizer']['liquid_fuel']
    baseline_liquid = comparison['baseline']['liquid_fuel']
    liquid_reduction_pct = comparison['improvement']['liquid_fuel_reduction_pct']
    
    print(f"\nOptimizer vs Baseline - Liquid Fuel:")
    print(f"  Period: Q1 2023")
    print(f"  Optimizer liquid fuel: {opt_liquid:.0f} GWh")
    print(f"  Baseline liquid fuel: {baseline_liquid:.0f} GWh")
    print(f"  Reduction: {liquid_reduction_pct:.1f}%")
    print(f"  THRESHOLD: ≥10% reduction (SRS Objective 2)")
    
    # Note: If both are zero, this is actually a pass (no liquid fuel needed)
    if baseline_liquid < 1.0:
        print(f"  NOTE: No liquid fuel used by either method (demand met by gas)")
        pytest.skip("Liquid fuel comparison N/A (neither method needed it)")
    else:
        assert liquid_reduction_pct >= NL_THRESHOLDS['liquid_fuel_reduction_pct'], \
            f"Liquid fuel reduction {liquid_reduction_pct:.1f}% < {NL_THRESHOLDS['liquid_fuel_reduction_pct']}% (SRS requirement)"


def test_trl5_summary():
    """
    Summary test: Print TRL 5 assessment.
    
    This test always passes but reports overall status.
    """
    print("\n" + "="*80)
    print("NETHERLANDS TRL 5 VALIDATION SUMMARY")
    print("="*80)
    
    print("\nGeographic Scope:")
    print("  System: Netherlands national gas transmission")
    print("  Operator: NL-TSO-0001 (Gasunie Transport Services)")
    print("  Source: ENTSOG Physical Flow indicator")
    print("  Period: 2022-2023 (730 days)")
    
    print("\nPredeclared Criteria (docs/NL_TRL5_CRITERIA.md):")
    for key, value in NL_THRESHOLDS.items():
        print(f"  {key}: {value}")
    
    print("\nTo achieve TRL 5, ALL tests must pass with predeclared thresholds.")
    print("Do NOT adjust thresholds to make tests pass.")
    print("\nIf ANY test fails: TRL 5 is NOT achieved.")
    
    print("\nScope of TRL 5:")
    print("  ✅ Algorithm validated on real operational gas data")
    print("  ✅ Optimizer beats naive baseline on real patterns")
    print("  ❌ Does NOT validate Iranian deployment (needs Iranian data)")
    print("  ❌ Does NOT validate operational integration (needs TRL 6+)")
    
    print("="*80)
