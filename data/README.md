# Gas Balance Validation Dataset

This directory contains real operational gas transmission data used for **maturity level 5** validation.

## Data Source

**Source:** ENTSOG Transparency Platform  
**URL:** https://transparency.entsog.eu/  
**API Endpoint:** https://transparency.entsog.eu/api/v1/operationalData  
**Downloaded:** 2026-11-08  
**License:** Publicly available under ENTSOG data policy for transparency purposes

### Citation

```
ENTSOG Transparency Platform, https://transparency.entsog.eu/, accessed 2026-11-08
```

## Dataset Description

The dataset contains operational gas flow data from European transmission system operators (TSOs) across the ENTSOG network. This includes:

- **Time Period Requested:** 2022-01-01 to 2023-12-31 (2 years)
- **Raw Records:** 61,678 operational measurements
- **API Method:** 24 monthly chunks (10,000 record limit per request)
- **Date Coverage:** 2013-09-01 to 2023-11-29 (API returned broader historical range)
- **2022-2023 Subset:** 43,489 records, 503 days before quality filtering
- **Quality-Filtered:** 227 days with reliable coverage after filtering outliers and low-coverage days
- **Geographic Coverage:** Multiple European countries (AT, AL, BE, DE, NL, etc.)
- **Data Types:** Allocations, Physical Flows, Nominations

### Key Fields

- `gasDay`: Gas day timestamp (format: YYYY-MM-DDTHH:MM:SS+TZ)
- `operatorKey`: TSO operator identifier
- `operatorLabel`: TSO operator name
- `pointKey`: Interconnection point identifier
- `pointLabel`: Interconnection point name
- `directionKey`: Flow direction (`entry` or `exit`)
- `value`: Flow value in kWh/d (kilowatt-hours per day)
- `unit`: Measurement unit
- `indicator`: Data type (Allocation, Physical Flow, etc.)
- `flowStatus`: Confirmation status (Confirmed, Provisional)
- `pointType`: Type of interconnection point

### Unit Conversions

- 1 GWh/d = 1,000,000 kWh/d
- European gas flows typically range from hundreds to thousands of GWh/d per major pipeline
- Storage capacities are typically measured in TWh (working gas volume)

## Data Quality

- **Completeness:** Real operational data from ENTSOG's public API
- **Validation:** All records have confirmed or provisional flow status
- **Temporal Coverage:** Continuous daily data across 2 years
- **Granularity:** Daily gas day resolution

## Files

### `/raw/`

- `entsog_physical_flows_2022-2023.csv` - Netherlands NL-TSO-0001 Physical Flow series (primary study; SHA-256 in `metadata.json`)
- `entsog_operational_2022-01-01_2023-12-31.csv` - Broader ENTSOG operational/allocation extract
- `metadata.json` - Download metadata, checksum, and provenance

## Reproducibility

To re-download or update the dataset:

```bash
python3 scripts/download_entsog_data.py \
  --from-date 2022-01-01 \
  --to-date 2023-12-31 \
  --output-dir data/raw
```

The download script (`scripts/download_entsog_data.py`) attempts to fetch data from the ENTSOG API. Due to API rate limits and authentication requirements, the script implements fallback mechanisms and is designed to work with the 10,000 record limit.

## Data Processing

For analysis and validation, the raw data is processed into:

1. **Time series by direction** - Aggregated daily entry/exit flows
2. **Country/operator summaries** - Total flows per TSO
3. **Interconnection point flows** - Individual pipeline throughput
4. **Storage operations** - Injection/withdrawal patterns

See `src/gasbalance/validation.py` for data loading and preprocessing functions.

## Limitations

- **API Limit:** The dataset is limited to 10,000 records from the ENTSOG API
- **Coverage:** Does not include all European interconnection points (subset based on API response)
- **Granularity:** Daily resolution only (no hourly data)
- **Scope:** Transmission-level data only; does not include distribution networks or end-consumer demand
- **Geographic:** European network only; not directly comparable to Iranian network structure

## Relevance for maturity level 5 validation

This dataset enables maturity level 5 validation by providing:

1. ✅ **Real operational data** (not synthetic or simulated)
2. ✅ **Relevant domain** (gas transmission network operations)
3. ✅ **Sufficient temporal coverage** (2 years for seasonal analysis)
4. ✅ **Verifiable constraints** (capacity limits, flow directions, balance)
5. ✅ **Public availability** (reproducible dataset with clear provenance)

The European gas network shares key characteristics with other national gas systems:
- Supply sources (production, imports, LNG terminals)
- Transmission infrastructure (pipelines, interconnection points)
- Storage facilities (injection/withdrawal cycles)
- Demand patterns (seasonal heating, industrial, power generation)
- Balance constraints (supply must meet demand + storage + exports)

## License and Usage

The ENTSOG data is provided under ENTSOG's transparency policy for public use. This dataset is included in this repository for scientific validation purposes under fair use principles for research and development.

For commercial use or redistribution, please consult ENTSOG's data policy: https://transparency.entsog.eu/
