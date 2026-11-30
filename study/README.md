# Three-zone day-ahead offtake study (open data)

Rebuilds the analysis behind the manuscript "Day-ahead forecasting of gas distribution offtake and the balancing margin it implies".

```bash
python study/run_offtake_study.py     # ENTSOG physical flow (exit) + NASA POWER temperature, 2022-2025 -> results/offtake/results.json
python study/make_figures.py          # results/offtake/figs/f1..f7.png
pytest tests/test_offtake_study.py --cov=gasbalance.offtake_study   # 14 tests on synthetic data, 99% line coverage
```

Points: NL `DIS-00201` (LDC L-gas), BE `DIS-00191` (distribution H-zone), IT `DIS-00005`. Data terms of ENTSOG and NASA POWER must be checked before redistributing the raw files (they are not committed).

## Reproduction status (run 2026-11-30)
- Table 1 (series statistics) and the previous-day / previous-week references reproduce the earlier manuscript exactly; ridge reproduces to within 0.1 GWh/day.
- The earlier random-forest and gradient-boosting errors (20.50, 10.59, 24.24 GWh/day for the random forest) were **not** reproduced: with the specification in the manuscript this code gives random forest 22.89, 12.04, 31.64 and gradient boosting 22.63, 11.88, 27.58, and gradient boosting is the best model in all three zones. The manuscript was revised to the rebuilt numbers.
