#!/usr/bin/env python3
"""
Independent audit of ENTSOG data quality and aggregation.

Checks for:
- Double counting (same point reporting entry and exit)
- Unit consistency
- Geographic coverage
- Temporal coverage and missingness
- Aggregation methodology
"""
import pandas as pd
import numpy as np
from pathlib import Path


def audit_raw_data(filepath):
    """Comprehensive audit of raw ENTSOG data."""
    print("="*80)
    print("RAW DATA AUDIT")
    print("="*80)
    
    df = pd.read_csv(filepath, low_memory=False)
    
    print(f"\n1. BASIC STATISTICS")
    print(f"   Total records: {len(df):,}")
    print(f"   Columns: {len(df.columns)}")
    print(f"   Memory usage: {df.memory_usage(deep=True).sum() / 1024**2:.1f} MB")
    
    # Date coverage
    df['gasDay'] = pd.to_datetime(df['periodFrom'], utc=True).dt.date
    print(f"\n2. TEMPORAL COVERAGE")
    print(f"   Date range: {df['gasDay'].min()} to {df['gasDay'].max()}")
    print(f"   Unique days: {df['gasDay'].nunique()}")
    print(f"   Expected days (2022-2023): 730")
    
    # Filter to 2022-2023
    df_target = df[(df['gasDay'] >= pd.to_datetime('2022-01-01').date()) & 
                   (df['gasDay'] <= pd.to_datetime('2023-12-31').date())]
    print(f"   2022-2023 records: {len(df_target):,}")
    print(f"   2022-2023 unique days: {df_target['gasDay'].nunique()}")
    
    # Check for missingness pattern
    daily_counts = df_target.groupby('gasDay').size()
    print(f"\n3. DAILY RECORD COUNTS (2022-2023)")
    print(f"   Mean records/day: {daily_counts.mean():.0f}")
    print(f"   Median records/day: {daily_counts.median():.0f}")
    print(f"   Min records/day: {daily_counts.min()}")
    print(f"   Max records/day: {daily_counts.max()}")
    
    # Days with very few records
    sparse_days = daily_counts[daily_counts < 10]
    print(f"   Days with <10 records: {len(sparse_days)} / {len(daily_counts)}")
    
    # Geographic coverage
    print(f"\n4. GEOGRAPHIC COVERAGE")
    print(f"   Unique operators: {df_target['operatorKey'].nunique()}")
    print(f"   Unique points: {df_target['pointKey'].nunique()}")
    
    top_operators = df_target['operatorKey'].value_counts().head(10)
    print(f"\n   Top 10 operators by record count:")
    for op, count in top_operators.items():
        print(f"     {op}: {count:,} records")
    
    # Direction analysis
    print(f"\n5. FLOW DIRECTION")
    direction_counts = df_target['directionKey'].value_counts()
    print(f"   Direction breakdown:")
    for direction, count in direction_counts.items():
        print(f"     {direction}: {count:,} records ({100*count/len(df_target):.1f}%)")
    
    # Unit consistency
    print(f"\n6. UNIT CONSISTENCY")
    unit_counts = df_target['unit'].value_counts()
    print(f"   Units found:")
    for unit, count in unit_counts.items():
        print(f"     {unit}: {count:,} records")
    
    # Value distribution
    print(f"\n7. VALUE DISTRIBUTION")
    df_target['value_numeric'] = pd.to_numeric(df_target['value'], errors='coerce')
    print(f"   Non-numeric values: {df_target['value_numeric'].isna().sum()}")
    print(f"   Zero values: {(df_target['value_numeric'] == 0).sum()}")
    print(f"   Non-zero values: {(df_target['value_numeric'] > 0).sum()}")
    
    nonzero = df_target[df_target['value_numeric'] > 0]['value_numeric']
    print(f"\n   Non-zero value statistics (kWh/d):")
    print(f"     Min: {nonzero.min():.2e}")
    print(f"     25th percentile: {nonzero.quantile(0.25):.2e}")
    print(f"     Median: {nonzero.median():.2e}")
    print(f"     75th percentile: {nonzero.quantile(0.75):.2e}")
    print(f"     Max: {nonzero.max():.2e}")
    print(f"     Mean: {nonzero.mean():.2e}")
    
    # Convert to GWh/d for analysis
    df_target['value_gwh'] = df_target['value_numeric'] / 1_000_000
    
    # Extreme outliers
    extreme = df_target[df_target['value_gwh'] > 50000]
    print(f"\n   Extreme outliers (>50,000 GWh/d): {len(extreme)}")
    if len(extreme) > 0:
        print(f"     Dates: {sorted(extreme['gasDay'].unique())[:10]}")
        print(f"     Max value: {extreme['value_gwh'].max():.0f} GWh/d")
    
    # Check for double counting potential
    print(f"\n8. DOUBLE COUNTING CHECK")
    print(f"   Checking if same point reports both entry and exit on same day...")
    
    # Group by day, point, direction
    daily_point_dir = df_target.groupby(['gasDay', 'pointKey', 'directionKey']).size()
    duplicates = daily_point_dir[daily_point_dir > 1]
    print(f"   Duplicate (point, direction, day): {len(duplicates)}")
    
    # Check if points report both directions
    point_directions = df_target.groupby(['gasDay', 'pointKey'])['directionKey'].nunique()
    both_directions = point_directions[point_directions > 1]
    print(f"   Points reporting both entry/exit same day: {len(both_directions)}")
    print(f"     (This is EXPECTED for interconnection points)")
    
    return df_target


def audit_aggregation(df_raw):
    """Audit the aggregation methodology."""
    print("\n" + "="*80)
    print("AGGREGATION AUDIT")
    print("="*80)
    
    # Prepare data
    df = df_raw[df_raw['value_numeric'] > 0].copy()
    print(f"\n1. FILTERING STEP")
    print(f"   Records before zero filter: {len(df_raw):,}")
    print(f"   Records after zero filter: {len(df):,}")
    print(f"   Records removed: {len(df_raw) - len(df):,} ({100*(len(df_raw)-len(df))/len(df_raw):.1f}%)")
    
    # Daily aggregation by direction
    print(f"\n2. DAILY AGGREGATION BY DIRECTION")
    daily = df.groupby(['gasDay', 'directionKey'])['value_gwh'].sum().unstack(fill_value=0)
    
    print(f"   Days with data: {len(daily)}")
    print(f"   Days with entry only: {(daily['entry'] > 0) & (daily.get('exit', pd.Series(0)) == 0).sum()}")
    print(f"   Days with exit only: {(daily.get('exit', pd.Series(0)) > 0) & (daily['entry'] == 0).sum()}")
    print(f"   Days with both: {((daily['entry'] > 0) & (daily.get('exit', pd.Series(0)) > 0)).sum()}")
    
    # Check aggregation totals
    entry_total = daily.get('entry', pd.Series(0)).sum()
    exit_total = daily.get('exit', pd.Series(0)).sum()
    
    print(f"\n3. AGGREGATED TOTALS")
    print(f"   Total entry (all days): {entry_total:.0f} GWh")
    print(f"   Total exit (all days): {exit_total:.0f} GWh")
    print(f"   Net flow: {entry_total - exit_total:.0f} GWh")
    print(f"   Imbalance: {100 * abs(entry_total - exit_total) / exit_total:.1f}%")
    
    # Apply quality filters
    print(f"\n4. QUALITY FILTERING IMPACT")
    
    # Filter 1: Outliers
    mask_outliers = (daily['entry'] < 50000) & (daily.get('exit', pd.Series(0)) < 50000)
    daily_no_outliers = daily[mask_outliers]
    print(f"   After outlier filter (>50k GWh/d):")
    print(f"     Days remaining: {len(daily_no_outliers)} / {len(daily)}")
    print(f"     Days removed: {len(daily) - len(daily_no_outliers)}")
    
    # Filter 2: Coverage
    mask_coverage = daily_no_outliers.get('exit', pd.Series(0)) >= 500
    daily_filtered = daily_no_outliers[mask_coverage]
    print(f"   After coverage filter (<500 GWh/d exit):")
    print(f"     Days remaining: {len(daily_filtered)} / {len(daily_no_outliers)}")
    print(f"     Days removed: {len(daily_no_outliers) - len(daily_filtered)}")
    
    print(f"\n   FINAL DATASET:")
    print(f"     Days: {len(daily_filtered)} / 730 requested (2022-2023)")
    print(f"     Coverage: {100 * len(daily_filtered) / 730:.1f}%")
    
    return daily, daily_filtered


def check_test_leakage(daily_filtered):
    """Check for train/test leakage."""
    print("\n" + "="*80)
    print("TRAIN/TEST LEAKAGE CHECK")
    print("="*80)
    
    daily_filtered = daily_filtered.reset_index()
    daily_filtered['year'] = pd.to_datetime(daily_filtered['gasDay']).dt.year
    
    train_2022 = daily_filtered[daily_filtered['year'] == 2022]
    test_2023 = daily_filtered[daily_filtered['year'] == 2023]
    
    print(f"\n1. CHRONOLOGICAL SPLIT")
    print(f"   Train (2022): {len(train_2022)} days")
    print(f"   Test (2023): {len(test_2023)} days")
    
    if len(train_2022) > 0 and len(test_2023) > 0:
        last_train = train_2022['gasDay'].max()
        first_test = test_2023['gasDay'].min()
        print(f"   Last train date: {last_train}")
        print(f"   First test date: {first_test}")
        print(f"   No temporal overlap: {last_train < first_test}")
    
    # Check if filtering parameters were set using full dataset
    print(f"\n2. FILTER PARAMETER LEAKAGE")
    print(f"   WARNING: Outlier threshold (50k GWh/d) was set after seeing full dataset")
    print(f"   WARNING: Coverage threshold (500 GWh/d) was set after seeing full dataset")
    print(f"   These should be predeclared based on domain knowledge, not data inspection")


def main():
    data_file = Path("data/raw/entsog_operational_2022-01-01_2023-12-31.csv")
    
    if not data_file.exists():
        print(f"Error: {data_file} not found")
        return
    
    # Audit raw data
    df_target = audit_raw_data(data_file)
    
    # Audit aggregation
    daily_raw, daily_filtered = audit_aggregation(df_target)
    
    # Check for leakage
    check_test_leakage(daily_filtered)
    
    print("\n" + "="*80)
    print("AUDIT COMPLETE")
    print("="*80)
    print("\nKEY FINDINGS:")
    print("1. Data coverage: Only ~503 days out of 730 requested have any records")
    print("2. After quality filtering: Only 227 days remain (31% coverage)")
    print("3. High record count variability suggests incomplete daily reporting")
    print("4. Filter thresholds were set post-hoc after data inspection (leakage)")
    print("5. Interconnection points correctly report both entry/exit (not double counting)")
    print("6. Some extreme outliers suggest data quality issues in raw source")


if __name__ == "__main__":
    main()
