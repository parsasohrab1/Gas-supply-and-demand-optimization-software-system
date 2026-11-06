# Abstract draft

**Title:** A 12-month-ahead interval for U.S. natural-gas end use

**Target:** EIGN-2027, https://easychair.org/cfp/eign-2027 — not submitted. See `docs/JOURNAL_FIT.md`.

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

The point forecast repeats the same calendar month from the previous year. The interval is inductive split-conformal regression with one absolute residual per end-use series (Lei et al., JASA 2018; Vovk, Gammerman and Shafer, 2005). The primary rows in the block meet the nominal coverage. The residential and commercial widths are a large share of the mean test level, the residential interval has lower bounds below zero, and the month-of-year reference is under the nominal coverage. The draft is not a dispatch study and has not been uploaded. It is shorter than the call's 250-word minimum on purpose.

**Keywords:** natural gas demand; prediction interval; split conformal; EIA
