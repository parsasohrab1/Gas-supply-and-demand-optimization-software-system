"""Balance optimisation on a synthetic monthly mass balance.

An exact linear programme (HiGHS) and a genetic algorithm share one objective.
"""

import numpy as np
from scipy.optimize import linprog

from gasbalance.problem import SECTORS


def solve_lp(problem):
    """Minimise weighted unmet demand, liquid fuel, and net import cost.

    Variables per month: production, injection, withdrawal, import, export,
    served demand for four sectors, liquid fuel, stock, and unmet non-power demand.
    """
    months = problem.months
    width = 12

    def index(month, kind):
        return month * width + kind

    cost = np.zeros(months * width)
    lower = np.zeros(months * width)
    upper = np.full(months * width, np.inf)
    equalities = []
    rhs = []
    for month in range(months):
        cost[index(month, 3)] = problem.w_import
        cost[index(month, 4)] = -problem.w_export
        cost[index(month, 9)] = problem.w_liquid / problem.liquid_factor
        cost[index(month, 11)] = problem.w_imbalance
        available = problem.prod_cap[month] * (1 - problem.turnaround[month])
        upper[index(month, 0)] = available
        upper[index(month, 1)] = problem.inject_cap
        upper[index(month, 2)] = problem.withdraw_cap
        upper[index(month, 3)] = problem.import_cap
        upper[index(month, 4)] = problem.export_cap[month]
        upper[index(month, 10)] = problem.storage_cap
        for sector_index, sector in enumerate(SECTORS):
            upper[index(month, 5 + sector_index)] = problem.demand[sector][month]

        balance = np.zeros(months * width)
        balance[index(month, 0)] = 1
        balance[index(month, 2)] = 1
        balance[index(month, 3)] = 1
        balance[index(month, 1)] = -1
        balance[index(month, 4)] = -1
        for sector_index in range(4):
            balance[index(month, 5 + sector_index)] = -1
        equalities.append(balance)
        rhs.append(0.0)

        power = np.zeros(months * width)
        power[index(month, 7)] = 1
        power[index(month, 9)] = problem.liquid_factor
        equalities.append(power)
        rhs.append(problem.demand["power"][month])

        unmet = np.zeros(months * width)
        for sector_index in (0, 1, 3):
            unmet[index(month, 5 + sector_index)] = 1
        unmet[index(month, 11)] = 1
        equalities.append(unmet)
        household = problem.demand["household"][month]
        industry = problem.demand["industry"][month]
        petrochem = problem.demand["petrochem"][month]
        rhs.append(household + industry + petrochem)

        stock = np.zeros(months * width)
        stock[index(month, 10)] = 1
        stock[index(month, 1)] = -1
        stock[index(month, 2)] = 1
        if month > 0:
            stock[index(month - 1, 10)] = -1
        equalities.append(stock)
        rhs.append(problem.storage_init if month == 0 else 0.0)

    result = linprog(
        cost,
        A_eq=np.array(equalities),
        b_eq=np.array(rhs),
        bounds=list(zip(lower, upper, strict=False)),
        method="highs",
    )
    if not result.success:
        raise RuntimeError(result.message)
    solution = result.x.reshape(months, width)
    return {
        "objective": float(result.fun),
        "production": solution[:, 0],
        "inject": solution[:, 1],
        "withdraw": solution[:, 2],
        "imports": solution[:, 3],
        "exports": solution[:, 4],
        "liquid": solution[:, 9],
        "unmet": solution[:, 11],
        "stock": solution[:, 10],
    }


def evaluate_plan(problem, inject, export):
    """Score injection and export schedules with a greedy dispatch."""
    stock = problem.storage_init
    objective = 0.0
    for month in range(problem.months):
        injection = min(inject[month], problem.inject_cap, problem.storage_cap - stock)
        exported = min(export[month], problem.export_cap[month])
        need = problem.total_demand()[month] + injection + exported
        capacity = problem.prod_cap[month] * (1 - problem.turnaround[month])
        produced = min(need, capacity)
        gap = need - produced
        withdrawn = min(gap, problem.withdraw_cap, stock)
        gap -= withdrawn
        imported = min(gap, problem.import_cap)
        gap -= imported
        stock = stock + injection - withdrawn
        liquid = min(gap, problem.demand["power"][month])
        other_short = gap - liquid
        objective += problem.w_import * imported
        objective -= problem.w_export * exported
        objective += problem.w_liquid / problem.liquid_factor * liquid
        objective += problem.w_imbalance * other_short
    return objective


def solve_ga(problem, pop=60, gens=150, seed=0):
    generator = np.random.default_rng(seed)
    months = problem.months
    ceiling = np.concatenate([np.full(months, problem.inject_cap), problem.export_cap])

    def score(genes):
        return evaluate_plan(problem, genes[:months], genes[months:])

    population = generator.uniform(0, 1, (pop, 2 * months)) * ceiling
    fitness = np.array([score(genes) for genes in population])
    for _ in range(gens):
        left, right = generator.integers(0, pop, (2, pop))
        first_parent = population[np.where(fitness[left] < fitness[right], left, right)]
        left, right = generator.integers(0, pop, (2, pop))
        second_parent = population[np.where(fitness[left] < fitness[right], left, right)]
        mask = generator.random((pop, 2 * months)) < 0.5
        children = np.where(mask, first_parent, second_parent)
        noise = generator.normal(0, 0.05, (pop, 2 * months)) * ceiling
        children = np.clip(children + noise, 0, ceiling)
        child_fitness = np.array([score(genes) for genes in children])
        combined = np.vstack([population, children])
        combined_fitness = np.concatenate([fitness, child_fitness])
        keep = np.argsort(combined_fitness)[:pop]
        population = combined[keep]
        fitness = combined_fitness[keep]
    best = population[int(np.argmin(fitness))]
    return {
        "objective": float(fitness.min()),
        "inject": best[:months],
        "export": best[months:],
    }
