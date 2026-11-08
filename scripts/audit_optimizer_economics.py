#!/usr/bin/env python3
"""
Independent audit of optimizer economics.

RED FLAGS TO INVESTIGATE:
1. Optimizer cost = 0, Baseline cost = 268,693 → suspicious
2. Exactly 100% improvement → too perfect
3. Zero cost could indicate:
   - Free resource loopholes
   - Infeasible solution returning zeros
   - Mismatched units/horizons
   - Missing cost accounting
   - Default zeros on failure
"""
import numpy as np
import pandas as pd
from pathlib import Path

from gasbalance.netherlands_validation import (
    load_netherlands_data,
    aggregate_daily_netherlands,
    create_netherlands_problem
)
from gasbalance import optimize


def inspect_problem_setup(problem):
    """Inspect Problem object for loopholes."""
    print("="*80)
    print("PROBLEM SETUP INSPECTION")
    print("="*80)
    
    print(f"\nTime horizon: {problem.months} months")
    print(f"\nProduction capacity: {problem.prod_cap}")
    print(f"Turnarounds: {problem.turnaround}")
    
    print(f"\nDemand by sector:")
    total_demand = problem.total_demand()
    for sector, demand in problem.demand.items():
        print(f"  {sector}: {demand.sum():.0f} GWh total ({demand.mean():.0f} GWh/month avg)")
    print(f"  TOTAL: {total_demand.sum():.0f} GWh")
    
    print(f"\nStorage:")
    print(f"  Capacity: {problem.storage_cap:.0f} GWh")
    print(f"  Initial: {problem.storage_init:.0f} GWh")
    print(f"  Injection rate: {problem.inject_cap:.0f} GWh/month")
    print(f"  Withdrawal rate: {problem.withdraw_cap:.0f} GWh/month")
    
    print(f"\nImport/Export:")
    print(f"  Import capacity: {problem.import_cap:.0f} GWh/month")
    print(f"  Export capacity: {problem.export_cap}")
    
    print(f"\nObjective weights (NOT costs):")
    print(f"  w_imbalance: {problem.w_imbalance}")
    print(f"  w_liquid: {problem.w_liquid}")
    print(f"  w_import: {problem.w_import}")
    print(f"  w_export: {problem.w_export}")
    
    print(f"\n⚠️  NOTE: Problem uses WEIGHTS, not EUR costs")
    print(f"    Objective is weighted sum, not actual EUR")


def inspect_optimizer_result(result, problem):
    """Inspect optimizer result for issues."""
    print("\n" + "="*80)
    print("OPTIMIZER RESULT INSPECTION")
    print("="*80)
    
    print(f"\nResult keys: {result.keys()}")
    
    # Check status
    if 'status' in result:
        print(f"\nSolver status: {result['status']}")
    
    # Check objective
    if 'obj' in result:
        print(f"Objective value: {result['obj']}")
    elif 'cost' in result:
        print(f"Cost value: {result['cost']}")
    
    # Check production
    if 'production' in result:
        prod = result['production']
        print(f"\nProduction: {prod}")
        print(f"  Sum: {prod.sum():.0f} GWh")
        print(f"  Mean: {prod.mean():.0f} GWh/month")
    
    # Check imports
    if 'import' in result:
        imp = result['import']
        print(f"\nImports: {imp}")
        print(f"  Sum: {imp.sum():.0f} GWh")
    
    # Check storage
    if 'storage' in result:
        stor = result['storage']
        print(f"\nStorage levels: {stor}")
        print(f"  Initial: {stor[0]:.0f} GWh")
        print(f"  Final: {stor[-1]:.0f} GWh")
        print(f"  Net change: {stor[-1] - stor[0]:.0f} GWh")
    
    # Check unmet demand
    if 'unmet' in result:
        unmet = result['unmet']
        print(f"\nUnmet demand: {unmet}")
        print(f"  Sum: {unmet.sum():.0f} GWh")
    
    # Check liquid fuel
    if 'liquid_fuel' in result:
        print(f"\nLiquid fuel: {result['liquid_fuel']}")
    
    # Mass balance check
    total_demand = problem.total_demand().sum()
    if 'production' in result and 'import' in result and 'unmet' in result:
        prod_total = result['production'].sum()
        import_total = result['import'].sum()
        unmet_total = result['unmet'].sum()
        storage_change = 0
        if 'storage' in result:
            storage_change = result['storage'][-1] - result['storage'][0]
        
        supply = prod_total + import_total - storage_change
        demand_met = total_demand - unmet_total
        
        print(f"\n⚠️  MASS BALANCE CHECK:")
        print(f"  Total demand: {total_demand:.0f} GWh")
        print(f"  Supply (prod + import - storage_change): {supply:.0f} GWh")
        print(f"  Demand met (demand - unmet): {demand_met:.0f} GWh")
        print(f"  Balance error: {abs(supply - demand_met):.0f} GWh")


def recompute_economics_with_real_costs(result, problem):
    """
    Recompute economics using realistic EUR costs.
    
    Problem uses weights, not costs. Need to apply actual prices.
    """
    print("\n" + "="*80)
    print("ECONOMIC RECOMPUTATION (EUR COSTS)")
    print("="*80)
    
    # Realistic European gas costs (2022-2023 era, post-Ukraine crisis)
    # These are ballpark values for illustration
    PRODUCTION_COST = 40.0  # EUR/MWh domestic production
    IMPORT_COST = 80.0      # EUR/MWh import (TTF gas price was 80-150 EUR/MWh in 2022)
    EXPORT_REVENUE = 75.0   # EUR/MWh export revenue
    STORAGE_COST = 2.0      # EUR/MWh storage operations
    LIQUID_FUEL_COST = 150.0  # EUR/MWh liquid fuel (diesel/oil)
    UNMET_PENALTY = 1000.0  # EUR/MWh penalty for unmet demand
    
    print(f"\nAssumed costs (EUR/MWh):")
    print(f"  Production: {PRODUCTION_COST}")
    print(f"  Import: {IMPORT_COST}")
    print(f"  Export revenue: {EXPORT_REVENUE}")
    print(f"  Storage ops: {STORAGE_COST}")
    print(f"  Liquid fuel: {LIQUID_FUEL_COST}")
    print(f"  Unmet penalty: {UNMET_PENALTY}")
    
    # Extract quantities
    production = result.get('production', np.zeros(problem.months))
    imports = result.get('import', np.zeros(problem.months))
    exports = result.get('export', np.zeros(problem.months))
    storage = result.get('storage', np.zeros(problem.months + 1))
    unmet = result.get('unmet', np.zeros(problem.months))
    
    # Storage operations (absolute injection + withdrawal)
    storage_ops = 0
    if len(storage) > 1:
        storage_ops = np.abs(np.diff(storage)).sum()
    
    # Liquid fuel
    liquid_total = 0
    if 'liquid_fuel' in result and isinstance(result['liquid_fuel'], dict):
        liquid_total = sum(lf.sum() for lf in result['liquid_fuel'].values())
    
    # Calculate costs (convert GWh to MWh: 1 GWh = 1000 MWh)
    cost_production = production.sum() * 1000 * PRODUCTION_COST
    cost_import = imports.sum() * 1000 * IMPORT_COST
    revenue_export = exports.sum() * 1000 * EXPORT_REVENUE
    cost_storage = storage_ops * 1000 * STORAGE_COST
    cost_liquid = liquid_total * 1000 * LIQUID_FUEL_COST
    cost_unmet = unmet.sum() * 1000 * UNMET_PENALTY
    
    total_cost = (
        cost_production +
        cost_import -
        revenue_export +
        cost_storage +
        cost_liquid +
        cost_unmet
    )
    
    print(f"\n💶 ECONOMIC BREAKDOWN:")
    print(f"  Production cost:     {cost_production:>15,.0f} EUR")
    print(f"  Import cost:         {cost_import:>15,.0f} EUR")
    print(f"  Export revenue:      {-revenue_export:>15,.0f} EUR")
    print(f"  Storage ops cost:    {cost_storage:>15,.0f} EUR")
    print(f"  Liquid fuel cost:    {cost_liquid:>15,.0f} EUR")
    print(f"  Unmet penalty:       {cost_unmet:>15,.0f} EUR")
    print(f"  " + "-"*40)
    print(f"  TOTAL COST:          {total_cost:>15,.0f} EUR")
    
    return {
        'production_cost': cost_production,
        'import_cost': cost_import,
        'export_revenue': revenue_export,
        'storage_cost': cost_storage,
        'liquid_cost': cost_liquid,
        'unmet_cost': cost_unmet,
        'total_cost': total_cost,
        'production_gwh': production.sum(),
        'import_gwh': imports.sum(),
        'export_gwh': exports.sum(),
        'unmet_gwh': unmet.sum()
    }


def compare_with_baseline(problem):
    """Compare optimizer vs. baseline with real economic accounting."""
    print("\n" + "="*80)
    print("OPTIMIZER VS BASELINE COMPARISON (REAL EUR)")
    print("="*80)
    
    # Run optimizer
    print("\nRunning optimizer...")
    opt_result = optimize.solve_lp(problem)
    
    # Run naive baseline
    print("Running naive baseline...")
    from gasbalance.netherlands_validation import naive_dispatch_baseline
    base_result = naive_dispatch_baseline(problem)
    
    # Recompute both with real costs
    print("\n" + "="*80)
    print("OPTIMIZER ECONOMICS")
    print("="*80)
    opt_econ = recompute_economics_with_real_costs(opt_result, problem)
    
    print("\n" + "="*80)
    print("BASELINE ECONOMICS")
    print("="*80)
    base_econ = recompute_economics_with_real_costs(base_result, problem)
    
    # Comparison
    print("\n" + "="*80)
    print("ECONOMIC COMPARISON")
    print("="*80)
    
    cost_diff = base_econ['total_cost'] - opt_econ['total_cost']
    if base_econ['total_cost'] > 0:
        pct_improvement = 100 * cost_diff / base_econ['total_cost']
    else:
        pct_improvement = 0
    
    print(f"\nCosts (EUR):")
    print(f"  Optimizer:  {opt_econ['total_cost']:>15,.0f}")
    print(f"  Baseline:   {base_econ['total_cost']:>15,.0f}")
    print(f"  Difference: {cost_diff:>15,.0f}")
    print(f"  Improvement: {pct_improvement:>14.1f}%")
    
    print(f"\nPhysical quantities (GWh):")
    print(f"  Optimizer - Production: {opt_econ['production_gwh']:>10,.0f}, Import: {opt_econ['import_gwh']:>10,.0f}, Unmet: {opt_econ['unmet_gwh']:>10,.0f}")
    print(f"  Baseline  - Production: {base_econ['production_gwh']:>10,.0f}, Import: {base_econ['import_gwh']:>10,.0f}, Unmet: {base_econ['unmet_gwh']:>10,.0f}")
    
    # Check for red flags
    print(f"\n⚠️  RED FLAG CHECKS:")
    
    if opt_econ['total_cost'] == 0:
        print(f"  ❌ OPTIMIZER COST IS ZERO - INVESTIGATE!")
    
    if base_econ['total_cost'] == 0:
        print(f"  ❌ BASELINE COST IS ZERO - INVESTIGATE!")
    
    if opt_econ['production_gwh'] == 0 and opt_econ['import_gwh'] == 0:
        print(f"  ❌ OPTIMIZER HAS NO PRODUCTION OR IMPORTS - IMPOSSIBLE!")
    
    if abs(pct_improvement - 100.0) < 0.01:
        print(f"  ⚠️  Exactly 100% improvement - suspiciously perfect")
    
    if opt_econ['total_cost'] < 0:
        print(f"  ❌ NEGATIVE OPTIMIZER COST - FREE MONEY LOOPHOLE!")
    
    return opt_econ, base_econ


def main():
    print("INDEPENDENT AUDIT: OPTIMIZER ECONOMICS")
    print("="*80)
    print("\nRED FLAGS TO INVESTIGATE:")
    print("1. Optimizer cost = 0 vs. baseline cost = 268,693")
    print("2. Exactly 100% cost improvement")
    print("3. Possible issues:")
    print("   - Free resource loopholes")
    print("   - Infeasible solution returning zeros")
    print("   - Mismatched units or horizons")
    print("   - Missing cost accounting")
    print("   - Default zeros on solver failure")
    
    # Load data
    df = load_netherlands_data()
    daily_df = aggregate_daily_netherlands(df)
    
    # Create problem for Q1 2023
    print(f"\n{'='*80}")
    print("CREATING TEST PROBLEM (Q1 2023)")
    print("="*80)
    
    problem = create_netherlands_problem(
        daily_df,
        start_date='2023-01-01',
        months=3
    )
    
    # Inspect setup
    inspect_problem_setup(problem)
    
    # Run and compare
    opt_econ, base_econ = compare_with_baseline(problem)
    
    # Final assessment
    print("\n" + "="*80)
    print("AUDIT CONCLUSION")
    print("="*80)
    
    if opt_econ['total_cost'] == 0 or base_econ['total_cost'] == 0:
        print("\n❌ CRITICAL ISSUE: Zero cost detected")
        print("   This invalidates the 100% improvement claim.")
        print("   TRL 5 claim is NOT SUPPORTED by current evidence.")
    elif opt_econ['production_gwh'] == 0 and opt_econ['import_gwh'] == 0:
        print("\n❌ CRITICAL ISSUE: Optimizer has no supply")
        print("   Solution is either infeasible or returning defaults.")
        print("   TRL 5 claim is NOT SUPPORTED.")
    elif opt_econ['unmet_gwh'] > 0.05 * problem.total_demand().sum():
        print("\n❌ CRITICAL ISSUE: >5% unmet demand")
        print("   Fails SRS Objective 1 requirement.")
        print("   TRL 5 claim is NOT SUPPORTED.")
    else:
        actual_improvement = 100 * (base_econ['total_cost'] - opt_econ['total_cost']) / base_econ['total_cost']
        print(f"\n✓ Costs are non-zero and reasonable")
        print(f"  Actual improvement: {actual_improvement:.1f}%")
        
        if actual_improvement < 5.0:
            print(f"  ⚠️  Improvement <5% threshold")
            print(f"     May not justify complexity")


if __name__ == "__main__":
    main()
