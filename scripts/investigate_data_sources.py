#!/usr/bin/env python3
"""
Investigate coherent public operational gas data sources.

Goal: Find ONE well-defined geographic system with:
- Non-duplicated flows
- Authoritative source
- Good temporal coverage
- Clear documentation
"""

import requests
import pandas as pd
from datetime import datetime, timedelta

def check_entsog_single_zone():
    """
    Check ENTSOG for a single, well-defined balancing zone.
    
    Strategy: Get one country's VTP (Virtual Trading Point) or 
    a specific TSO's aggregated data rather than mixing all Europe.
    """
    print("="*80)
    print("OPTION 1: ENTSOG Single Balancing Zone")
    print("="*80)
    
    # Check what operators and point types exist
    base_url = "https://transparency.entsog.eu/api/v1"
    
    print("\nChecking ENTSOG operators...")
    
    # Get a sample to see structure
    params = {
        'from': '2023-01-01',
        'to': '2023-01-07',
        'indicator': 'Physical Flow',
        'limit': 100,
        'offset': 0
    }
    
    try:
        response = requests.get(f"{base_url}/operationalData", params=params, timeout=30)
        if response.status_code == 200:
            data = response.json()
            if 'operationalData' in data:
                df = pd.DataFrame(data['operationalData'])
                print(f"  Sample records: {len(df)}")
                print(f"  Operators: {df['operatorKey'].nunique()}")
                print(f"  Point types: {df['pointType'].unique()[:10]}")
                
                # Check for national VTPs or balancing zones
                print("\nPoint types distribution:")
                point_type_counts = df['pointType'].value_counts()
                for pt, count in point_type_counts.items():
                    print(f"    {pt}: {count}")
                
                return True
        else:
            print(f"  Failed: {response.status_code}")
            return False
    except Exception as e:
        print(f"  Error: {e}")
        return False


def check_uk_national_grid():
    """
    Check UK National Grid Gas - they publish operational data.
    Single country, single TSO, authoritative source.
    """
    print("\n" + "="*80)
    print("OPTION 2: UK National Grid Gas")
    print("="*80)
    
    print("\nUK National Grid publishes:")
    print("  - Daily gas demand data")
    print("  - LDZ (Local Distribution Zone) demand")
    print("  - Storage levels")
    print("  - Import/export flows")
    print("  Source: https://mip-prod-web.azurewebsites.net/")
    print("  Data Portal: https://data.nationalgas.com/")
    
    # Check if we can access their API
    url = "https://mip-prod-web.azurewebsites.net/api/v1/SystemData/DemandData"
    
    try:
        # Try to get recent data
        params = {
            'dateFrom': '2023-01-01',
            'dateTo': '2023-01-07'
        }
        response = requests.get(url, params=params, timeout=30)
        print(f"\n  API Status: {response.status_code}")
        
        if response.status_code == 200:
            data = response.json()
            print(f"  Records returned: {len(data) if isinstance(data, list) else 'N/A'}")
            if isinstance(data, list) and len(data) > 0:
                print(f"  Sample fields: {list(data[0].keys())[:10]}")
            return True
        else:
            print(f"  Response: {response.text[:200]}")
            return False
    except Exception as e:
        print(f"  Error accessing API: {e}")
        return False


def check_german_bundesnetzagentur():
    """
    Check German Federal Network Agency (Bundesnetzagentur).
    They oversee German gas market with good data quality.
    """
    print("\n" + "="*80)
    print("OPTION 3: German Bundesnetzagentur / Trading Hub Europe")
    print("="*80)
    
    print("\nGermany consolidated into Trading Hub Europe (THE):")
    print("  - Single virtual trading point for Germany")
    print("  - Replaced NCG and Gaspool")
    print("  - Publishes balancing data")
    print("  - Website: https://www.tradinghub.eu/")
    
    print("\n  Note: May require manual download, not clear API")
    print("  ENTSOG has German data under operator THE-TSO-0001")
    
    return None  # Requires further investigation


def check_eia_us_data():
    """
    Check US EIA (Energy Information Administration).
    Authoritative US government source.
    """
    print("\n" + "="*80)
    print("OPTION 4: US EIA Natural Gas Data")
    print("="*80)
    
    print("\nUS EIA publishes:")
    print("  - Daily/weekly natural gas storage")
    print("  - Production estimates")
    print("  - Consumption by sector")
    print("  - Import/export")
    print("  Source: https://www.eia.gov/naturalgas/")
    print("  API: https://www.eia.gov/opendata/")
    
    print("\n  Strengths:")
    print("    + Authoritative US government data")
    print("    + Free API (requires key)")
    print("    + Good documentation")
    print("    + National-level aggregation (no TSO duplication)")
    
    print("\n  Limitations:")
    print("    - Weekly not daily for some series")
    print("    - May not have detailed dispatch optimization data")
    
    return None  # Requires API key (free)


def main():
    print("INVESTIGATION: Coherent Public Operational Gas Data Sources")
    print("="*80)
    print("\nRequirements:")
    print("  1. Single well-defined geography")
    print("  2. Non-duplicated flows/units")
    print("  3. Authoritative source with metadata")
    print("  4. Good temporal coverage (>70%)")
    print("  5. No authentication/purchase required")
    print("  6. Reproducible download")
    
    print("\n" + "="*80)
    print("CANDIDATE SOURCES")
    print("="*80)
    
    # Check each option
    entsog_ok = check_entsog_single_zone()
    uk_ok = check_uk_national_grid()
    check_german_bundesnetzagentur()
    check_eia_us_data()
    
    print("\n" + "="*80)
    print("RECOMMENDATION")
    print("="*80)
    
    print("\nBest option: ENTSOG filtered to single balancing zone")
    print("\nStrategy:")
    print("  1. Query ENTSOG for a single country/operator")
    print("  2. Focus on 'Aggregated' pointType (avoids interconnection duplication)")
    print("  3. Use one consistent TSO (e.g., UK-TSO-0001, NL-TSO-0001)")
    print("  4. Get 2+ years of daily data")
    print("  5. Document geographic boundary clearly")
    
    print("\nExample query:")
    print("  Operator: UK-TSO-0001 (National Gas Transmission)")
    print("  Point type: Aggregated or LNG/Production/Storage")
    print("  Indicator: Physical Flow")
    print("  Period: 2022-2024")
    print("  Geography: Great Britain gas transmission system")
    
    print("\nAlternative if ENTSOG insufficient:")
    print("  Use UK National Grid direct API (if accessible)")
    print("  Or document data limitation as blocking issue")


if __name__ == "__main__":
    main()
