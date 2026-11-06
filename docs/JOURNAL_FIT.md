# Journal fitness — EIGN-2027

Call checked: First International Quadruple-Helix Meeting on Natural Gas (EIGN-2027), Tecnológico de Monterrey, Campus Santa Fe, Mexico City, 11–12 February 2027.

| Item | Record |
|---|---|
| Call page | https://easychair.org/cfp/eign-2027 |
| Conference page | https://www.encuentrodegasnatural.mx/ |
| Submission form | https://easychair.org/conferences/?conf=eign2027 |
| Checked | 6 November 2026, from the EasyChair call page |

| Item | What the call page says |
|---|---|
| Scope | Original contributions on natural gas in energy systems. Thematic lines include Natural Gas Systems and Energy Security, and within it natural gas and energy markets. |
| Abstract | English, 250 to 400 words, plus title, authors, affiliations, contact email, one thematic line, and at most five keywords. |
| Abstract deadline | 7 December 2026 |
| Acceptance notice | 28 December 2026 |
| Presentation file | 29 January 2027 |
| Meeting | 11–12 February 2027 |
| After the meeting | Selected presentations may be invited toward a journal special issue. An invitation is not acceptance by that journal. |

## Fit

Topic overlap is partial. A measured interval for public U.S. natural-gas end use sits in energy markets. The same call also asks for infrastructure, regulation, and regional cooperation in North America. This run is none of those. The balance calculation elsewhere in the repository is not part of the measurement, and this note does not describe it.

## Evidence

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

Read each series' width next to its mean test level. The nominal coverage is 0.90. A series below that level in the block is a miss, and a wide interval can cover the test without being a tight forecast.

## Decision

Do not submit. No file has been uploaded to the EIGN-2027 EasyChair site.

`results/results.json` closes the missing-result block. The primary interval in the measured block meets the nominal coverage on every series. That is not a tight forecast: the residential and commercial widths are a large share of the mean test level, the residential interval has lower bounds below zero, and the month-of-year reference is under the nominal coverage. An abstract that reported only a successful 90 percent coverage would not match the block.

Submission stays closed until a patent attorney confirms that the text to be sent discloses no claimed method. The draft in `article/abstract.md` is also shorter than the call's 250-word minimum. The abstract may state only the 12-month-ahead interval, its coverage, its width, and the two reference rows. It may not state that a national balance was optimized.
