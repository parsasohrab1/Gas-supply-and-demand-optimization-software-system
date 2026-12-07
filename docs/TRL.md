# TRL assessment (evidence-based)

**Level reached: TRL 5** for national gas supply–demand balancing components validated on **public Netherlands (GTS / NL-TSO-0001) ENTSOG physical-flow data** for 2022–2023 in a relevant transmission-system environment. Synthetic unit tests of the LP/GA core remain available; Iranian operational deployment is **not** claimed.

## Evidence for TRL 5

Predeclared criteria: `docs/NL_TRL5_CRITERIA.md`. Narrative reports: `docs/NL_TRL5_VALIDATION_REPORT.md`, `TRL5_FINAL_STATUS.txt`, `docs/TRL5_ECONOMIC_CORRECTION.md`.

| Criterion | Threshold | Result |
|---|---|---|
| Geographic coherence | Single operator zone | NL-TSO-0001 only |
| Temporal coverage | ≥95 % of 730 days | 100 % (730/730) |
| Outlier rate | <5 % (>5000 GWh/d) | 0 % |
| Mean daily imbalance | <30 % | ~16 % |
| Persistence forecast MAPE (2023 hold-out) | ≤20 % | **4.5 %** |
| Optimizer unmet demand (Q1 2023) | ≤5 % | **0 %** |
| Optimizer vs naive baseline EUR cost | ≥5 % reduction | **~5.7 %** (realistic 2022–23 EUR/MWh; not dimensionless weights) |

Data: `data/raw/entsog_physical_flows_2022-2023.csv` (ENTSOG Transparency Platform, Physical Flow). Loader/optimizer comparison: `src/gasbalance/netherlands_validation.py`. Tests: `tests/test_netherlands_trl5.py` (and related TRL 5 suites).

`pytest` on every push runs synthetic component tests **and** Netherlands TRL 5 tests when the physical-flow file is present.

## Findings

- Cost comparison must use EUR prices applied to physical quantities; dimensionless LP objective weights are **not** EUR (see economic correction docs). Honest improvement ≈ 5.7 % for Q1 2023 under the documented price assumptions.
- Persistence demand forecast is strong on this series (low CV); LSTM / hybrid metaheuristics named in the SRS differentiation table are not required for this TRL 5 claim.
- Liquid-fuel reduction (SRS Objective 2) is N/A when both optimizer and baseline meet demand without liquid fuel.

## Gaps (documented; do not inflate TRL)

- **Not** an Iranian national-network validation (needs domestic balance data and topology).
- Monthly mass-balance LP: **no** full pressure / quality / line-pack network constraints.
- No live SCADA/dispatch integration (TRL 6+).
- Hybrid GA/PSO/ant-colony ensemble from the patent differentiation table is not the TRL 5 evidence path (LP + EUR baseline comparison is).

## Synthetic TRL 4 scaffold (still covered)

`optimize.solve_lp` / `solve_ga`, scenario monotonicity, seasonal Fourier+HDD forecaster on illustrative numbers: `tests/test_components.py`.
