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


def calculate_cost_eur(result: Dict, problem: Problem) -> Dict:
    """
    Calculate actual EUR cost from solution using realistic 2022-2023 prices.
    
    Problem uses dimensionless objective weights, not EUR costs.
    This function applies real costs for economic comparison.
    
    Costs based on 2022-2023 European gas market (post-Ukraine crisis):
    """
    # Realistic European gas costs (EUR/MWh)
    PRODUCTION_COST = 40.0  # Domestic gas production
    IMPORT_COST = 80.0      # TTF gas price 2022-2023 era
    EXPORT_REVENUE = 75.0   # Export market price
    STORAGE_COST = 2.0      # Storage facility operations
    LIQUID_FUEL_COST = 150.0  # Diesel/oil backup
    UNMET_PENALTY = 1000.0  # High penalty for supply failure
    
    # Extract quantities (GWh)
    production = result.get('production', np.zeros(problem.months))
    imports = result.get('import', np.zeros(problem.months))
    exports = result.get('export', np.zeros(problem.months))
    storage = result.get('storage', np.zeros(problem.months + 1))
    unmet = result.get('unmet', np.zeros(problem.months))
    
    # Storage operations (absolute changes)
    storage_ops = 0
    if len(storage) > 1:
        storage_ops = np.abs(np.diff(storage)).sum()
    
    # Liquid fuel (sum across sectors)
    liquid_total = 0
    if 'liquid_fuel' in result and isinstance(result['liquid_fuel'], dict):
        liquid_total = sum(lf.sum() for lf in result['liquid_fuel'].values())
    
    # Convert GWh to MWh (1 GWh = 1000 MWh) and apply costs
    cost_production = production.sum() * 1000 * PRODUCTION_COST
    cost_import = imports.sum() * 1000 * IMPORT_COST
    revenue_export = exports.sum() * 1000 * EXPORT_REVENUE
    cost_storage = storage_ops * 1000 * STORAGE_COST
    cost_liquid = liquid_total * 1000 * LIQUID_FUEL_COST
    cost_unmet = unmet.sum() * 1000 * UNMET_PENALTY
    
    total_cost_eur = (
        cost_production +
        cost_import -
        revenue_export +
        cost_storage +
        cost_liquid +
        cost_unmet
    )
    
    return {
        'total_cost_eur': total_cost_eur,
        'production_cost': cost_production,
        'import_cost': cost_import,
        'export_revenue': revenue_export,
        'storage_cost': cost_storage,
        'liquid_cost': cost_liquid,
        'unmet_cost': cost_unmet,
        'production_gwh': production.sum(),
        'import_gwh': imports.sum(),
        'export_gwh': exports.sum(),
        'unmet_gwh': unmet.sum()
    }


def compare_optimizer_to_baseline(problem: Problem) -> Dict:
    """
    Compare optimizer solution to naive baseline using real EUR costs.
    
    IMPORTANT: Problem uses objective weights (dimensionless), not EUR costs.
    This function applies realistic 2022-2023 gas prices for economic comparison.
    
    Returns metrics showing if optimizer provides value.
    """
    # Run optimizer
    optimizer_result = optimize.solve_lp(problem)
    
    # Run baseline
    baseline_result = naive_dispatch_baseline(problem)
    
    # Calculate total demand
    total_demand = problem.total_demand().sum()
    
    # Calculate EUR costs
    opt_costs = calculate_cost_eur(optimizer_result, problem)
    base_costs = calculate_cost_eur(baseline_result, problem)
    
    # Extract metrics
    opt_unmet = optimizer_result.get('unmet', np.zeros(problem.months)).sum()
    base_unmet = baseline_result['unmet'].sum()
    
    # Liquid fuel usage (sum across sectors)
    opt_liquid = sum(optimizer_result.get('liquid_fuel', {}).get(s, np.zeros(problem.months)).sum() 
                     for s in problem.demand.keys())
    base_liquid = sum(baseline_result['liquid_fuel'][s].sum() for s in baseline_result['liquid_fuel'])
    
    # Metrics
    comparison = {
        'optimizer': {
            'cost_eur': opt_costs['total_cost_eur'],  # Real EUR cost
            'objective': optimizer_result.get('obj', 0.0),  # Dimensionless weighted objective
            'unmet_demand': opt_unmet,
            'unmet_pct': 100 * opt_unmet / total_demand if total_demand > 0 else 0,
            'liquid_fuel': opt_liquid,
            'production_gwh': opt_costs['production_gwh'],
            'import_gwh': opt_costs['import_gwh'],
            'method': 'LP optimizer'
        },
        'baseline': {
            'cost_eur': base_costs['total_cost_eur'],  # Real EUR cost
            'objective': baseline_result['cost'],  # Dimensionless weighted objective
            'unmet_demand': base_unmet,
            'unmet_pct': 100 * base_unmet / total_demand if total_demand > 0 else 0,
            'liquid_fuel': base_liquid,
            'production_gwh': base_costs['production_gwh'],
            'import_gwh': base_costs['import_gwh'],
            'method': 'Naive dispatch'
        },
        'improvement': {},
        'costs_note': 'EUR costs calculated using 2022-2023 European gas prices (illustrative)'
    }
    
    # Calculate improvements using EUR costs
    if base_costs['total_cost_eur'] > 0:
        comparison['improvement']['cost_reduction_pct'] = 100 * (
            base_costs['total_cost_eur'] - opt_costs['total_cost_eur']
        ) / base_costs['total_cost_eur']
        comparison['improvement']['cost_savings_eur'] = base_costs['total_cost_eur'] - opt_costs['total_cost_eur']
    else:
        comparison['improvement']['cost_reduction_pct'] = 0.0
        comparison['improvement']['cost_savings_eur'] = 0.0
    
    if base_unmet > 0:
        comparison['improvement']['unmet_reduction_pct'] = 100 * (
            base_unmet - opt_unmet
        ) / base_unmet
    else:
        comparison['improvement']['unmet_reduction_pct'] = 0.0
    
    if base_liquid > 0:
        comparison['improvement']['liquid_fuel_reduction_pct'] = 100 * (
            base_liquid - opt_liquid
        ) / base_liquid
    else:
        comparison['improvement']['liquid_fuel_reduction_pct'] = 0.0
    
    return comparison


def calculate_forecast_baseline_netherlands(daily_df: pd.DataFrame, train_end_date: str) -> Tuple[np.ndarray, np.ndarray, float]:
    """
    Calculate forecast baseline MAPE for Netherlands data.
    
    Uses persistence forecast: predict tomorrow = today.
    """
    train_end = pd.to_datetime(train_end_date)
    
    train = daily_df[daily_df['date'] < train_end].copy()
    test = daily_df[daily_df['date'] >= train_end].copy()
    
    if len(test) < 30:
        raise ValueError(f"Insufficient test data after {train_end_date}")
    
    # Persistence forecast: tomorrow's demand = today's demand
    actual = test['exit_gwh'].values[1:]
    predicted = test['exit_gwh'].values[:-1]
    
    # Remove any zero actuals to avoid division issues
    mask = actual > 0
    actual_clean = actual[mask]
    predicted_clean = predicted[mask]
    
    # MAPE
    mape = 100 * np.mean(np.abs((actual_clean - predicted_clean) / actual_clean))
    
    return actual_clean, predicted_clean, mape
