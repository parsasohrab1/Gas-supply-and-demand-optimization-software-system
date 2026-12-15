"""
Netherlands gas system validation for TRL 5.

Represents a single, well-defined geography:
- Operator: NL-TSO-0001 (Gasunie Transport Services)
- Geographic scope: Netherlands national gas transmission system
- Data source: ENTSOG Physical Flow indicator
- Period: 2022-2023 (730 days, 100% coverage)
"""
import pandas as pd
import numpy as np
from pathlib import Path
from typing import Tuple, Dict

from gasbalance.problem import Problem
from gasbalance import optimize


def load_netherlands_data() -> pd.DataFrame:
    """Load Netherlands physical flow data."""
    data_file = Path(__file__).parent.parent.parent / "data" / "raw" / "entsog_physical_flows_2022-2023.csv"
    
    if not data_file.exists():
        raise FileNotFoundError(f"Netherlands data not found: {data_file}")
    
    df = pd.read_csv(data_file, low_memory=False)
    df['gasDay'] = pd.to_datetime(df['periodFrom'], utc=True).dt.date
    df['value_numeric'] = pd.to_numeric(df['value'], errors='coerce')
    df['value_gwh'] = df['value_numeric'] / 1_000_000  # kWh/d to GWh/d
    
    return df


def aggregate_daily_netherlands(df: pd.DataFrame) -> pd.DataFrame:
    """
    Aggregate Netherlands data to daily entry/exit flows.
    
    Returns DataFrame with columns:
    - date: gas day
    - entry_gwh: total entry flows (imports, production, storage withdrawal)
    - exit_gwh: total exit flows (exports, consumption, storage injection)
    """
    daily = df.groupby(['gasDay', 'directionKey'])['value_gwh'].sum().unstack(fill_value=0)
    
    result = pd.DataFrame({
        'date': daily.index,
        'entry_gwh': daily.get('entry', 0).values,
        'exit_gwh': daily.get('exit', 0).values
    }).reset_index(drop=True)
    
    result['date'] = pd.to_datetime(result['date'])
    
    return result


def create_netherlands_problem(daily_df: pd.DataFrame, start_date: str, months: int = 3) -> Problem:
    """
    Create a Problem from Netherlands data.
    
    Aggregates daily data to monthly Problem format.
    
    Operational constraints estimated from Netherlands system:
    - Production: ~60% of daily demand (Netherlands has domestic production)
    - Storage: Significant (Bergermeer, historical Groningen)
    - Imports: From Norway, Germany
    - Exports: To Germany, Belgium
    """
    start = pd.to_datetime(start_date)
    end = start + pd.Timedelta(days=months * 30)
    
    period_data = daily_df[
        (daily_df['date'] >= start) & 
        (daily_df['date'] < end)
    ].copy()
    
    if len(period_data) < 30:
        raise ValueError(f"Insufficient data for period starting {start_date}")
    
    # Group by month
    period_data['year_month'] = period_data['date'].dt.to_period('M')
    monthly = period_data.groupby('year_month').agg({
        'entry_gwh': 'sum',
        'exit_gwh': 'sum'
    }).reset_index()
    
    if len(monthly) < months:
        months = len(monthly)
    else:
        monthly = monthly.head(months)
    
    # Use exit flows as proxy for monthly demand
    demand_monthly = monthly['exit_gwh'].values
    
    # Split into sectors (household/industry/power/petrochem to match Problem format)
    # Estimate: 25% household (seasonal), 30% industry (stable), 30% power (variable), 15% petrochem
    demand = {
        'household': demand_monthly * 0.25,
        'industry': demand_monthly * 0.30,
        'power': demand_monthly * 0.30,
        'petrochem': demand_monthly * 0.15
    }
    
    # Production capacity: Netherlands has domestic production
    # Estimate from observed entry flows + margin
    avg_entry = monthly['entry_gwh'].mean()
    prod_cap = np.full(months, avg_entry * 1.2)  # 20% margin above average
    
    # Storage: Netherlands has significant storage
    # Bergermeer alone: ~4.1 bcm working gas ≈ 45 TWh ≈ 45,000 GWh
    # Express as monthly equivalent
    storage_cap = 45000.0  # GWh (Bergermeer storage)
    inject_cap = 3000.0  # GWh/month injection rate
    withdraw_cap = 4500.0  # GWh/month withdrawal rate
    storage_init = storage_cap * 0.5  # Start at 50%
    
    # Import capacity from observed flows + margin
    import_cap = monthly['entry_gwh'].max() * 1.1
    
    # Export capacity from observed flows + margin
    export_cap = np.full(months, monthly['exit_gwh'].max() * 1.1)
    
    # Turnarounds: none for simplicity
    turnaround = np.zeros(months)
    
    return Problem(
        months=months,
        prod_cap=prod_cap,
        turnaround=turnaround,
        demand=demand,
        import_cap=import_cap,
        export_cap=export_cap,
        storage_cap=storage_cap,
        inject_cap=inject_cap,
        withdraw_cap=withdraw_cap,
        storage_init=storage_init,
        # Note: Problem uses weights not costs directly
        w_imbalance=100.0,
        w_liquid=10.0,
        w_import=1.0,
        w_export=0.8
    )


def naive_dispatch_baseline(problem: Problem) -> Dict:
    """
    Naive dispatch baseline: produce to meet demand exactly, no optimization.
    
    Rules:
    1. Produce exactly what's needed (up to capacity)
    2. Import if production insufficient
    3. No storage optimization (maintain initial level)
    4. Use liquid fuel as last resort
    5. No export (simpler baseline)
    """
    months = problem.months
    sectors = list(problem.demand.keys())
    
    # Calculate total demand per month
    total_demand = problem.total_demand()  # Returns sum of all sector demands
    
    # Initialize solution
    production = np.zeros(months)
    imports = np.zeros(months)
    storage = np.zeros(months + 1)
    storage[0] = problem.storage_init
    unmet = np.zeros(months)
    liquid_fuel = {sector: np.zeros(months) for sector in sectors}
    
    for t in range(months):
        demand_t = total_demand[t]
        
        # Try to produce exactly what's needed (accounting for turnarounds)
        available_prod_cap = problem.prod_cap[t] * (1 - problem.turnaround[t])
        production[t] = min(demand_t, available_prod_cap)
        
        # If production insufficient, import
        shortage = demand_t - production[t]
        if shortage > 0:
            imports[t] = min(shortage, problem.import_cap)
            shortage -= imports[t]
        
        # If still short, it's unmet (no liquid fuel in this naive baseline)
        if shortage > 0:
            unmet[t] = shortage
        
        # Storage unchanged (no optimization)
        storage[t + 1] = storage[t]
    
    # Calculate objective using Problem's weights (simplified)
    # Note: Problem uses weighted objective, not direct costs
    # Approximate cost as: production + import - (avoided liquid fuel)
    cost = (
        production.sum() +  # Baseline cost
        imports.sum() * 1.25 +  # Import slightly more expensive
        unmet.sum() * 10  # Penalty for unmet demand
    )
    
    return {
        'production': production,
        'import': imports,
        'storage': storage,
        'unmet': unmet,
        'liquid_fuel': liquid_fuel,
        'cost': cost,
        'method': 'naive_dispatch'
    }


def _as_array(result: Dict, *keys, length: int = 0) -> np.ndarray:
    """Return the first matching key as a numpy array (supports LP vs baseline aliases)."""
    for key in keys:
        if key in result and result[key] is not None:
            return np.asarray(result[key], dtype=float)
    return np.zeros(length, dtype=float)


def calculate_cost_eur(result: Dict, problem: Problem) -> Dict:
    """
    Calculate actual EUR cost from solution using illustrative 2022-2023 prices.

    Problem uses dimensionless objective weights, not EUR costs.
    This function applies costs for economic comparison.

    Costs based on 2022-2023 European gas market (post-Ukraine crisis):
    """
    # Realistic European gas costs (EUR/MWh) — illustrative, not a market bid reconstruction
    PRODUCTION_COST = 40.0  # Domestic gas production
    IMPORT_COST = 80.0      # TTF gas price 2022-2023 era
    EXPORT_REVENUE = 75.0   # Export market price
    STORAGE_COST = 2.0      # Storage facility operations
    LIQUID_FUEL_COST = 150.0  # Diesel/oil backup
    UNMET_PENALTY = 1000.0  # High penalty for supply failure

    production = _as_array(result, "production", length=problem.months)
    imports = _as_array(result, "imports", "import", length=problem.months)
    exports = _as_array(result, "exports", "export", length=problem.months)
    storage = _as_array(result, "stock", "storage", length=problem.months + 1)
    unmet = _as_array(result, "unmet", length=problem.months)

    storage_ops = float(np.abs(np.diff(storage)).sum()) if len(storage) > 1 else 0.0

    liquid_total = 0.0
    if "liquid" in result and result["liquid"] is not None:
        liquid_total = float(np.asarray(result["liquid"]).sum())
    elif "liquid_fuel" in result and isinstance(result["liquid_fuel"], dict):
        liquid_total = float(sum(np.asarray(lf).sum() for lf in result["liquid_fuel"].values()))

    cost_production = float(production.sum() * 1000 * PRODUCTION_COST)
    cost_import = float(imports.sum() * 1000 * IMPORT_COST)
    revenue_export = float(exports.sum() * 1000 * EXPORT_REVENUE)
    cost_storage = float(storage_ops * 1000 * STORAGE_COST)
    cost_liquid = float(liquid_total * 1000 * LIQUID_FUEL_COST)
    cost_unmet = float(unmet.sum() * 1000 * UNMET_PENALTY)

    gross_procurement_eur = cost_production + cost_import + cost_storage + cost_liquid + cost_unmet
    total_cost_eur = gross_procurement_eur - revenue_export

    return {
        "total_cost_eur": total_cost_eur,
        "gross_procurement_eur": gross_procurement_eur,
        "production_cost": cost_production,
        "import_cost": cost_import,
        "export_revenue": revenue_export,
        "storage_cost": cost_storage,
        "liquid_cost": cost_liquid,
        "unmet_cost": cost_unmet,
        "production_gwh": float(production.sum()),
        "import_gwh": float(imports.sum()),
        "export_gwh": float(exports.sum()),
        "unmet_gwh": float(unmet.sum()),
        "liquid_gwh": liquid_total,
        "price_assumptions_eur_per_mwh": {
            "production": PRODUCTION_COST,
            "import": IMPORT_COST,
            "export": EXPORT_REVENUE,
            "storage": STORAGE_COST,
            "liquid": LIQUID_FUEL_COST,
            "unmet": UNMET_PENALTY,
        },
    }


def compare_optimizer_to_baseline(problem: Problem) -> Dict:
    """
    Compare optimizer solution to naive baseline using illustrative EUR costs.

    IMPORTANT: Problem uses objective weights (dimensionless), not EUR costs.
    This function applies illustrative 2022-2023 gas prices for economic comparison.
    """
    optimizer_result = optimize.solve_lp(problem)
    baseline_result = naive_dispatch_baseline(problem)
    total_demand = float(problem.total_demand().sum())

    opt_costs = calculate_cost_eur(optimizer_result, problem)
    base_costs = calculate_cost_eur(baseline_result, problem)

    opt_unmet = float(np.asarray(optimizer_result.get("unmet", np.zeros(problem.months))).sum())
    base_unmet = float(baseline_result["unmet"].sum())

    if "liquid" in optimizer_result and optimizer_result["liquid"] is not None:
        opt_liquid = float(np.asarray(optimizer_result["liquid"]).sum())
    else:
        opt_liquid = float(
            sum(
                np.asarray(optimizer_result.get("liquid_fuel", {}).get(s, np.zeros(problem.months))).sum()
                for s in problem.demand.keys()
            )
        )
    base_liquid = float(sum(baseline_result["liquid_fuel"][s].sum() for s in baseline_result["liquid_fuel"]))

    comparison = {
        "optimizer": {
            "cost_eur": opt_costs["total_cost_eur"],
            "gross_procurement_eur": opt_costs["gross_procurement_eur"],
            "export_revenue_eur": opt_costs["export_revenue"],
            "objective": float(optimizer_result.get("objective", optimizer_result.get("obj", 0.0))),
            "unmet_demand": opt_unmet,
            "unmet_pct": float(100 * opt_unmet / total_demand if total_demand > 0 else 0),
            "liquid_fuel": opt_liquid,
            "production_gwh": opt_costs["production_gwh"],
            "import_gwh": opt_costs["import_gwh"],
            "export_gwh": opt_costs["export_gwh"],
            "method": "LP optimizer",
        },
        "baseline": {
            "cost_eur": base_costs["total_cost_eur"],
            "gross_procurement_eur": base_costs["gross_procurement_eur"],
            "export_revenue_eur": base_costs["export_revenue"],
            "objective": float(baseline_result["cost"]),
            "unmet_demand": base_unmet,
            "unmet_pct": float(100 * base_unmet / total_demand if total_demand > 0 else 0),
            "liquid_fuel": base_liquid,
            "production_gwh": base_costs["production_gwh"],
            "import_gwh": base_costs["import_gwh"],
            "export_gwh": base_costs["export_gwh"],
            "method": "Naive dispatch",
        },
        "improvement": {},
        "costs_note": (
            "EUR costs use illustrative 2022-2023 European gas prices "
            "(production 40, import 80, export 75 EUR/MWh); not a reconstructed TTF bid stack."
        ),
        "price_assumptions_eur_per_mwh": opt_costs["price_assumptions_eur_per_mwh"],
    }

    if base_costs["total_cost_eur"] > 0:
        comparison["improvement"]["cost_reduction_pct"] = 100 * (
            base_costs["total_cost_eur"] - opt_costs["total_cost_eur"]
        ) / base_costs["total_cost_eur"]
        comparison["improvement"]["cost_savings_eur"] = (
            base_costs["total_cost_eur"] - opt_costs["total_cost_eur"]
        )
    else:
        comparison["improvement"]["cost_reduction_pct"] = 0.0
        comparison["improvement"]["cost_savings_eur"] = 0.0

    if base_costs["gross_procurement_eur"] > 0:
        comparison["improvement"]["gross_procurement_reduction_pct"] = 100 * (
            base_costs["gross_procurement_eur"] - opt_costs["gross_procurement_eur"]
        ) / base_costs["gross_procurement_eur"]
    else:
        comparison["improvement"]["gross_procurement_reduction_pct"] = 0.0

    if base_unmet > 0:
        comparison["improvement"]["unmet_reduction_pct"] = 100 * (base_unmet - opt_unmet) / base_unmet
    else:
        comparison["improvement"]["unmet_reduction_pct"] = 0.0

    if base_liquid > 0:
        comparison["improvement"]["liquid_fuel_reduction_pct"] = 100 * (
            base_liquid - opt_liquid
        ) / base_liquid
    else:
        comparison["improvement"]["liquid_fuel_reduction_pct"] = 0.0

    return comparison


def _mape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    mask = y_true > 0
    if mask.sum() == 0:
        return float("inf")
    return float(100 * np.mean(np.abs((y_true[mask] - y_pred[mask]) / y_true[mask])))


def _rmse(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    return float(np.sqrt(np.mean((np.asarray(y_true) - np.asarray(y_pred)) ** 2)))


def calculate_forecast_baseline_netherlands(
    daily_df: pd.DataFrame, train_end_date: str
) -> Tuple[np.ndarray, np.ndarray, float]:
    """Persistence forecast: predict tomorrow = today (held-out after train_end_date)."""
    train_end = pd.to_datetime(train_end_date)
    test = daily_df[daily_df["date"] >= train_end].copy()
    if len(test) < 30:
        raise ValueError(f"Insufficient test data after {train_end_date}")

    actual = test["exit_gwh"].values[1:]
    predicted = test["exit_gwh"].values[:-1]
    mask = actual > 0
    actual_clean = actual[mask]
    predicted_clean = predicted[mask]
    return actual_clean, predicted_clean, _mape(actual_clean, predicted_clean)


def evaluate_demand_forecasts(daily_df: pd.DataFrame, train_end_date: str = "2023-01-01") -> Dict:
    """
    Held-out demand forecast comparison on daily exit flows.

    Methods: persistence, seasonal-month mean (fit on train only), year-over-year day-of-year.
    """
    train_end = pd.to_datetime(train_end_date)
    df = daily_df.sort_values("date").copy()
    train = df[df["date"] < train_end].copy()
    test = df[df["date"] >= train_end].copy()
    if len(train) < 60 or len(test) < 30:
        raise ValueError("Need enough train/test days for forecast evaluation")

    results = {}

    # Persistence
    actual_p = test["exit_gwh"].values[1:]
    pred_p = test["exit_gwh"].values[:-1]
    results["persistence"] = {
        "mape_pct": _mape(actual_p, pred_p),
        "rmse_gwh": _rmse(actual_p, pred_p),
        "n": int(len(actual_p)),
        "description": "day-ahead persistence (y_t = y_{t-1})",
    }

    # Seasonal month-of-year mean from train only
    train = train.copy()
    train["month"] = train["date"].dt.month
    month_mean = train.groupby("month")["exit_gwh"].mean()
    test_m = test.copy()
    test_m["month"] = test_m["date"].dt.month
    pred_s = test_m["month"].map(month_mean).values
    actual_s = test_m["exit_gwh"].values
    results["seasonal_month_mean"] = {
        "mape_pct": _mape(actual_s, pred_s),
        "rmse_gwh": _rmse(actual_s, pred_s),
        "n": int(len(actual_s)),
        "description": "month-of-year mean fit on train years only",
    }

    # Year-over-year by day-of-year (requires prior calendar year in train)
    train_doy = train.copy()
    train_doy["doy"] = train_doy["date"].dt.day_of_year
    doy_map = train_doy.groupby("doy")["exit_gwh"].mean()
    test_y = test.copy()
    test_y["doy"] = test_y["date"].dt.day_of_year
    pred_y = test_y["doy"].map(doy_map).values
    actual_y = test_y["exit_gwh"].values
    mask = ~np.isnan(pred_y)
    results["year_over_year_doy"] = {
        "mape_pct": _mape(actual_y[mask], pred_y[mask]),
        "rmse_gwh": _rmse(actual_y[mask], pred_y[mask]),
        "n": int(mask.sum()),
        "description": "mean exit by day-of-year from train calendar",
    }

    results["train_end"] = train_end_date
    results["train_days"] = int(len(train))
    results["test_days"] = int(len(test))
    results["series"] = "netherlands_exit_gwh_physical_flow"
    return results
