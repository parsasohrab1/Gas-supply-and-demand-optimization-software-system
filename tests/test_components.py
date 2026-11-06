import numpy as np
import pytest

from gasbalance import forecast, optimize, problem


def test_lp_balances_and_respects_limits():
    instance = problem.synthetic(12, seed=1)
    result = optimize.solve_lp(instance)
    served = (
        result["production"]
        + result["withdraw"]
        + result["imports"]
        - result["inject"]
        - result["exports"]
    )
    assert np.all(served >= -1e-6)
    capacity = instance.prod_cap * (1 - instance.turnaround) + 1e-6
    assert np.all(result["production"] <= capacity)
    assert np.all(result["stock"] <= instance.storage_cap + 1e-6)
    other = sum(instance.demand[name].sum() for name in ("household", "industry", "petrochem"))
    assert result["unmet"].sum() / other < 0.05


def test_turnaround_increases_liquid_fuel_use():
    instance = problem.synthetic(12, seed=1)
    base = optimize.solve_lp(instance)["liquid"].sum()
    stressed = problem.scenario(instance, turnaround_extra=0.15)
    worse = optimize.solve_lp(stressed)["liquid"].sum()
    assert worse >= base


def test_higher_export_ceiling_never_worsens_objective():
    instance = problem.synthetic(12, seed=2)
    base = optimize.solve_lp(instance)["objective"]
    wider = optimize.solve_lp(problem.scenario(instance, export_cap_scale=2.0))
    assert wider["objective"] <= base + 1e-6


def test_ga_close_to_lp_optimum_and_no_better_than_it():
    instance = problem.synthetic(12, seed=3)
    linear = optimize.solve_lp(instance)["objective"]
    genetic = optimize.solve_ga(instance, pop=60, gens=120, seed=1)["objective"]
    assert genetic >= linear - 1e-6
    assert abs(genetic - linear) <= 0.10 * abs(linear) + 50


def test_forecast_mape_on_holdout_year():
    day, heating, demand = forecast.synthetic_daily(3, seed=0)
    train = 365 * 2
    weights = forecast.fit(day[:train], heating[:train], demand[:train])
    error = forecast.mape(demand[train:], forecast.predict(weights, day[train:], heating[train:]))
    assert error < 0.10


def test_scenario_scales_demand():
    instance = problem.synthetic(12)
    scaled = problem.scenario(instance, demand_scale=1.1)
    assert scaled.demand["power"][0] == pytest.approx(instance.demand["power"][0] * 1.1)
