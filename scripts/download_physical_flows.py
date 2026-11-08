#!/usr/bin/env python3
"""
Download ACTUAL physical flow data from ENTSOG (not capacity bookings).

The previous download got "Allocation" data. We need "Physical Flow" indicator.
"""
import requests
import pandas as pd
from datetime import datetime, timedelta
import time
from pathlib import Path

def download_physical_flows(start_date, end_date, output_file):
    """
    Download Physical Flow data from ENTSOG.
    
    Key parameters:
    - indicator=Physical Flow (NOT Allocation)
    - One specific operator for coherent zone
    - 2+ years of data
    """
    base_url = "https://transparency.entsog.eu/api/v1/operationalData"
    
    all_data = []
    
    # Try to get data for specific operators with physical flow
    operators_to_try = [
        'UK-TSO-0001',  # UK National Gas
        'NL-TSO-0001',  # Gasunie Transport Services (Netherlands)
        'DE-TSO-0001',  # Gascade
        None,  # Try all operators
    ]
    
    for operator in operators_to_try:
        print(f"\n{'='*80}")
        print(f"Trying operator: {operator if operator else 'ALL'}")
        print("="*80)
        
        # Start with a small test query
        test_params = {
            'from': '2023-01-01',
            'to': '2023-01-07',
            'indicator': 'Physical Flow',
            'limit': 100,
            'offset': 0
        }
        
        if operator:
            test_params['operatorKey'] = operator
        
        try:
            response = requests.get(base_url, params=test_params, timeout=30)
            print(f"Test query status: {response.status_code}")
            
            if response.status_code == 200:
                data = response.json()
                if 'operationalData' in data and len(data['operationalData']) > 0:
                    print(f"✓ Found {len(data['operationalData'])} Physical Flow records")
                    df_test = pd.DataFrame(data['operationalData'])
                    print(f"  Operators: {df_test['operatorKey'].unique()[:5]}")
                    print(f"  Point types: {df_test['pointType'].unique()[:5]}")
                    
                    # This operator has data, download full range
                    print(f"\nDownloading full date range...")
                    return download_full_range(operator, start_date, end_date, output_file)
                else:
                    print(f"✗ No Physical Flow data for this operator")
            else:
                print(f"✗ API returned {response.status_code}")
                if response.status_code == 404:
                    print(f"  Physical Flow indicator may not be available in API")
                    return False
        
        except Exception as e:
            print(f"✗ Error: {e}")
            continue
    
    print(f"\n{'='*80}")
    print("RESULT: Physical Flow data not accessible")
    print("="*80)
    print("\nThis is a DATA BLOCKER for TRL 5:")
    print("  - ENTSOG API does not provide Physical Flow indicator")
    print("  - Only capacity booking data available")
    print("  - Cannot validate dispatch optimization without actual flows")
    
    return False


def download_full_range(operator, start_date, end_date, output_file):
    """Download full date range for an operator."""
    base_url = "https://transparency.entsog.eu/api/v1/operationalData"
    
    all_data = []
    
    # Parse dates
    start = datetime.strptime(start_date, '%Y-%m-%d')
    end = datetime.strptime(end_date, '%Y-%m-%d')
    
    # Download in monthly chunks
    current = start
    while current <= end:
        # Get month range
        month_start = current
        next_month = current.replace(day=28) + timedelta(days=4)
        month_end = next_month.replace(day=1) - timedelta(days=1)
        
        if month_end > end:
            month_end = end
        
        chunk_start = month_start.strftime('%Y-%m-%d')
        chunk_end = month_end.strftime('%Y-%m-%d')
        
        print(f"\nDownloading {chunk_start} to {chunk_end}...")
        
        # Paginate through results
        offset = 0
        limit = 10000
        
        while True:
            params = {
                'from': chunk_start,
                'to': chunk_end,
                'indicator': 'Physical Flow',
                'operatorKey': operator,
                'limit': limit,
                'offset': offset
            }
            
            try:
                response = requests.get(base_url, params=params, timeout=30)
                
                if response.status_code == 200:
                    data = response.json()
                    
                    if 'operationalData' in data and len(data['operationalData']) > 0:
                        records = data['operationalData']
                        all_data.extend(records)
                        print(f"  Offset {offset}: got {len(records)} records")
                        
                        if len(records) < limit:
                            break  # Last page
                        
                        offset += limit
                    else:
                        break  # No more data
                else:
                    print(f"  Error: {response.status_code}")
                    break
            
            except Exception as e:
                print(f"  Error: {e}")
                break
            
            time.sleep(0.5)  # Rate limiting
        
        # Move to next month
        current = next_month.replace(day=1)
    
    if len(all_data) > 0:
        print(f"\n{'='*80}")
        print(f"Total records downloaded: {len(all_data)}")
        print("="*80)
        
        df = pd.DataFrame(all_data)
        df.to_csv(output_file, index=False)
        print(f"\nSaved to: {output_file}")
        
        # Summary
        df['gasDay'] = pd.to_datetime(df['periodFrom'], utc=True).dt.date
        print(f"\nSummary:")
        print(f"  Date range: {df['gasDay'].min()} to {df['gasDay'].max()}")
        print(f"  Unique days: {df['gasDay'].nunique()}")
        print(f"  Operators: {df['operatorKey'].unique()}")
        
        return True
    else:
        print(f"\n✗ No data downloaded")
        return False


def main():
    output_dir = Path("data/raw")
    output_dir.mkdir(parents=True, exist_ok=True)
    
    output_file = output_dir / "entsog_physical_flows_2022-2023.csv"
    
    print("ENTSOG Physical Flow Data Download")
    print("="*80)
    print("\nAttempting to download ACTUAL physical flow data")
    print("(Previous download got capacity bookings, not flows)")
    
    success = download_physical_flows(
        start_date='2022-01-01',
        end_date='2023-12-31',
        output_file=output_file
    )
    
    if not success:
        print("\n" + "="*80)
        print("DATA ACQUISITION FAILURE")
        print("="*80)
        print("\nBLOCKER: Cannot obtain physical flow data for TRL 5 validation")
        print("\nOptions:")
        print("  1. Accept TRL 4 status (lab validation only)")
        print("  2. Use synthetic representative data for methodology demonstration")
        print("  3. Acknowledge data limitation in TRL assessment")
        
        return 1
    
    return 0


if __name__ == "__main__":
    exit(main())
