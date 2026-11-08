#!/usr/bin/env python3
"""
Extract a single coherent balancing zone from ENTSOG data.

Goal: Get one country/operator with complete, non-duplicated data.
"""
import pandas as pd
import numpy as np
from pathlib import Path


def analyze_operators(df):
    """Analyze which operators have good coverage."""
    print("="*80)
    print("OPERATOR ANALYSIS")
    print("="*80)
    
    # Group by operator and count days
    operator_days = df.groupby('operatorKey')['gasDay'].nunique().sort_values(ascending=False)
    operator_records = df.groupby('operatorKey').size().sort_values(ascending=False)
    
    print(f"\nTop 20 operators by record count:")
    print(f"{'Operator':<20} {'Days':<10} {'Records':<10} {'Rec/Day':<10}")
    print("-"*50)
    
    for op in operator_records.head(20).index:
        days = operator_days[op]
        records = operator_records[op]
        rec_per_day = records / days if days > 0 else 0
        print(f"{op:<20} {days:<10} {records:<10} {rec_per_day:<10.1f}")
    
    return operator_days, operator_records


def analyze_operator_points(df, operator_key):
    """Analyze points for a specific operator."""
    print(f"\n{'='*80}")
    print(f"DETAILED ANALYSIS: {operator_key}")
    print("="*80)
    
    op_df = df[df['operatorKey'] == operator_key].copy()
    
    print(f"\nTotal records: {len(op_df)}")
    print(f"Date range: {op_df['gasDay'].min()} to {op_df['gasDay'].max()}")
    print(f"Unique days: {op_df['gasDay'].nunique()}")
    
    # Point types
    print(f"\nPoint types:")
    for pt, count in op_df['pointType'].value_counts().items():
        print(f"  {pt}: {count}")
    
    # Direction
    print(f"\nDirections:")
    for d, count in op_df['directionKey'].value_counts().items():
        print(f"  {d}: {count}")
    
    # Indicators
    print(f"\nIndicators:")
    for ind, count in op_df['indicator'].value_counts().items():
        print(f"  {ind}: {count}")
    
    # Flow status
    if 'flowStatus' in op_df.columns:
        print(f"\nFlow status:")
        for fs, count in op_df['flowStatus'].value_counts().items():
            print(f"  {fs}: {count}")
    
    # Check for aggregated points
    aggregated = op_df[op_df['pointType'] == 'Aggregated']
    print(f"\nAggregated points: {len(aggregated)} records")
    if len(aggregated) > 0:
        print(f"  Unique aggregated points: {aggregated['pointKey'].nunique()}")
        print(f"  Days with aggregated data: {aggregated['gasDay'].nunique()}")
    
    return op_df


def check_single_zone_viability(op_df, operator_key):
    """Check if this operator's data is suitable for TRL 5 validation."""
    print(f"\n{'='*80}")
    print(f"SUITABILITY ASSESSMENT: {operator_key}")
    print("="*80)
    
    # Calculate coverage
    date_range = pd.date_range(
        start=op_df['gasDay'].min(),
        end=op_df['gasDay'].max(),
        freq='D'
    )
    total_days = len(date_range)
    covered_days = op_df['gasDay'].nunique()
    coverage_pct = 100 * covered_days / total_days
    
    print(f"\nTemporal Coverage:")
    print(f"  Date range: {op_df['gasDay'].min()} to {op_df['gasDay'].max()}")
    print(f"  Total days in range: {total_days}")
    print(f"  Days with data: {covered_days}")
    print(f"  Coverage: {coverage_pct:.1f}%")
    
    # Daily data completeness
    daily_records = op_df.groupby('gasDay').size()
    print(f"\nDaily Records:")
    print(f"  Mean: {daily_records.mean():.1f}")
    print(f"  Median: {daily_records.median():.0f}")
    print(f"  Min: {daily_records.min()}")
    print(f"  Max: {daily_records.max()}")
    
    # Check for Physical Flow data
    physical = op_df[op_df['indicator'] == 'Physical Flow']
    print(f"\nPhysical Flow Data:")
    print(f"  Records: {len(physical)}")
    print(f"  Days: {physical['gasDay'].nunique()}")
    
    # Aggregate daily flows
    physical['value_gwh'] = pd.to_numeric(physical['value'], errors='coerce') / 1_000_000
    daily_flows = physical.groupby(['gasDay', 'directionKey'])['value_gwh'].sum().unstack(fill_value=0)
    
    if len(daily_flows) > 0:
        print(f"\nDaily Aggregated Flows:")
        print(f"  Days with entry: {(daily_flows.get('entry', pd.Series(0)) > 0).sum()}")
        print(f"  Days with exit: {(daily_flows.get('exit', pd.Series(0)) > 0).sum()}")
        
        if 'entry' in daily_flows.columns and 'exit' in daily_flows.columns:
            daily_flows['imbalance_pct'] = 100 * abs(
                daily_flows['entry'] - daily_flows['exit']
            ) / daily_flows['exit'].replace(0, np.nan)
            
            print(f"\nImbalance Statistics:")
            print(f"  Mean: {daily_flows['imbalance_pct'].mean():.1f}%")
            print(f"  Median: {daily_flows['imbalance_pct'].median():.1f}%")
            print(f"  >30%: {(daily_flows['imbalance_pct'] > 30).sum()} days")
    
    # Assessment
    print(f"\n{'='*80}")
    print("SUITABILITY: ", end="")
    
    suitable = True
    issues = []
    
    if coverage_pct < 70:
        suitable = False
        issues.append(f"Coverage {coverage_pct:.1f}% < 70%")
    
    if covered_days < 500:
        suitable = False
        issues.append(f"Only {covered_days} days (need >500)")
    
    if len(physical) < covered_days:
        suitable = False
        issues.append(f"Missing Physical Flow data on some days")
    
    if suitable:
        print("✅ SUITABLE for TRL 5 validation")
    else:
        print("❌ NOT SUITABLE")
        for issue in issues:
            print(f"  - {issue}")
    
    print("="*80)
    
    return suitable, daily_flows if len(daily_flows) > 0 else None


def main():
    data_file = Path("data/raw/entsog_operational_2022-01-01_2023-12-31.csv")
    
    if not data_file.exists():
        print(f"Error: {data_file} not found")
        return
    
    print("Loading ENTSOG data...")
    df = pd.read_csv(data_file, low_memory=False)
    df['gasDay'] = pd.to_datetime(df['periodFrom'], utc=True).dt.date
    df['value_numeric'] = pd.to_numeric(df['value'], errors='coerce')
    
    # Filter to 2022-2023
    df = df[
        (df['gasDay'] >= pd.to_datetime('2022-01-01').date()) &
        (df['gasDay'] <= pd.to_datetime('2023-12-31').date())
    ]
    
    print(f"Loaded {len(df):,} records")
    print(f"Date range: {df['gasDay'].min()} to {df['gasDay'].max()}")
    
    # Analyze operators
    operator_days, operator_records = analyze_operators(df)
    
    # Pick top 3 operators to analyze in detail
    top_operators = operator_records.head(5).index.tolist()
    
    best_operator = None
    best_data = None
    
    for op in top_operators:
        op_df = analyze_operator_points(df, op)
        suitable, daily_flows = check_single_zone_viability(op_df, op)
        
        if suitable and best_operator is None:
            best_operator = op
            best_data = (op_df, daily_flows)
    
    # Summary
    print(f"\n{'='*80}")
    print("FINAL RECOMMENDATION")
    print("="*80)
    
    if best_operator:
        print(f"\n✅ Use operator: {best_operator}")
        print(f"   This represents a single, coherent balancing zone")
        print(f"   with adequate coverage for TRL 5 validation.")
    else:
        print(f"\n❌ No single operator meets TRL 5 criteria")
        print(f"   BLOCKER: Cannot achieve TRL 5 with available data")
        print(f"\n   Options:")
        print(f"   1. Obtain better quality data source")
        print(f"   2. Accept TRL 4 status with documented data limitation")
        print(f"   3. Use synthetic/representative data for demonstration")


if __name__ == "__main__":
    main()
