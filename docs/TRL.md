# TRL assessment (evidence-based)

**Balance components: TRL 4 on synthetic data only.** That level is not raised by the public series below. There is no live dispatch trial and no national-grid backtest.

## Public series (offline measurement, not a TRL upgrade)

<!-- results:start -->
EIA U.S. Natural Gas Consumption by End Use, release 2026-10-30, 2001-01 through 2026-08 (308 months, four end-use series, MMcf).
Chronological split: train through 2016-04 (184 months), calibration 2016-05 through 2021-06 (62 months), test 2021-07 through 2026-08 (62 months).
Same-month-last-year point forecast, split-conformal absolute residual, nominal coverage 0.9000, horizon 12 months.
Pooled test points inside the interval: 236/248 (0.9516). Per series, coverage min 0.9355, median 0.9516, max 0.9677.
residential: 58/62 (0.9355), width 277380.0000 MMcf, MAE 41029.5000, mean test 377292.3710, width/mean 0.7352, lower bounds below zero 22.
commercial: 59/62 (0.9516), width 146442.0000 MMcf, MAE 21648.7581, mean test 280677.0806, width/mean 0.5217, lower bounds below zero 0.
industrial: 60/62 (0.9677), width 88502.0000 MMcf, MAE 13317.4839, mean test 713129.1129, width/mean 0.1241, lower bounds below zero 0.
electric_power: 59/62 (0.9516), width 283376.0000 MMcf, MAE 56310.3710, mean test 1079147.8226, width/mean 0.2626, lower bounds below zero 0.
Train-residual quantile on the same test months: 235/248 (0.9476), per series coverage min 0.9194, median 0.9355, max 1.0000.
Month-of-year mean fit on the training months only, same test months: 171/248 (0.6895), per series coverage min 0.3387, median 0.7581, max 0.9032.
<!-- results:end -->

The nominal 90 percent is the reference level of the interval. In the block above, the primary interval meets that reference on every series, while the month-of-year reference does not. The residential and commercial widths are a large share of the mean test level, and the residential interval has lower bounds below zero. This is not a deployment.

## Component scaffold

**Level reached: TRL 4 for the individual components, on SYNTHETIC data only.** TRL 5 is not claimed.

`pytest` (CI on every push) runs 6 tests:

| Component | Module | Validated against |
|---|---|---|
| Balance model as a linear programme (production with turnaround losses, storage, import/export, four sectors, liquid fuel in power plants) | `optimize.solve_lp` | conservation, capacity limits, unserved non-power demand under 5 % (SRS objective 1) |
| Scenarios (demand scale, export ceiling, extra turnaround) | `problem.scenario` | monotonic effects (more export room never worsens the optimum, more turnaround never lowers liquid-fuel use) |
| Genetic algorithm on the same objective (SRS FR-12) | `optimize.solve_ga` | never better than the exact LP, within 10 % (+50) of it on the test instance |
| Seasonal demand forecaster (Fourier + heating-degree days; baseline) | `forecast.py` | hold-out year MAPE under 10 % (SRS: accuracy above 90 %) |

## Not done (and why)
- All magnitudes are **illustrative synthetic numbers**, not the Iranian network. Results show the code is correct, not that it balances the real grid.
- **No network topology or pressure constraints** (FR-09 mentions line capacity, pressure, quality): the model is a monthly mass balance only.
- The **LSTM** forecaster (FR-13) is not implemented; a seasonal regression is the baseline. Uncertainty modelling (FR-10) and sensitivity analysis (FR-14) are not implemented beyond what-if scenarios.
- The hybrid GA/PSO/ant-colony algorithm named in the differentiation table is **not implemented** (single GA only), and runtime for the national annual plan (NFR-02) is not measured.

## Next steps toward TRL 5
1. National balance data (production, storage, sector demand, turnaround plan, export/import) for 2-3 past years under a data-sharing agreement.
2. Backtest: reproduce the realised annual balance and compare liquid-fuel use with the Excel-based plan.
3. Add network constraints and the daily forecast with weather data.
