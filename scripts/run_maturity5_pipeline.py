#!/usr/bin/env python3
"""
One-command maturity level 5 evaluation for GasBalance.

Loads committed ENTSOG Netherlands physical-flow data, runs held-out demand
forecast baselines, compares LP dispatch vs naive baseline on held-out quarters,
writes results/results.json and figures under results/figures/.

Usage (from repo root):
  python3 scripts/run_maturity5_pipeline.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from gasbalance.netherlands_validation import (  # noqa: E402
    aggregate_daily_netherlands,
    compare_optimizer_to_baseline,
    create_netherlands_problem,
    evaluate_demand_forecasts,
    load_netherlands_data,
)

DATA_FILE = ROOT / "data" / "raw" / "entsog_physical_flows_2022-2023.csv"
OUT_DIR = ROOT / "results"
FIG_DIR = OUT_DIR / "figures"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def bootstrap_mape_ci(actual: np.ndarray, predicted: np.ndarray, n_boot: int = 1000, seed: int = 0):
    rng = np.random.default_rng(seed)
    mask = actual > 0
    a = actual[mask]
    p = predicted[mask]
    if len(a) < 10:
        return None
    scores = []
    n = len(a)
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        scores.append(100 * np.mean(np.abs((a[idx] - p[idx]) / a[idx])))
    lo, hi = np.percentile(scores, [2.5, 97.5])
    return {"mape_pct": float(np.mean(scores)), "ci95": [float(lo), float(hi)], "n_boot": n_boot}


def run_optimizer_quarters(daily: pd.DataFrame) -> dict:
    quarters = {
        "2023Q1": ("2023-01-01", 3),
        "2023Q2": ("2023-04-01", 3),
        "2023Q3": ("2023-07-01", 3),
        "2023Q4": ("2023-10-01", 3),
    }
    out = {}
    for name, (start, months) in quarters.items():
        problem = create_netherlands_problem(daily, start_date=start, months=months)
        comparison = compare_optimizer_to_baseline(problem)
        out[name] = {
            "start_date": start,
            "months": months,
            "total_demand_gwh": float(problem.total_demand().sum()),
            "optimizer": comparison["optimizer"],
            "baseline": comparison["baseline"],
            "improvement": comparison["improvement"],
            "costs_note": comparison["costs_note"],
            "price_assumptions_eur_per_mwh": comparison["price_assumptions_eur_per_mwh"],
        }
    return out


def make_figures(daily: pd.DataFrame, forecasts: dict, quarters: dict) -> list[str]:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    paths = []

    # Fig 1: daily entry/exit
    fig, ax = plt.subplots(figsize=(10, 4.2))
    ax.plot(daily["date"], daily["exit_gwh"], label="Exit (demand proxy)", color="#0b3d5c", lw=1.0)
    ax.plot(daily["date"], daily["entry_gwh"], label="Entry", color="#c45c26", lw=1.0, alpha=0.85)
    ax.axvline(pd.Timestamp("2023-01-01"), color="#555", ls="--", lw=1, label="Hold-out start")
    ax.set_ylabel("GWh / day")
    ax.set_title("Netherlands ENTSOG physical flows (NL-TSO-0001), 2022–2023")
    ax.legend(loc="upper right", frameon=False)
    ax.grid(True, alpha=0.25)
    fig.tight_layout()
    p1 = FIG_DIR / "fig1_nl_physical_flows.png"
    fig.savefig(p1, dpi=160)
    plt.close(fig)
    paths.append(str(p1.relative_to(ROOT)))

    # Fig 2: forecast MAPE bars
    methods = ["persistence", "seasonal_month_mean", "year_over_year_doy"]
    mapes = [forecasts[m]["mape_pct"] for m in methods]
    labels = ["Persistence", "Seasonal month", "YoY day-of-year"]
    fig, ax = plt.subplots(figsize=(7.2, 4.0))
    bars = ax.bar(labels, mapes, color=["#0b3d5c", "#4a7c59", "#c45c26"])
    ax.set_ylabel("MAPE (%)")
    ax.set_title("Held-out 2023 demand forecast baselines (exit GWh/d)")
    for b, v in zip(bars, mapes):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.3, f"{v:.1f}%", ha="center", va="bottom", fontsize=9)
    ax.grid(True, axis="y", alpha=0.25)
    fig.tight_layout()
    p2 = FIG_DIR / "fig2_forecast_baselines.png"
    fig.savefig(p2, dpi=160)
    plt.close(fig)
    paths.append(str(p2.relative_to(ROOT)))

    # Fig 3: optimizer vs baseline net cost by quarter
    qnames = list(quarters.keys())
    opt_costs = [quarters[q]["optimizer"]["cost_eur"] / 1e9 for q in qnames]
    base_costs = [quarters[q]["baseline"]["cost_eur"] / 1e9 for q in qnames]
    x = np.arange(len(qnames))
    w = 0.36
    fig, ax = plt.subplots(figsize=(8.0, 4.2))
    ax.bar(x - w / 2, base_costs, w, label="Naive dispatch", color="#8a8a8a")
    ax.bar(x + w / 2, opt_costs, w, label="LP optimizer", color="#0b3d5c")
    ax.set_xticks(x)
    ax.set_xticklabels(qnames)
    ax.set_ylabel("Net cost (billion EUR, illustrative prices)")
    ax.set_title("Held-out 2023 quarters: LP vs naive dispatch")
    ax.legend(frameon=False)
    ax.grid(True, axis="y", alpha=0.25)
    fig.tight_layout()
    p3 = FIG_DIR / "fig3_optimizer_vs_baseline_cost.png"
    fig.savefig(p3, dpi=160)
    plt.close(fig)
    paths.append(str(p3.relative_to(ROOT)))

    # Fig 4: import displacement Q1
    q1 = quarters["2023Q1"]
    labels = ["Production", "Imports", "Exports"]
    opt_vals = [
        q1["optimizer"]["production_gwh"],
        q1["optimizer"]["import_gwh"],
        q1["optimizer"]["export_gwh"],
    ]
    base_vals = [
        q1["baseline"]["production_gwh"],
        q1["baseline"]["import_gwh"],
        q1["baseline"]["export_gwh"],
    ]
    x = np.arange(len(labels))
    fig, ax = plt.subplots(figsize=(7.5, 4.0))
    ax.bar(x - w / 2, base_vals, w, label="Naive", color="#8a8a8a")
    ax.bar(x + w / 2, opt_vals, w, label="LP", color="#0b3d5c")
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("GWh (Q1 2023)")
    ax.set_title("Q1 2023 physical schedule: LP reallocates production/imports/exports")
    ax.legend(frameon=False)
    ax.grid(True, axis="y", alpha=0.25)
    fig.tight_layout()
    p4 = FIG_DIR / "fig4_q1_schedule_comparison.png"
    fig.savefig(p4, dpi=160)
    plt.close(fig)
    paths.append(str(p4.relative_to(ROOT)))

    return paths


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    if not DATA_FILE.exists():
        raise FileNotFoundError(
            f"Missing {DATA_FILE}. Re-download with scripts/download_physical_flows.py"
        )

    checksum = sha256_file(DATA_FILE)
    raw = load_netherlands_data()
    daily = aggregate_daily_netherlands(raw)

    coverage_days = int(raw["gasDay"].nunique())
    forecasts = evaluate_demand_forecasts(daily, train_end_date="2023-01-01")

    # Bootstrap CI for persistence
    test = daily[daily["date"] >= pd.Timestamp("2023-01-01")].copy()
    actual_p = test["exit_gwh"].values[1:]
    pred_p = test["exit_gwh"].values[:-1]
    persistence_ci = bootstrap_mape_ci(actual_p, pred_p)

    quarters = run_optimizer_quarters(daily)
    figure_paths = make_figures(daily, forecasts, quarters)

    # Headline: mean cost reduction across 2023 quarters
    reductions = [quarters[q]["improvement"]["cost_reduction_pct"] for q in quarters]
    unmet = [quarters[q]["optimizer"]["unmet_pct"] for q in quarters]

    results = {
        "product": "gas-supply",
        "product_name": "Gas Supply & Demand Optimization System (GasBalance)",
        "maturity_level": 5,
        "maturity_claim": (
            "Validated prototype on real public ENTSOG Netherlands physical-flow data "
            "with chronological held-out forecast baselines and LP vs naive dispatch "
            "on 2023 quarters. Not national-dispatch deployment and not Iranian network control."
        ),
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "reproduce": "python3 scripts/run_maturity5_pipeline.py",
        "dataset": {
            "source": "ENTSOG Transparency Platform",
            "url": "https://transparency.entsog.eu/",
            "api": "https://transparency.entsog.eu/api/v1/operationalData",
            "file": str(DATA_FILE.relative_to(ROOT)),
            "indicator": "Physical Flow",
            "operator": "NL-TSO-0001 (Gasunie Transport Services)",
            "period": "2022-01-01 to 2023-12-31",
            "rows": int(len(raw)),
            "unique_gas_days": coverage_days,
            "coverage_pct_of_730": round(100 * coverage_days / 730, 2),
            "sha256": checksum,
            "downloaded_at": "2026-11-08",
            "license": "ENTSOG transparency data policy — public research use; confirm redistribution terms at source",
            "citation": "ENTSOG Transparency Platform, https://transparency.entsog.eu/, accessed 2026-11-08",
        },
        "forecast_held_out_2023": forecasts,
        "forecast_persistence_bootstrap_ci95": persistence_ci,
        "optimizer_held_out_2023_quarters": quarters,
        "headline_metrics": {
            "persistence_mape_pct_2023": forecasts["persistence"]["mape_pct"],
            "seasonal_mape_pct_2023": forecasts["seasonal_month_mean"]["mape_pct"],
            "yoy_mape_pct_2023": forecasts["year_over_year_doy"]["mape_pct"],
            "mean_cost_reduction_pct_2023_quarters": float(np.mean(reductions)),
            "min_cost_reduction_pct_2023_quarters": float(np.min(reductions)),
            "max_cost_reduction_pct_2023_quarters": float(np.max(reductions)),
            "q1_2023_cost_reduction_pct": quarters["2023Q1"]["improvement"]["cost_reduction_pct"],
            "q1_2023_optimizer_unmet_pct": quarters["2023Q1"]["optimizer"]["unmet_pct"],
            "max_optimizer_unmet_pct_2023_quarters": float(np.max(unmet)),
        },
        "baselines": {
            "forecast": ["persistence", "seasonal_month_mean", "year_over_year_doy"],
            "dispatch": ["naive_produce_then_import_no_storage_arbitrage"],
            "optimizer": ["scipy_linprog_highs_LP"],
        },
        "figures": figure_paths,
        "limits": [
            "Sector demand shares and storage capacities are engineering estimates, not Gasunie SCADA.",
            "EUR prices are illustrative 2022–2023 levels, not a reconstructed TTF bid stack.",
            "Physical-flow entry/exit is a transmission proxy, not end-use metered demand.",
            "No claim of Iranian national-gas deployment, closed-loop control, or operational TSO use.",
            "Liquid-fuel objective is inactive when gas supply can meet power-sector demand in the LP.",
        ],
    }

    out_json = OUT_DIR / "results.json"
    out_json.write_text(json.dumps(results, indent=2, default=float) + "\n", encoding="utf-8")
    print(json.dumps(results["headline_metrics"], indent=2))
    print(f"Wrote {out_json}")
    for fig in figure_paths:
        print(f"Wrote {fig}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
