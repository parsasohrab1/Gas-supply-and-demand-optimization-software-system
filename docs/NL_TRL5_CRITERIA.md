# Predeclared TRL 5 Criteria: Netherlands Gas System Validation

**Geographic Scope:** Netherlands national gas transmission system  
**Operator:** NL-TSO-0001 (Gasunie Transport Services - GTS)  
**Data Source:** ENTSOG Transparency Platform, Physical Flow indicator  
**Period:** 2022-2023 (2 years)  
**Established:** 2026-11-08  
**Status:** PREDECLARED - Do not modify after seeing validation results

---

## 1. Geographic and Operational Scope

### 1.1 System Definition

**Geographic Boundary:**
- Netherlands national gas transmission network operated by Gasunie Transport Services (GTS)
- Includes: cross-border interconnections, storage facilities, LNG terminals, production points, distribution off-take
- Single coherent balancing zone with unified operational responsibility

**Operational Context:**
- Netherlands is a major European gas hub
- Historically significant domestic production (Groningen field, now declining)
- Major import/export flows (Norway, Germany, Belgium, UK)
- Significant storage capacity (Bergermeer, historical Groningen capacity)
- Well-instrumented system with good data reporting

**Relevance to Iranian Context (SRS):**
- Both are national-level gas transmission systems
- Both have domestic production + imports
- Both have storage facilities
- Both face optimization between production, imports, and liquid fuel
- Scale differences documented (Netherlands ~2,500 GWh/d vs Iran larger)

**Domain Suitability:**
- ✅ Single coherent geography
- ✅ Well-defined operational boundaries
- ✅ Authoritative data source
- ✅ Comparable system characteristics (production, storage, import, export)
- ⚠ Scale difference acceptable for algorithm validation (TRL 5 scope)

---

## 2. Data Quality Criteria

### 2.1 Temporal Coverage

| Criterion | Threshold | Justification |
|-----------|-----------|---------------|
| **Total period** | ≥2 full years | Cover multiple seasonal cycles |
| **Continuous coverage** | ≥95% of days | Netherlands data: 730/730 days (100%) |
| **Maximum gap** | ≤7 consecutive days | Avoid seasonal bias |

**Decision Rule:** If coverage <95%, data is inadequate.

### 2.2 Data Quality

| Criterion | Threshold | Justification |
|-----------|-----------|---------------|
| **Outlier rate** | <5% of records | Physical plausibility check |
| **Outlier definition** | >5,000 GWh/d | 2x typical Netherlands daily flow |
| **Missing values** | <10% | Completeness requirement |
| **Unit consistency** | 100% same units | All kWh/d from ENTSOG |

**Outlier Justification:**
- Netherlands typical daily flow: ~2,500 GWh/d
- Maximum observed: ~4,500 GWh/d
- Threshold of 5,000 GWh/d = 2x typical, provides safety margin
- Based on domain knowledge, not data inspection

### 2.3 Daily Balance

| Criterion | Threshold | Justification |
|-----------|-----------|---------------|
| **Mean imbalance** | <30% | Operational systems maintain tighter balance |
| **Imbalance >50%** | <5% of days | Allows for measurement/reporting lags |

**Imbalance Definition:**
```
imbalance_pct = 100 * |entry - exit| / exit
```

**Context:**
- Operational gas networks: typically <5% imbalance
- Data reporting lags: can introduce 10-20% apparent imbalance
- 30% threshold accommodates data quality while ensuring usable data

---

## 3. Forecast Performance Criteria

### 3.1 Baseline Method

**Method:** Persistence forecast
- Predict tomorrow's demand = today's demand
- Simplest possible baseline
- Appropriate for day-ahead gas demand

**Rationale:**
- If persistence fails, more complex methods unlikely to succeed
- Tests if data has exploitable patterns
- Standard baseline in forecasting literature

### 3.2 Performance Threshold

| Metric | Threshold | Justification |
|--------|-----------|---------------|
| **MAPE** | ≤20% | Netherlands gas demand is relatively stable |
| **R²** | ≥0.7 | Strong linear relationship required |

**Context:**
- National gas demand: typically 5-15% MAPE for day-ahead
- Netherlands has stable industrial/residential demand
- 20% MAPE threshold allows for weather/operational variability
- More lenient than 10% (too strict for public data) but requires reasonable predictability

**Decision Rule:**
- If MAPE >20%, data too noisy for optimization validation
- Optimizer requires forecasts as input; poor forecasts = poor optimizer results
- Cannot claim optimization validates if forecast quality insufficient

---

## 4. Optimizer Performance Criteria

### 4.1 Baseline Comparison (REQUIRED)

**Baseline Method:** Naive dispatch
- Produce to meet demand exactly (up to capacity)
- Import if production insufficient
- No storage optimization
- No temporal optimization

**Rationale:**
- Represents "do nothing" operational strategy
- Must demonstrate optimizer provides value vs. simple rule
- Standard practice in optimization validation

### 4.2 Performance Thresholds

| Metric | Threshold | Baseline Comparison | Justification |
|--------|-----------|---------------------|---------------|
| **Unmet demand** | ≤5% | Better than baseline | SRS Objective 1 requirement |
| **Liquid fuel use** | ≤90% of baseline | 10% reduction | SRS Objective 2 requirement |
| **Total cost** | ≤95% of baseline | 5% improvement | Demonstrate economic value |
| **Feasibility** | 100% | Always find solution | Reliability requirement |

**Absolute Constraints (Must Meet):**
1. Unmet demand ≤5% of total demand (SRS hard requirement)
2. All capacity constraints satisfied
3. Mass balance maintained
4. Storage bounds respected

**Relative Constraints (vs. Baseline):**
1. Cost reduction ≥5% (or explain why not)
2. Liquid fuel reduction ≥10% (SRS objective)
3. Same or better unmet demand

**Decision Rule:**
- Must meet ALL absolute constraints
- Must beat baseline on at least 2 of 3 relative metrics
- If optimizer doesn't beat baseline, it doesn't provide value → TRL 5 not achieved

---

## 5. Operational Constraints

### 5.1 Constraint Derivation

**Problem:** Full operational constraints not available from public data.

**Solution:** Estimate from observed data with conservative margins.

| Parameter | Estimation Method | Conservative Margin |
|-----------|-------------------|---------------------|
| **Production capacity** | 1.2x max observed entry flow | 20% above peak |
| **Storage capacity** | 14 days average demand | Historical Netherlands storage |
| **Import capacity** | 1.1x max observed import | 10% above peak |
| **Export capacity** | 1.1x max observed export | 10% above peak |

**Documentation:**
- All constraints estimated (not observed operational limits)
- Conservative margins ensure feasible problems
- Actual system may have different limits
- This is acceptable for TRL 5 (component validation in relevant data)
- TRL 6+ would require actual operational constraints

**Justification:**
- TRL 5 = "validated in relevant environment"
- "Relevant" does not mean "actual operational" (that's TRL 6)
- Estimated constraints from domain knowledge acceptable
- Must document assumptions and limitations

---

## 6. Test Protocol

### 6.1 Train/Test Split

**Split Method:** Chronological
- Training: 2022 (365 days)
- Test: 2023 (365 days)
- No temporal overlap

**Rationale:**
- Realistic operational scenario (learn from past, predict future)
- Prevents data leakage
- Tests generalization to new conditions

**Forbidden:**
- Random split (causes leakage)
- Using test data for any parameter tuning
- Adjusting thresholds based on test results

### 6.2 Validation Steps

**Pre-declared sequence:**
1. Load Netherlands data (verify 100% coverage)
2. Calculate data quality metrics (verify outliers <5%, imbalance <30%)
3. Create train/test split (2022 train, 2023 test)
4. Calculate forecast baseline on test set (verify MAPE ≤20%)
5. Create monthly problems from test data
6. Run optimizer on each monthly problem
7. Run naive baseline on same problems
8. Compare optimizer vs. baseline (verify meets thresholds)
9. Report ALL results (including failures)
10. Assess TRL 5 achievement

**No Modifications Allowed:**
- Cannot adjust thresholds after seeing results
- Cannot filter "bad" months
- Cannot tune optimizer on test data
- Must report complete results

---

## 7. Success Criteria

### 7.1 TRL 5 Achievement Requirements

**ALL must be satisfied:**

| Category | Criteria | Status |
|----------|----------|--------|
| **Data** | 100% temporal coverage | ✅ Pre-verified |
| **Data** | <5% outliers | ✅ Pre-verified |
| **Data** | <30% mean imbalance | ✅ Pre-verified |
| **Forecast** | ≤20% MAPE | ⏳ To be validated |
| **Optimizer** | ≤5% unmet demand | ⏳ To be validated |
| **Optimizer** | Better than baseline (cost) | ⏳ To be validated |
| **Optimizer** | Better than baseline (liquid fuel) | ⏳ To be validated |
| **Protocol** | No threshold adjustments | ⏳ To be validated |
| **Protocol** | Complete reporting | ⏳ To be validated |

**If ANY criterion fails:**
- TRL 5 is NOT achieved
- Document failure mode
- Remain at TRL 4
- Do not adjust thresholds to pass

### 7.2 Expected Failures

**Purpose:** Some tests may be marked as "expected failures" (xfail).

**When to use xfail:**
- Test infrastructure exists but data currently inadequate
- Documents gap between current and required state
- NOT a way to avoid fixing problems
- NOT equivalent to passing

**Example:**
- If forecast MAPE = 25% (threshold 20%), mark xfail with reason
- This documents "close but not quite" status
- Still means TRL 5 NOT achieved
- Provides path forward (improve forecast or adjust scope)

---

## 8. Reporting Requirements

### 8.1 Mandatory Reporting

**Must report:**
1. Geographic scope and operational context
2. Data quality metrics (ALL, not cherry-picked)
3. Forecast performance (MAPE, R², scatter plots)
4. Optimizer vs. baseline comparison (table with all metrics)
5. Monthly performance variation (not just averages)
6. Failures and limitations (honest assessment)
7. Assumptions about constraints (what's estimated vs. observed)

### 8.2 Limitations Section (REQUIRED)

**Must document:**
1. Scale differences (Netherlands vs. Iran)
2. Estimated vs. actual operational constraints
3. Data quality issues (provisional vs. confirmed status)
4. Missing operational context (contracts, pipeline topology, maintenance schedules)
5. What TRL 5 does NOT validate (actual operational deployment)

**Example:**
> "This validation uses Netherlands transmission data to validate the optimization algorithm on real operational patterns. It does NOT validate deployment in Iranian context, which would require Iranian data, contracts, and operational constraints (TRL 6+). The validation shows the algorithm CAN work on real data, not that it IS ready for operational use."

---

## 9. TRL 5 Scope Definition

### 9.1 What TRL 5 DOES Validate

✅ **Validated:**
- Algorithm works on real operational gas flow data
- Optimizer beats naive baseline on real patterns
- Forecast baselines are reasonable on real data
- Mass balance and constraints handled correctly
- Component validated in "relevant environment" (real gas system data)

### 9.2 What TRL 5 DOES NOT Validate

❌ **NOT Validated:**
- Deployment in Iranian gas system (requires Iranian data)
- Integration with actual SCADA systems
- Operational procedures and human factors
- Contract and regulatory constraints
- Network topology and pipeline physics
- Economic parameters (costs/prices) for Iran
- Organizational readiness

**TRL 6+ Requirements:**
- Deploy in demonstration environment
- Integration with operational systems
- Side-by-side comparison with current practice
- Acceptance from domain experts
- Operational testing under normal and stress conditions

---

## 10. Pass/Fail Decision

### 10.1 Decision Tree

```
1. Data quality OK? (coverage, outliers, balance)
   NO → TRL 5 FAIL, remain at TRL 4
   YES → Continue

2. Forecast MAPE ≤20%?
   NO → TRL 5 FAIL, data too noisy
   YES → Continue

3. Optimizer unmet demand ≤5%?
   NO → TRL 5 FAIL, doesn't meet SRS requirement
   YES → Continue

4. Optimizer beats baseline (≥2 of 3 metrics)?
   NO → TRL 5 FAIL, doesn't provide value
   YES → Continue

5. All protocol requirements met? (no adjustments, complete reporting)
   NO → TRL 5 FAIL, methodology invalid
   YES → TRL 5 ACHIEVED (with documented scope and limitations)
```

### 10.2 Final Assessment

**TRL 5 Achieved If:**
- ALL decision tree steps pass
- Complete documentation provided
- Limitations clearly stated
- Honest assessment of scope

**TRL 5 NOT Achieved If:**
- ANY decision tree step fails
- Incomplete or selective reporting
- Threshold adjustments made
- Overstated claims about scope

---

## 11. Review and Approval

**This document establishes the criteria BEFORE validation begins.**

**Modifications:**
- Allowed: Clarifications, typo fixes
- NOT allowed: Threshold changes, criterion relaxation after seeing results

**Usage:**
- Lock this document before running validation
- Reference in validation report
- Use for pass/fail decisions

**Custodian:** Technical lead  
**Status:** PREDECLARED  
**Date:** 2026-11-08
