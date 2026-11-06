# Public series used for the measured interval

The measured result uses one frozen workbook from the U.S. Energy Information Administration.

| Item | Value |
|---|---|
| Table | U.S. Natural Gas Consumption by End Use |
| Page | https://www.eia.gov/dnav/ng/ng_cons_sum_dcu_nus_m.htm |
| File | https://www.eia.gov/dnav/ng/xls/NG_CONS_SUM_DCU_NUS_M.xls |
| Snapshot in this repository | `data/eia/NG_CONS_SUM_DCU_NUS_M.xls` |
| SHA-256 | `f63c9385c6e0b69785e9079b2dbdf3a197c12bab99dd62e6a18fb15b5b43291a` |
| Bytes | 80896 |
| EIA release date printed in the workbook | 2026-10-30 |
| License | U.S. government work, public domain |

Series kept, and only when all four are present in the same month:

| series id | EIA key | What the column measures |
|---|---|---|
| residential | N3010US2 | U.S. natural gas residential consumption |
| commercial | N3020US2 | deliveries to commercial consumers |
| industrial | N3035US2 | U.S. natural gas industrial consumption |
| electric_power | N3045US2 | deliveries to electric power consumers |

The workbook's commercial column title says vehicle fuel was included through 1996. Vehicle fuel is a separate series from 1997. Industrial consumption and deliveries to electric power are blank before 2001-01 in this release. The loader therefore starts at the first month in which all four selected series are filled, and it keeps every later month through the last row. On this snapshot that window is 2001-01 through 2026-08, with no gaps.

Values are monthly million cubic feet. The loader rejects a value that is not an integer. The workbook is not rewritten by the experiment. `results/results.json` is written only by `scripts/run_experiment.py`.
