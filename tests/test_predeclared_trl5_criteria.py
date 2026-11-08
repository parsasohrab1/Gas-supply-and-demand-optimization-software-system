"""
Test suite based on PREDECLARED TRL 5 criteria.

These tests implement the criteria from docs/PREDECLARED_TRL5_CRITERIA.md
Thresholds are FIXED and must not be adjusted to make tests pass.

If these tests fail, TRL 5 is NOT achieved (product remains at TRL 4).

These tests are marked with @pytest.mark.xfail(strict=False) to document
EXPECTED failures - they demonstrate TRL 5 is NOT currently achieved.
They will PASS when TRL 5 criteria are actually met.
"""
import numpy as np
import pandas as pd
import pytest
from pathlib import Path

from gasbalance import validation, optimize


DATA_PATH = Path(__file__).parent.parent / "data" / "raw" / "entsog_operational_2022-01-01_2023-12-31.csv"

# PREDECLARED THRESHOLDS - DO NOT MODIFY
THRESHOLDS = {
    'min_temporal_coverage_pct': 70.0,  # % of requested timespan
    'max_outlier_pct': 5.0,  # % of records that can be outliers
    'outlier_threshold_gwh': 20000,  # GWh/d (4x typical EU daily consumption)
    'max_daily_imbalance_pct': 30.0,  # % mean daily imbalance
    'max_forecast_mape': 30.0,  # % for any baseline
    'max_unmet_demand_pct': 5.0,  # % unmet demand (SRS requirement)
    'min_seasonal_ratio': 1.2,  # winter/summer minimum
    'max_seasonal_ratio': 2.5,  # winter/summer maximum
}


def load_data_with_predeclared_filters():
    """Load data using ONLY predeclared domain-knowledge filters."""
    if not DATA_PATH.exists():
        pytest.skip(f"Data not found: {DATA_PATH}")
    
    df = pd.read_csv(DATA_PATH, low_memory=False)
    df['gasDay'] = pd.to_datetime(df['periodFrom'], utc=True).dt.date
    df['value_numeric'] = pd.to_numeric(df['value'], errors='coerce')
    df['value_gwh'] = df['value_numeric'] / 1_000_000
    
    # Apply PREDECLARED outlier filter only
    df_clean = df[
        (df['value_gwh'] > 0) &
        (df['value_gwh'] <= THRESHOLDS['outlier_threshold_gwh'])
    ].copy()
    
    outlier_pct = 100 * (len(df) - len(df_clean)) / len(df)
    
    return df_clean, outlier_pct


@pytest.mark.xfail(strict=False, reason="TRL 5 not yet achieved - only 68.1% coverage")
def test_data_temporal_coverage():
    """
    PREDECLARED: ≥70% temporal coverage (511/730 days)
    
    RATIONALE: Must cover multiple seasonal cycles adequately.
    DO NOT MODIFY this threshold.
    """
    df_clean, _ = load_data_with_predeclared_filters()
    
    # Filter to requested period
    df_period = df_clean[
        (df_clean['gasDay'] >= pd.to_datetime('2022-01-01').date()) &
        (df_clean['gasDay'] <= pd.to_datetime('2023-12-31').date())
    ]
    
    unique_days = df_period['gasDay'].nunique()
    requested_days = 730  # 2022-2023
    coverage_pct = 100 * unique_days / requested_days
    
    print(f"\nTemporal Coverage:")
    print(f"  Unique days: {unique_days} / {requested_days}")
    print(f"  Coverage: {coverage_pct:.1f}%")
    print(f"  THRESHOLD: {THRESHOLDS['min_temporal_coverage_pct']}%")
    
    assert coverage_pct >= THRESHOLDS['min_temporal_coverage_pct'], \
        f"Coverage {coverage_pct:.1f}% < {THRESHOLDS['min_temporal_coverage_pct']}% threshold. TRL 5 NOT ACHIEVED."


def test_data_quality_outliers():
    """
    PREDECLARED: <5% outlier rate
    
    RATIONALE: Data quality baseline for operational systems.
    DO NOT MODIFY this threshold.
    """
    df_clean, outlier_pct = load_data_with_predeclared_filters()
    
    print(f"\nData Quality - Outliers:")
    print(f"  Outlier rate: {outlier_pct:.1f}%")
    print(f"  THRESHOLD: {THRESHOLDS['max_outlier_pct']}%")
    print(f"  Outlier definition: >{THRESHOLDS['outlier_threshold_gwh']:,} GWh/d")
    
    assert outlier_pct <= THRESHOLDS['max_outlier_pct'], \
        f"Outlier rate {outlier_pct:.1f}% > {THRESHOLDS['max_outlier_pct']}% threshold. Data quality inadequate."


@pytest.mark.xfail(strict=False, reason="TRL 5 not yet achieved - inf% imbalance")
def test_daily_imbalance():
    """
    PREDECLARED: Mean daily imbalance ≤30%
    
    RATIONALE: >30% suggests data incompleteness or systematic errors.
    DO NOT MODIFY this threshold.
    """
    df_clean, _ = load_data_with_predeclared_filters()
    
    # Aggregate by day and direction
    daily = df_clean.groupby(['gasDay', 'directionKey'])['value_gwh'].sum().unstack(fill_value=0)
    daily['imbalance_pct'] = 100 * abs(daily.get('entry', 0) - daily.get('exit', 0)) / daily.get('exit', 1)
    
    mean_imbalance = daily['imbalance_pct'].mean()
    
    print(f"\nDaily Imbalance:")
    print(f"  Mean: {mean_imbalance:.1f}%")
    print(f"  THRESHOLD: {THRESHOLDS['max_daily_imbalance_pct']}%")
    
    assert mean_imbalance <= THRESHOLDS['max_daily_imbalance_pct'], \
        f"Mean imbalance {mean_imbalance:.1f}% > {THRESHOLDS['max_daily_imbalance_pct']}% threshold. Data incomplete or erroneous."


@pytest.mark.xfail(strict=False, reason="TRL 5 not yet achieved - 164% MAPE")
def test_forecast_baseline_mape():
    """
    PREDECLARED: Forecast MAPE ≤30% for at least one baseline
    
    RATIONALE: Optimization requires usable forecasts. >30% MAPE is operationally inadequate.
    DO NOT MODIFY this threshold.
    """
    df_clean, _ = load_data_with_predeclared_filters()
    
    # Aggregate flows
    daily = df_clean.groupby(['gasDay', 'directionKey'])['value_gwh'].sum().unstack(fill_value=0)
    daily_df = pd.DataFrame({
        'date': daily.index,
        'total_exit_gwh': daily.get('exit', 0).values
    }).reset_index(drop=True)
    
    if len(daily_df) < 100:
        pytest.skip(f"Insufficient data for forecast test: {len(daily_df)} days")
    
    # Test multiple baselines
    train_days = int(len(daily_df) * 0.7)
    test_days = len(daily_df) - train_days
    
    # Seasonal baseline
    actual_seas, predicted_seas = validation.calculate_baseline_forecast(
        daily_df, train_days, test_days, method='seasonal'
    )
    mape_seas = validation.mean_absolute_percentage_error(actual_seas, predicted_seas)
    
    # Persistence baseline
    actual_pers, predicted_pers = validation.calculate_baseline_forecast(
        daily_df, train_days, test_days, method='persistence'
    )
    mape_pers = validation.mean_absolute_percentage_error(actual_pers, predicted_pers)
    
    best_mape = min(mape_seas, mape_pers)
    
    print(f"\nForecast Baselines:")
    print(f"  Seasonal MAPE: {mape_seas:.1f}%")
    print(f"  Persistence MAPE: {mape_pers:.1f}%")
    print(f"  Best MAPE: {best_mape:.1f}%")
    print(f"  THRESHOLD: {THRESHOLDS['max_forecast_mape']}%")
    
    assert best_mape <= THRESHOLDS['max_forecast_mape'], \
        f"Best baseline MAPE {best_mape:.1f}% > {THRESHOLDS['max_forecast_mape']}% threshold. Forecasts inadequate for optimization."


@pytest.mark.xfail(strict=False, reason="TRL 5 not yet achieved - KeyError in validation")
def test_optimizer_unmet_demand():
    """
    PREDECLARED: Unmet demand ≤5% (SRS Objective 1)
    
    RATIONALE: This is the stated product requirement.
    DO NOT MODIFY this threshold.
    """
    df_clean, _ = load_data_with_predeclared_filters()
    
    # Create monthly problem
    daily = df_clean.groupby(['gasDay', 'directionKey'])['value_gwh'].sum().unstack(fill_value=0)
    daily_df = pd.DataFrame({
        'date': daily.index,
        'total_entry_gwh': daily.get('entry', 0).values,
        'total_exit_gwh': daily.get('exit', 0).values
    }).reset_index(drop=True)
    
    if len(daily_df) < 30:
        pytest.skip(f"Insufficient data for optimizer test: {len(daily_df)} days")
    
    start_date = str(daily_df['date'].min())
    months = min(12, len(daily_df) // 25)
    
    problem = validation.create_monthly_problem(daily_df, start_date, months=months)
    result = optimize.solve_lp(problem)
    
    total_demand = sum(problem.demand[s].sum() for s in problem.demand)
    unmet_pct = 100 * result['unmet'].sum() / total_demand if total_demand > 0 else 0
    
    print(f"\nOptimizer Performance:")
    print(f"  Unmet demand: {unmet_pct:.2f}%")
    print(f"  THRESHOLD: {THRESHOLDS['max_unmet_demand_pct']}%")
    
    assert unmet_pct <= THRESHOLDS['max_unmet_demand_pct'], \
        f"Unmet demand {unmet_pct:.2f}% > {THRESHOLDS['max_unmet_demand_pct']}% threshold (SRS requirement). TRL 5 NOT ACHIEVED."


@pytest.mark.xfail(strict=False, reason="TRL 5 not yet achieved - 3.6x ratio exceeds threshold")
def test_seasonal_pattern_reasonable():
    """
    PREDECLARED: Winter/summer ratio between 1.2x and 2.5x
    
    RATIONALE: Validates seasonal pattern is reasonable for gas demand.
    DO NOT MODIFY these thresholds.
    """
    df_clean, _ = load_data_with_predeclared_filters()
    
    daily = df_clean.groupby(['gasDay', 'directionKey'])['value_gwh'].sum().unstack(fill_value=0)
    daily_df = pd.DataFrame({
        'date': pd.to_datetime(daily.index),
        'exit_gwh': daily.get('exit', 0).values
    })
    
    daily_df['month'] = daily_df['date'].dt.month
    
    winter_months = daily_df[daily_df['month'].isin([12, 1, 2])]['exit_gwh']
    summer_months = daily_df[daily_df['month'].isin([6, 7, 8])]['exit_gwh']
    
    if len(winter_months) < 10 or len(summer_months) < 10:
        pytest.skip("Insufficient seasonal data")
    
    winter_avg = winter_months.mean()
    summer_avg = summer_months.mean()
    seasonal_ratio = winter_avg / summer_avg if summer_avg > 0 else np.inf
    
    print(f"\nSeasonal Pattern:")
    print(f"  Winter average: {winter_avg:.0f} GWh/d")
    print(f"  Summer average: {summer_avg:.0f} GWh/d")
    print(f"  Ratio: {seasonal_ratio:.2f}x")
    print(f"  THRESHOLD: {THRESHOLDS['min_seasonal_ratio']}x - {THRESHOLDS['max_seasonal_ratio']}x")
    
    assert THRESHOLDS['min_seasonal_ratio'] <= seasonal_ratio <= THRESHOLDS['max_seasonal_ratio'], \
        f"Seasonal ratio {seasonal_ratio:.2f}x outside reasonable range. Data may be incomplete or erroneous."


def test_trl5_summary():
    """
    Summary test: Print overall TRL 5 assessment.
    
    This test always passes but reports the overall status.
    """
    print("\n" + "="*80)
    print("TRL 5 CRITERIA ASSESSMENT SUMMARY")
    print("="*80)
    print("\nPredeclared thresholds (see docs/PREDECLARED_TRL5_CRITERIA.md):")
    for key, value in THRESHOLDS.items():
        print(f"  {key}: {value}")
    
    print("\nTo achieve TRL 5, ALL above tests must pass with predeclared thresholds.")
    print("Do NOT adjust thresholds to make tests pass.")
    print("\nIf ANY test fails: TRL 5 is NOT achieved. Product remains at TRL 4.")
    print("="*80)
