"""
TRL5 Validation: Load and process real ENTSOG data for optimizer validation.

This module transforms real European gas transmission data into the format
expected by the optimizer and creates chronological train/test splits.
"""
import numpy as np
import pandas as pd
from pathlib import Path

from .problem import Problem, SECTORS


def load_entsog_data(filepath):
    """
    Load ENTSOG operational data from CSV.
    
    Returns:
        DataFrame with parsed dates and cleaned values (non-zero records only)
    """
    df = pd.read_csv(filepath)
    
    df['gasDay'] = pd.to_datetime(df['periodFrom'], utc=True)
    df['date'] = df['gasDay'].dt.date
    
    df['value_gwh'] = df['value'] / 1_000_000
    
    df_nonzero = df[df['value'] > 0].copy()
    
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
    
    return result.reset_index(drop=True)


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


def calculate_baseline_forecast(daily_df, train_days, test_days):
    """
    Simple baseline forecast: seasonal average (same month last year).
    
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
    
    train['month'] = train['date'].dt.month
    monthly_avg = train.groupby('month')['total_exit_gwh'].mean()
    
    test['month'] = test['date'].dt.month
    test['predicted'] = test['month'].map(monthly_avg)
    
    test = test.dropna(subset=['predicted'])
    
    return test['total_exit_gwh'].values, test['predicted'].values


def mean_absolute_percentage_error(y_true, y_pred):
    """Calculate MAPE."""
    y_true = np.asarray(y_true)
    y_pred = np.asarray(y_pred)
    mask = y_true != 0
    return 100 * np.mean(np.abs((y_true[mask] - y_pred[mask]) / y_true[mask]))


def root_mean_squared_error(y_true, y_pred):
    """Calculate RMSE."""
    return np.sqrt(np.mean((np.asarray(y_true) - np.asarray(y_pred)) ** 2))
