"""Balance optimisation: exact LP (scipy HiGHS) and a genetic algorithm on the same objective."""
import numpy as np
from scipy.optimize import linprog

from .problem import SECTORS


def solve_lp(p):
    """Variables per month t: prod, inject, withdraw, import, export, served[4 sectors], liquid (power plants), stock.
    Objective: w_imbalance * unserved(non-power) + w_liquid * liquid + w_import * import - w_export * export.
    Power-plant demand not met by gas is met by liquid fuel (gas-equivalent / liquid_factor units)."""
    T = p.months; nv = 12
    ix = lambda t, k: t * nv + k           # k: 0 prod,1 inj,2 wd,3 imp,4 exp,5..8 served,9 liquid,10 stock,11 unmet_nonpower
    c = np.zeros(T * nv); lb = np.zeros(T * nv); ub = np.full(T * nv, np.inf)
    A_eq, b_eq = [], []
    for t in range(T):
        c[ix(t, 3)] = p.w_import; c[ix(t, 4)] = -p.w_export; c[ix(t, 9)] = p.w_liquid / p.liquid_factor; c[ix(t, 11)] = p.w_imbalance
        ub[ix(t, 0)] = p.prod_cap[t] * (1 - p.turnaround[t]); ub[ix(t, 1)] = p.inject_cap; ub[ix(t, 2)] = p.withdraw_cap
        ub[ix(t, 3)] = p.import_cap; ub[ix(t, 4)] = p.export_cap[t]; ub[ix(t, 10)] = p.storage_cap
        for j, s in enumerate(SECTORS):
            ub[ix(t, 5 + j)] = p.demand[s][t]
        row = np.zeros(T * nv)                                              # balance: prod + wd + imp = inj + exp + sum served
        row[ix(t, 0)] = 1; row[ix(t, 2)] = 1; row[ix(t, 3)] = 1; row[ix(t, 1)] = -1; row[ix(t, 4)] = -1
        for j in range(4): row[ix(t, 5 + j)] = -1
        A_eq.append(row); b_eq.append(0.0)
        row = np.zeros(T * nv)                                              # power: served + liquid*factor = demand
        row[ix(t, 7)] = 1; row[ix(t, 9)] = p.liquid_factor; A_eq.append(row); b_eq.append(p.demand["power"][t])
        row = np.zeros(T * nv)                                              # unmet non-power = demand - served
        for j in (0, 1, 3): row[ix(t, 5 + j)] = 1
        row[ix(t, 11)] = 1; A_eq.append(row); b_eq.append(p.demand["household"][t] + p.demand["industry"][t] + p.demand["petrochem"][t])
        row = np.zeros(T * nv)                                              # stock dynamics
        row[ix(t, 10)] = 1; row[ix(t, 1)] = -1; row[ix(t, 2)] = 1
        if t > 0: row[ix(t - 1, 10)] = -1
        A_eq.append(row); b_eq.append(p.storage_init if t == 0 else 0.0)
    r = linprog(c, A_eq=np.array(A_eq), b_eq=np.array(b_eq), bounds=list(zip(lb, ub)), method="highs")
    if not r.success:
        raise RuntimeError(r.message)
    x = r.x.reshape(T, nv)
    return dict(objective=float(r.fun), production=x[:, 0], inject=x[:, 1], withdraw=x[:, 2], imports=x[:, 3], exports=x[:, 4],
                liquid=x[:, 9], unmet=x[:, 11], stock=x[:, 10])


def evaluate_plan(p, inject, export):
    """Objective of a plan given injection and export schedules (genes); production is the cheapest feasible dispatch:
    produce what is needed, then withdraw from storage, then import, then use liquid fuel for power / leave other demand unmet."""
    T = p.months; stock = p.storage_init; obj = 0.0
    for t in range(T):
        inj = min(inject[t], p.inject_cap, p.storage_cap - stock)
        exp_ = min(export[t], p.export_cap[t])
        need = p.total_demand()[t] + inj + exp_
        prod = min(need, p.prod_cap[t] * (1 - p.turnaround[t])); gap = need - prod
        wd = min(gap, p.withdraw_cap, stock); gap -= wd
        imp = min(gap, p.import_cap); gap -= imp
        stock = stock + inj - wd
        liquid = min(gap, p.demand["power"][t])               # shortfall is first covered by liquid fuel in power plants
        other_short = gap - liquid                            # the rest is unserved demand of other consumers
        obj += p.w_import * imp - p.w_export * exp_ + p.w_liquid / p.liquid_factor * liquid + p.w_imbalance * other_short
    return obj


def solve_ga(p, pop=60, gens=150, seed=0):
    rng = np.random.default_rng(seed); T = p.months
    hi = np.r_[np.full(T, p.inject_cap), p.export_cap]
    P = rng.uniform(0, 1, (pop, 2 * T)) * hi
    fit = lambda g: evaluate_plan(p, g[:T], g[T:])
    f = np.array([fit(g) for g in P])
    for _ in range(gens):
        a, b = rng.integers(0, pop, (2, pop)); par1 = P[np.where(f[a] < f[b], a, b)]
        a, b = rng.integers(0, pop, (2, pop)); par2 = P[np.where(f[a] < f[b], a, b)]
        mask = rng.random((pop, 2 * T)) < 0.5
        child = np.where(mask, par1, par2) + rng.normal(0, 0.05, (pop, 2 * T)) * hi
        child = np.clip(child, 0, hi); fc = np.array([fit(g) for g in child])
        idx = np.argsort(np.r_[f, fc])[:pop]; allP = np.vstack([P, child]); allf = np.r_[f, fc]; P, f = allP[idx], allf[idx]
    best = P[np.argmin(f)]
    return dict(objective=float(f.min()), inject=best[:T], export=best[T:])
