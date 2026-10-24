import numpy as np
import pytest

from gasbalance import forecast, optimize, problem


def test_lp_balances_and_respects_limits():
    p = problem.synthetic(12, seed=1)
    r = optimize.solve_lp(p)
    served_plus = r["production"] + r["withdraw"] + r["imports"] - r["inject"] - r["exports"]
    assert np.all(served_plus >= -1e-6)
    assert np.all(r["production"] <= p.prod_cap * (1 - p.turnaround) + 1e-6) and np.all(r["stock"] <= p.storage_cap + 1e-6)
    unmet_share = r["unmet"].sum() / sum(p.demand[s].sum() for s in ("household", "industry", "petrochem"))
    assert unmet_share < 0.05                                              # SRS objective 1: imbalance under 5 %


def test_turnaround_increases_liquid_fuel_use():
    p = problem.synthetic(12, seed=1)
    base = optimize.solve_lp(p)["liquid"].sum()
    worse = optimize.solve_lp(problem.scenario(p, turnaround_extra=0.15))["liquid"].sum()
    assert worse >= base


def test_higher_export_ceiling_never_worsens_objective():
    p = problem.synthetic(12, seed=2)
    assert optimize.solve_lp(problem.scenario(p, export_cap_scale=2.0))["objective"] <= optimize.solve_lp(p)["objective"] + 1e-6


def test_ga_close_to_lp_optimum_and_no_better_than_it():
    p = problem.synthetic(12, seed=3)
    lp = optimize.solve_lp(p)["objective"]; ga = optimize.solve_ga(p, pop=60, gens=120, seed=1)["objective"]
    assert ga >= lp - 1e-6                                                 # an exact LP optimum cannot be beaten
    assert abs(ga - lp) <= 0.10 * abs(lp) + 50                             # the GA's plan is near-optimal on this instance


def test_forecast_mape_on_holdout_year():
    d, hdd, y = forecast.synthetic_daily(3, seed=0); n = 365 * 2
    w = forecast.fit(d[:n], hdd[:n], y[:n])
    assert forecast.mape(y[n:], forecast.predict(w, d[n:], hdd[n:])) < 0.10      # SRS: accuracy above 90 %


def test_scenario_scales_demand():
    p = problem.synthetic(12); s = problem.scenario(p, demand_scale=1.1)
    assert s.demand["power"][0] == pytest.approx(p.demand["power"][0] * 1.1)
