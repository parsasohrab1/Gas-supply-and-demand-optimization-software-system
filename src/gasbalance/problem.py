"""Problem data and a SYNTHETIC generator (illustrative magnitudes in million cubic metres per day, mcm/d - not Iranian network data)."""
from dataclasses import dataclass, field, replace

import numpy as np

SECTORS = ("household", "industry", "power", "petrochem")


@dataclass(frozen=True)
class Problem:
    months: int
    prod_cap: np.ndarray                 # (T,) production capacity
    turnaround: np.ndarray               # (T,) fraction of production capacity lost to refinery/line turnarounds
    demand: dict = field(default_factory=dict)        # sector -> (T,) demand
    import_cap: float = 0.0
    export_cap: np.ndarray = None        # (T,) export ceiling
    storage_cap: float = 0.0             # working gas capacity (mcm/d x 30 days basis: expressed in mcm/d-equivalent per month)
    inject_cap: float = 0.0
    withdraw_cap: float = 0.0
    storage_init: float = 0.0
    liquid_factor: float = 1.0           # gas-equivalent replaced by 1 unit of liquid fuel in power plants
    w_imbalance: float = 100.0           # weights of the combined objective
    w_liquid: float = 10.0
    w_import: float = 1.0
    w_export: float = 0.8                # revenue per unit exported (negative cost)

    def total_demand(self):
        return sum(self.demand.values())


def synthetic(months=12, seed=0, tight=1.0):
    rng = np.random.default_rng(seed)
    m = np.arange(months)
    winter = 0.5 * (1 + np.cos(2 * np.pi * (m - 0) / 12))                      # 1 in winter (month 0), 0 in summer
    dem = {"household": 150 + 330 * winter, "industry": 120 + 20 * winter + rng.normal(0, 2, months),
           "power": 110 + 90 * (1 - winter) + 40 * winter, "petrochem": np.full(months, 60.0)}
    dem = {k: v * tight for k, v in dem.items()}
    ta = np.zeros(months); ta[[4, 9][: max(0, min(2, months - 4))] if months > 9 else []] = 0.08                  # spring and autumn turnarounds
    return Problem(months=months, prod_cap=np.full(months, 820.0), turnaround=ta, demand=dem, import_cap=40.0,
                   export_cap=np.full(months, 25.0), storage_cap=900.0, inject_cap=60.0, withdraw_cap=90.0, storage_init=300.0)


def scenario(p, *, demand_scale=1.0, export_cap_scale=1.0, turnaround_extra=0.0):
    """Policy/what-if scenario: scale demand, change the export ceiling, add turnaround losses."""
    return replace(p, demand={k: v * demand_scale for k, v in p.demand.items()}, export_cap=p.export_cap * export_cap_scale,
                   turnaround=np.clip(p.turnaround + turnaround_extra, 0, 1))
