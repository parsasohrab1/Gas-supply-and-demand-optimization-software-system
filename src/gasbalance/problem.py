"""Problem data and a synthetic generator.

Magnitudes are illustrative, in million cubic metres per day. They are not
Iranian network data.
"""

from dataclasses import dataclass, field, replace

import numpy as np

SECTORS = ("household", "industry", "power", "petrochem")


@dataclass(frozen=True)
class Problem:
    months: int
    prod_cap: np.ndarray
    turnaround: np.ndarray
    demand: dict = field(default_factory=dict)
    import_cap: float = 0.0
    export_cap: np.ndarray | None = None
    storage_cap: float = 0.0
    inject_cap: float = 0.0
    withdraw_cap: float = 0.0
    storage_init: float = 0.0
    liquid_factor: float = 1.0
    w_imbalance: float = 100.0
    w_liquid: float = 10.0
    w_import: float = 1.0
    w_export: float = 0.8

    def total_demand(self):
        return sum(self.demand.values())


def synthetic(months=12, seed=0, tight=1.0):
    generator = np.random.default_rng(seed)
    month = np.arange(months)
    winter = 0.5 * (1 + np.cos(2 * np.pi * month / 12))
    demand = {
        "household": 150 + 330 * winter,
        "industry": 120 + 20 * winter + generator.normal(0, 2, months),
        "power": 110 + 90 * (1 - winter) + 40 * winter,
        "petrochem": np.full(months, 60.0),
    }
    demand = {key: values * tight for key, values in demand.items()}
    turnaround = np.zeros(months)
    if months > 9:
        count = max(0, min(2, months - 4))
        turnaround[np.array([4, 9][:count])] = 0.08
    return Problem(
        months=months,
        prod_cap=np.full(months, 820.0),
        turnaround=turnaround,
        demand=demand,
        import_cap=40.0,
        export_cap=np.full(months, 25.0),
        storage_cap=900.0,
        inject_cap=60.0,
        withdraw_cap=90.0,
        storage_init=300.0,
    )


def scenario(problem, *, demand_scale=1.0, export_cap_scale=1.0, turnaround_extra=0.0):
    """Scale demand, change the export ceiling, or add turnaround losses."""
    return replace(
        problem,
        demand={key: values * demand_scale for key, values in problem.demand.items()},
        export_cap=problem.export_cap * export_cap_scale,
        turnaround=np.clip(problem.turnaround + turnaround_extra, 0, 1),
    )
