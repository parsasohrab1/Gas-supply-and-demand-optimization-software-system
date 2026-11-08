"""
TRL5 Validation: Load and process real ENTSOG data for optimizer validation.

This module transforms real European gas transmission data into the format
expected by the optimizer and creates chronological train/test splits.
"""
import numpy as np
import pandas as pd
from pathlib import Path

from .problem import Problem, SECTORS


def load_entsog_data(filepath, filter_years=(2022, 2023)):
    """
    Load ENTSOG operational data from CSV.
    
    Parameters:
        filepath: Path to CSV file
        filter_years: Tuple of (start_year, end_year) to filter data. None for all data.
    
    Returns:
        DataFrame with parsed dates and cleaned values (non-zero records only)
    """
    df = pd.read_csv(filepath, low_memory=False)
    
    df['gasDay'] = pd.to_datetime(df['periodFrom'], utc=True)
    df['date'] = df['gasDay'].dt.date
    
    df['value_gwh'] = df['value'] / 1_000_000
    
    df_nonzero = df[df['value'] > 0].copy()
    
    # Filter to requested years
    if filter_years:
        start_year, end_year = filter_years
        mask = (df_nonzero['gasDay'].dt.year >= start_year) & (df_nonzero['gasDay'].dt.year <= end_year)
        df_nonzero = df_nonzero[mask].copy()
    
    return df_nonzero


def aggregate_daily_flows(df):
    """
    Aggregate ENTSOG data to daily total entry/exit flows.
    
    Returns:
        DataFrame with columns: date, total_entry_gwh, total_exit_gwh, net_flow_gwh
    """
    daily = df.groupby(['date', 'directionKey'])['value_gwh'].sum().unstack(fill_value=0)
    
    result = pd.DataFrame({
        'date': daily.index,
        'total_entry_gwh': daily.get('entry', 0).values,
        'total_exit_gwh': daily.get('exit', 0).values,
    })
    result['net_flow_gwh'] = result['total_entry_gwh'] - result['total_exit_gwh']
    
    # Filter data quality issues:
    # 1. Unrealistic outliers (>50000 GWh/d)
    # 2. Days with very low data coverage (<500 GWh/d exit, indicating sparse reporting)
    max_realistic = 50000  # GWh/d  
    min_coverage = 500     # GWh/d - days below this likely have incomplete data
    
    mask_realistic = (
        (result['total_entry_gwh'] < max_realistic) &
        (result['total_exit_gwh'] < max_realistic) &
        (result['total_exit_gwh'] >= min_coverage)
    )
    
    outliers_removed = (~mask_realistic).sum()
    if outliers_removed > 0:
        print(f"Note: Filtered {outliers_removed} days with data quality issues (outliers or incomplete coverage)")
    
    result = result[mask_realistic].reset_index(drop=True)
    
    return result


def create_monthly_problem(daily_df, start_date, months=12):
    """
    Create a Problem instance from daily ENTSOG data aggregated to monthly resolution.
    
    Parameters:
        daily_df: Daily flows DataFrame from aggregate_daily_flows
        start_date: Start date (YYYY-MM-DD)
        months: Number of months
        
    Returns:
        Problem instance with observed data
    """
    daily_df = daily_df.copy()
    daily_df['date'] = pd.to_datetime(daily_df['date'])
    
    start = pd.to_datetime(start_date)
    end = start + pd.DateOffset(months=months)
    
    mask = (daily_df['date'] >= start) & (daily_df['date'] < end)
    subset = daily_df[mask].copy()
    
    if len(subset) == 0:
        raise ValueError(f"No data found between {start_date} and {end}")
    
    subset['month'] = subset['date'].dt.to_period('M')
    
    monthly = subset.groupby('month').agg({
        'total_entry_gwh': 'mean',
        'total_exit_gwh': 'mean',
        'net_flow_gwh': 'mean'
    })
    
    if len(monthly) < months:
        print(f"Warning: Only {len(monthly)} months of data available, requested {months}")
        months = len(monthly)
    
    entry_flow = monthly['total_entry_gwh'].values[:months]
    exit_flow = monthly['total_exit_gwh'].values[:months]
    
    production_capacity = entry_flow * 1.2
    
    demand_total = exit_flow
    demand = {
        'household': demand_total * 0.35,
        'industry': demand_total * 0.30,
        'power': demand_total * 0.25,
        'petrochem': demand_total * 0.10,
    }
    
    turnaround = np.zeros(months)
    spring_months = [i for i in range(months) if (i % 12) in [3, 4]]
    fall_months = [i for i in range(months) if (i % 12) in [8, 9]]
    for m in spring_months[:1] + fall_months[:1]:
        turnaround[m] = 0.08
    
    # Storage in GWh - more realistic: ~5-10 days of average demand
    storage_capacity = demand_total.mean() * 7.0  # working gas capacity
    inject_cap = demand_total.mean() * 0.15  # 15% of daily demand injection rate
    withdraw_cap = demand_total.mean() * 0.25  # 25% of daily demand withdrawal rate
    storage_init = storage_capacity * 0.5  # start at 50% full
    
    problem = Problem(
        months=months,
        prod_cap=production_capacity,
        turnaround=turnaround,
        demand=demand,
        import_cap=production_capacity.mean() * 0.15,
        export_cap=production_capacity * 0.08,
        storage_cap=storage_capacity,
        inject_cap=inject_cap,
        withdraw_cap=withdraw_cap,
        storage_init=storage_init,
    )
    
    return problem


def create_train_test_split(daily_df, train_months=18, test_months=6):
    """
    Create chronological train/test split for forecast validation.
    
    Parameters:
        daily_df: Daily flows DataFrame
        train_months: Number of months for training
        test_months: Number of months for testing
        
    Returns:
        (train_problem, test_problem, train_dates, test_dates)
    """
    daily_df = daily_df.copy()
    daily_df['date'] = pd.to_datetime(daily_df['date'])
    daily_df = daily_df.sort_values('date')
    
    if len(daily_df) < (train_months + test_months) * 25:
        raise ValueError(f"Insufficient data for {train_months}+{test_months} month split")
    
    train_start = daily_df['date'].min()
    train_end = train_start + pd.DateOffset(months=train_months)
    test_start = train_end
    test_end = test_start + pd.DateOffset(months=test_months)
    
    train_problem = create_monthly_problem(daily_df, train_start, train_months)
    test_problem = create_monthly_problem(daily_df, test_start, test_months)
    
    return train_problem, test_problem, (train_start, train_end), (test_start, test_end)


def extract_observed_flows(daily_df, start_date, months=12):
    """
    Extract actual observed monthly flows for comparison with optimizer results.
    
    Returns:
        dict with 'entry', 'exit', 'net' monthly time series
    """
    daily_df = daily_df.copy()
    daily_df['date'] = pd.to_datetime(daily_df['date'])
    
    start = pd.to_datetime(start_date)
    end = start + pd.DateOffset(months=months)
    
    mask = (daily_df['date'] >= start) & (daily_df['date'] < end)
    subset = daily_df[mask].copy()
    subset['month'] = subset['date'].dt.to_period('M')
    
    monthly = subset.groupby('month').agg({
        'total_entry_gwh': 'mean',
        'total_exit_gwh': 'mean',
        'net_flow_gwh': 'mean'
    })
    
    return {
        'entry': monthly['total_entry_gwh'].values,
        'exit': monthly['total_exit_gwh'].values,
        'net': monthly['net_flow_gwh'].values,
    }


def check_physical_constraints(daily_df):
    """
    Validate observed physical constraints in the real data.
    
    Returns:
        dict of constraint check results
    """
    checks = {}
    
    checks['total_records'] = len(daily_df)
    checks['date_range'] = (daily_df['date'].min(), daily_df['date'].max())
    
    checks['entry_nonnegative'] = (daily_df['total_entry_gwh'] >= 0).all()
    checks['exit_nonnegative'] = (daily_df['total_exit_gwh'] >= 0).all()
    
    checks['mean_entry_gwh'] = daily_df['total_entry_gwh'].mean()
    checks['mean_exit_gwh'] = daily_df['total_exit_gwh'].mean()
    checks['mean_imbalance_gwh'] = daily_df['net_flow_gwh'].mean()
    checks['mean_imbalance_pct'] = (
        100 * daily_df['net_flow_gwh'].abs().mean() / daily_df['total_exit_gwh'].mean()
    )
    
    checks['max_daily_imbalance_gwh'] = daily_df['net_flow_gwh'].abs().max()
    
    winter_months = daily_df['date'].apply(lambda d: d.month in [12, 1, 2])
    summer_months = daily_df['date'].apply(lambda d: d.month in [6, 7, 8])
    
    checks['winter_avg_exit_gwh'] = daily_df.loc[winter_months, 'total_exit_gwh'].mean()
    checks['summer_avg_exit_gwh'] = daily_df.loc[summer_months, 'total_exit_gwh'].mean()
    checks['seasonal_demand_ratio'] = (
        checks['winter_avg_exit_gwh'] / checks['summer_avg_exit_gwh'] if checks['summer_avg_exit_gwh'] > 0 else np.nan
    )
    
    return checks


def calculate_baseline_forecast(daily_df, train_days, test_days, method='seasonal'):
    """
    Baseline forecast methods for comparison.
    
    Parameters:
        daily_df: Daily flows DataFrame
        train_days: Number of days for training
        test_days: Number of days for testing
        method: 'seasonal' (monthly average) or 'persistence' (last value)
        
    Returns:
        (actual, predicted) arrays for test period
    """
    daily_df = daily_df.copy()
    daily_df['date'] = pd.to_datetime(daily_df['date'])
    daily_df = daily_df.sort_values('date')
    
    if len(daily_df) < train_days + test_days:
        raise ValueError(f"Need at least {train_days + test_days} days of data")
    
    train = daily_df.iloc[:train_days].copy()
    test = daily_df.iloc[train_days:train_days + test_days].copy()
    
    if method == 'seasonal':
        # Monthly average from training period
        train['month'] = train['date'].dt.month
        monthly_avg = train.groupby('month')['total_exit_gwh'].mean()
        
        test['month'] = test['date'].dt.month
        test['predicted'] = test['month'].map(monthly_avg)
        
    elif method == 'persistence':
        # Naive persistence: repeat last training value
        last_value = train['total_exit_gwh'].iloc[-1]
        test['predicted'] = last_value
        
    else:
        raise ValueError(f"Unknown method: {method}")
    
    test = test.dropna(subset=['predicted'])
    
    return test['total_exit_gwh'].values, test['predicted'].values


def calculate_year_over_year_forecast(daily_df, train_year=2022, test_year=2023):
    """
    Year-over-year forecast: use 2022 data to predict 2023.
    
    Returns:
        dict with actual, predicted, dates for test year
    """
    daily_df = daily_df.copy()
    daily_df['date'] = pd.to_datetime(daily_df['date'])
    daily_df['year'] = daily_df['date'].dt.year
    daily_df['dayofyear'] = daily_df['date'].dt.dayofyear
    
    train = daily_df[daily_df['year'] == train_year].copy()
    test = daily_df[daily_df['year'] == test_year].copy()
    
    # Map by day of year
    train_map = train.set_index('dayofyear')['total_exit_gwh'].to_dict()
    
    test['predicted'] = test['dayofyear'].map(train_map)
    test = test.dropna(subset=['predicted'])
    
    return {
        'actual': test['total_exit_gwh'].values,
        'predicted': test['predicted'].values,
        'dates': test['date'].values
    }


def mean_absolute_percentage_error(y_true, y_pred):
    """Calculate MAPE, excluding near-zero values."""
    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)
    # Exclude very small values to avoid division issues
    threshold = np.percentile(np.abs(y_true), 5)  # Bottom 5%
    mask = np.abs(y_true) > max(threshold, 1.0)
    if mask.sum() == 0:
        return np.inf
    return 100 * np.mean(np.abs((y_true[mask] - y_pred[mask]) / y_true[mask]))


def root_mean_squared_error(y_true, y_pred):
    """Calculate RMSE."""
    return np.sqrt(np.mean((np.asarray(y_true) - np.asarray(y_pred)) ** 2))
