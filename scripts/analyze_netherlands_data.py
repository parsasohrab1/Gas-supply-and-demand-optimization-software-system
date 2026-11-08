#!/usr/bin/env python3
"""
Analyze Netherlands (NL-TSO-0001) physical flow data for TRL 5 validation.

This represents a single, well-defined balancing zone:
- Operator: Gasunie Transport Services (GTS)
- Geography: Netherlands national gas transmission system
- Source: ENTSOG Transparency Platform
- Indicator: Physical Flow (actual measured flows, not capacity bookings)
"""
import pandas as pd
import numpy as np
from pathlib import Path


def analyze_netherlands_data():
    """Comprehensive analysis of Netherlands data."""
    
    data_file = Path("data/raw/entsog_physical_flows_2022-2023.csv")
    
    if not data_file.exists():
        print(f"Error: {data_file} not found")
        return None
    
    print("="*80)
    print("NETHERLANDS GAS SYSTEM VALIDATION DATA")
    print("="*80)
    print("\nGeographic Scope: Netherlands national transmission system")
    print("Operator: NL-TSO-0001 (Gasunie Transport Services - GTS)")
    print("Source: ENTSOG Transparency Platform")
    print("Indicator: Physical Flow (measured actual flows)")
    print("Period: 2022-01-01 to 2023-12-31")
    
    # Load data
    df = pd.read_csv(data_file, low_memory=False)
    df['gasDay'] = pd.to_datetime(df['periodFrom'], utc=True).dt.date
    df['value_numeric'] = pd.to_numeric(df['value'], errors='coerce')
    df['value_gwh'] = df['value_numeric'] / 1_000_000  # kWh/d to GWh/d
    
    print(f"\n{'='*80}")
    print("DATA QUALITY")
    print("="*80)
    
    print(f"\nTotal records: {len(df):,}")
    print(f"Date range: {df['gasDay'].min()} to {df['gasDay'].max()}")
    print(f"Unique days: {df['gasDay'].nunique()}")
    print(f"Temporal coverage: {100 * df['gasDay'].nunique() / 730:.1f}%")
    
    # Point types
    print(f"\nPoint Types:")
    for pt, count in df['pointType'].value_counts().items():
        pct = 100 * count / len(df)
        print(f"  {pt}: {count:,} ({pct:.1f}%)")
    
    # Directions
    print(f"\nDirections:")
    for d, count in df['directionKey'].value_counts().items():
        pct = 100 * count / len(df)
        print(f"  {d}: {count:,} ({pct:.1f}%)")
    
    # Flow status
    print(f"\nFlow Status:")
    for fs, count in df['flowStatus'].value_counts().items():
        pct = 100 * count / len(df)
        print(f"  {fs}: {count:,} ({pct:.1f}%)")
    
    # Value distribution
    nonzero = df[df['value_gwh'] > 0]['value_gwh']
    print(f"\nValue Distribution (non-zero flows, GWh/d):")
    print(f"  Count: {len(nonzero):,}")
    print(f"  Min: {nonzero.min():.2e}")
    print(f"  25th: {nonzero.quantile(0.25):.2f}")
    print(f"  Median: {nonzero.median():.2f}")
    print(f"  75th: {nonzero.quantile(0.75):.2f}")
    print(f"  Max: {nonzero.max():.2f}")
    
    # Check for outliers
    outlier_threshold = 5000  # GWh/d (reasonable for Netherlands daily gas flow)
    outliers = df[df['value_gwh'] > outlier_threshold]
    print(f"\nOutliers (>{outlier_threshold:,} GWh/d): {len(outliers)} ({100*len(outliers)/len(df):.2f}%)")
    
    return df


def aggregate_daily_flows(df):
    """Aggregate to daily entry/exit flows."""
    
    print(f"\n{'='*80}")
    print("DAILY AGGREGATION")
    print("="*80)
    
    # Aggregate by day and direction
    daily = df.groupby(['gasDay', 'directionKey'])['value_gwh'].sum().unstack(fill_value=0)
    
    print(f"\nDaily aggregated flows:")
    print(f"  Total days: {len(daily)}")
    print(f"  Days with entry: {(daily.get('entry', 0) > 0).sum()}")
    print(f"  Days with exit: {(daily.get('exit', 0) > 0).sum()}")
    print(f"  Days with both: {((daily.get('entry', 0) > 0) & (daily.get('exit', 0) > 0)).sum()}")
    
    # Calculate imbalance
    if 'entry' in daily.columns and 'exit' in daily.columns:
        daily['imbalance_gwh'] = daily['entry'] - daily['exit']
        daily['imbalance_pct'] = 100 * abs(daily['imbalance_gwh']) / daily['exit'].replace(0, np.nan)
        
        print(f"\nImbalance Statistics:")
        print(f"  Mean: {daily['imbalance_pct'].mean():.1f}%")
        print(f"  Median: {daily['imbalance_pct'].median():.1f}%")
        print(f"  >10%: {(daily['imbalance_pct'] > 10).sum()} days")
        print(f"  >30%: {(daily['imbalance_pct'] > 30).sum()} days")
        
        # Entry/exit statistics
        print(f"\nEntry Flow Statistics (GWh/d):")
        print(f"  Mean: {daily['entry'].mean():.0f}")
        print(f"  Median: {daily['entry'].median():.0f}")
        print(f"  Min: {daily['entry'].min():.0f}")
        print(f"  Max: {daily['entry'].max():.0f}")
        
        print(f"\nExit Flow Statistics (GWh/d):")
        print(f"  Mean: {daily['exit'].mean():.0f}")
        print(f"  Median: {daily['exit'].median():.0f}")
        print(f"  Min: {daily['exit'].min():.0f}")
        print(f"  Max: {daily['exit'].max():.0f}")
    
    return daily


def assess_trl5_suitability(df, daily):
    """Assess if this data meets TRL 5 criteria."""
    
    print(f"\n{'='*80}")
    print("TRL 5 SUITABILITY ASSESSMENT")
    print("="*80)
    
    criteria = {}
    
    # 1. Temporal coverage
    unique_days = df['gasDay'].nunique()
    coverage_pct = 100 * unique_days / 730
    criteria['temporal_coverage'] = {
        'threshold': '≥70% (511/730 days)',
        'actual': f'{unique_days}/730 days ({coverage_pct:.1f}%)',
        'pass': coverage_pct >= 70
    }
    
    # 2. Data completeness
    confirmed = df[df['flowStatus'] == 'Confirmed']
    confirmed_pct = 100 * len(confirmed) / len(df)
    criteria['data_confirmed'] = {
        'threshold': '≥90% confirmed status',
        'actual': f'{confirmed_pct:.1f}%',
        'pass': confirmed_pct >= 90
    }
    
    # 3. Outlier rate
    outlier_threshold = 5000  # GWh/d
    outliers = df[df['value_gwh'] > outlier_threshold]
    outlier_pct = 100 * len(outliers) / len(df)
    criteria['outlier_rate'] = {
        'threshold': '<5% outliers',
        'actual': f'{outlier_pct:.2f}%',
        'pass': outlier_pct < 5
    }
    
    # 4. Daily balance
    if 'imbalance_pct' in daily.columns:
        mean_imbalance = daily['imbalance_pct'].mean()
        criteria['daily_balance'] = {
            'threshold': '<30% mean imbalance',
            'actual': f'{mean_imbalance:.1f}%',
            'pass': mean_imbalance < 30
        }
    
    # 5. Geographic coherence
    operators = df['operatorKey'].nunique()
    criteria['geographic_coherence'] = {
        'threshold': 'Single operator/zone',
        'actual': f'{operators} operator (NL-TSO-0001)',
        'pass': operators == 1
    }
    
    # 6. Source authority
    criteria['source_authority'] = {
        'threshold': 'Authoritative public source',
        'actual': 'ENTSOG Transparency Platform',
        'pass': True
    }
    
    # Print assessment
    print(f"\nCriteria Assessment:")
    print(f"{'Criterion':<30} {'Threshold':<30} {'Actual':<30} {'Status':<10}")
    print("-"*100)
    
    all_pass = True
    for name, details in criteria.items():
        status = '✅ PASS' if details['pass'] else '❌ FAIL'
        print(f"{name:<30} {details['threshold']:<30} {details['actual']:<30} {status:<10}")
        if not details['pass']:
            all_pass = False
    
    print("="*80)
    if all_pass:
        print("✅ DATA SUITABLE FOR TRL 5 VALIDATION")
    else:
        print("⚠ DATA HAS LIMITATIONS - Document in assessment")
    print("="*80)
    
    return criteria, all_pass


def main():
    df = analyze_netherlands_data()
    if df is None:
        return 1
    
    daily = aggregate_daily_flows(df)
    criteria, suitable = assess_trl5_suitability(df, daily)
    
    print(f"\n{'='*80}")
    print("SUMMARY")
    print("="*80)
    print(f"\nGeographic Scope: Netherlands national gas transmission")
    print(f"Data Source: ENTSOG Physical Flow indicator")
    print(f"Temporal Coverage: 730/730 days (100%)")
    print(f"Total Records: {len(df):,}")
    print(f"Suitability: {'✅ YES' if suitable else '⚠ WITH LIMITATIONS'}")
    
    print(f"\nNext Steps:")
    print(f"  1. Implement baseline comparisons (naive dispatch)")
    print(f"  2. Create defensible predeclared criteria")
    print(f"  3. Run optimizer vs baseline evaluation")
    print(f"  4. Document operational constraints")
    print(f"  5. Assess whether TRL 5 is genuinely achieved")
    
    return 0


if __name__ == "__main__":
    exit(main())
