# Predeclared TRL 5 Validation Criteria

**Purpose:** Define success criteria BEFORE attempting TRL 5 validation  
**Status:** PREDECLARED - Do not modify after seeing validation data  
**Date Established:** 2026-11-08

---

## 1. Data Requirements

### 1.1 Temporal Coverage (REQUIRED)

| Criterion | Threshold | Justification |
|-----------|-----------|---------------|
| **Minimum timespan** | 2 full years | Must cover multiple seasonal cycles |
| **Minimum coverage** | ≥70% of days (511/730) | Sufficient for seasonal patterns |
| **Maximum gap** | No gaps >14 consecutive days | Avoid seasonal bias |
| **Training period** | ≥12 continuous months | Full seasonal cycle |
| **Test period** | ≥6 continuous months | Independent validation |

**Decision Rule:** If data does not meet ALL above criteria, DO NOT proceed with TRL 5 claim.

### 1.2 Data Quality (REQUIRED)

| Criterion | Threshold | Justification |
|-----------|-----------|---------------|
| **Outlier rate** | <5% of records | Data quality baseline |
| **Missing values** | <10% of fields | Completeness requirement |
| **Unit consistency** | 100% same units | Prevent aggregation errors |
| **Value range** | Within 3 std dev of domain median | Physical plausibility |

**Outlier Definition (Predeclared):**
- For European gas flows: >20,000 GWh/d (4x typical daily consumption)
- Rationale: EU-27 average daily gas consumption ~2,700 TWh/year ÷ 365 = ~7,400 GWh/d
- 3x safety margin = 20,000 GWh/d

**Decision Rule:** Discard records exceeding thresholds. If >20% must be discarded, data source is inadequate.

### 1.3 Aggregation Requirements

**Predeclared Aggregation Rules:**
1. Sum non-zero flows by direction (entry/exit) per gas day
2. No duplicate counting (verify point + direction + day is unique)
3. Convert all values to consistent units BEFORE aggregation
4. Daily imbalance (|entry - exit| / exit) must be <30% on average

**If daily imbalance >30%:** Data is incomplete or has systematic errors. Do not proceed.

---

## 2. Baseline Performance Requirements

### 2.1 Forecast Accuracy (REQUIRED for optimization)

**Rationale:** Optimization requires reasonable demand forecasts. If forecasts are poor, optimizer has no valid input.

| Baseline Method | Maximum MAPE | Minimum R² |
|----------------|--------------|------------|
| **Seasonal naive** | ≤30% | ≥0.5 |
| **Persistence** | ≤40% | ≥0.3 |
| **Year-over-year** | ≤35% | ≥0.4 |

**Context:** 
- National gas demand forecasts: 5-20% MAPE typical
- "Difficult" forecasts: up to 30% MAPE
- >40% MAPE indicates data is too noisy or sparse for operational use

**Decision Rule:** If NO baseline achieves threshold, the data is inadequate for validating an optimization system that depends on forecasts.

### 2.2 Optimizer Performance (REQUIRED)

**Comparison Baselines (All Must Be Implemented):**

1. **Naive Dispatch:**
   - Produce to meet demand exactly
   - No storage optimization
   - No export optimization

2. **Simple Rules:**
   - Maintain storage at 50% capacity
   - Import only when production < demand
   - Export only when production > demand + storage_target

**Required Optimizer Performance:**

| Metric | Requirement | Comparison |
|--------|-------------|------------|
| **Unmet demand** | ≤5% | SRS objective 1 |
| **Liquid fuel use** | ≤90% of naive baseline | SRS objective 2 (10% reduction) |
| **Total cost** | ≤95% of naive baseline | Must demonstrate value |
| **Feasibility** | 100% of test instances | Must always find solution |

**Decision Rule:** Optimizer must beat ALL baselines on ALL metrics, or TRL 5 is not achieved.

---

## 3. Test Protocol

### 3.1 Train/Test Split (REQUIRED)

**Predeclared Split:**
- **Training:** First 12 continuous months
- **Test:** Following 6 continuous months  
- **Validation:** Following 6 continuous months (if available)

**No Leakage Rules:**
1. Filter thresholds set using training data only OR predeclared domain knowledge
2. Optimizer parameters tuned on training data only
3. Test set NEVER used for any decisions about preprocessing
4. Report results on test set exactly once (no tuning based on test results)

### 3.2 Success Criteria

**ALL Must Pass:**

| Test | Criterion | Predeclared Threshold |
|------|-----------|----------------------|
| **Physical constraints** | Non-negativity, capacity limits | 100% compliance |
| **Daily imbalance** | |(entry - exit) / exit| | ≤30% mean |
| **Temporal coverage** | Available days | ≥70% of period |
| **Forecast MAPE** | Best baseline | ≤30% |
| **Optimizer vs naive** | Unmet demand | ≤5% and ≤naive |
| **Optimizer vs naive** | Liquid fuel | ≤90% of naive |
| **Optimizer vs naive** | Total cost | ≤95% of naive |
| **Seasonal validation** | Winter/summer difference | 1.2x - 2.5x (reasonable) |

**Decision Rule:** If ANY test fails predeclared threshold, TRL 5 is NOT achieved.

---

## 4. Reporting Requirements

### 4.1 Mandatory Reporting (TRANSPARENT)

**Must Report:**
1. ALL data filtering steps with counts (before/after)
2. ALL test results (no cherry-picking)
3. Failures and limitations explicitly
4. Data coverage by month/season
5. Baseline comparison on ALL metrics
6. Confidence intervals on key metrics

**Visualization Requirements:**
1. Time series plots showing train/test split
2. Forecast actual vs. predicted scatter plots
3. Optimizer cost vs. baseline comparison
4. Residual analysis for main forecasts

### 4.2 Negative Results

**If validation fails:**
- Document WHY it failed
- Do NOT adjust thresholds to pass
- Do NOT claim partial TRL 5
- Remain at TRL 4 until criteria met
- Use failure analysis to improve approach

---

## 5. Implementation Checklist

**Before starting validation:**
- [ ] Print this document and confirm all criteria
- [ ] Verify data meets coverage requirements
- [ ] Implement ALL baseline methods
- [ ] Lock test thresholds (do not modify)
- [ ] Prepare reporting templates

**During validation:**
- [ ] Use only training data for any tuning
- [ ] Run test set evaluation exactly once
- [ ] Record ALL results (including failures)
- [ ] No threshold adjustment

**After validation:**
- [ ] Report ALL metrics from section 4.1
- [ ] If any criterion fails, conclude TRL 5 not achieved
- [ ] Document lessons learned
- [ ] Plan improvements for next attempt

---

## 6. Common Pitfalls to Avoid

### 6.1 Data Leakage
❌ **Wrong:** Set outlier threshold at 99th percentile of observed data  
✅ **Right:** Predeclare threshold based on domain knowledge (e.g., 3x typical daily consumption)

❌ **Wrong:** Filter days with "unusual patterns" after seeing forecast errors  
✅ **Right:** Use only predeclared filters, or use training data only

### 6.2 Threshold Adjustment
❌ **Wrong:** "The test gave 166% MAPE, so let's say <200% is acceptable"  
✅ **Right:** "The test gave 166% MAPE, which exceeds our 30% threshold. Validation failed."

### 6.3 Selective Reporting
❌ **Wrong:** Report only the best-performing baseline  
✅ **Right:** Report ALL baselines, including those that failed

### 6.4 Excuses Instead of Evidence
❌ **Wrong:** "The high MAPE is because of TSO-level disaggregation, which is expected"  
✅ **Right:** "The 166% MAPE exceeds the 30% threshold. This data source is inadequate."

---

## 7. When to Declare TRL 5

**TRL 5 is achieved when:**

✅ ALL data requirements met (Section 1)  
✅ ALL baseline thresholds met (Section 2)  
✅ ALL test criteria passed (Section 3)  
✅ ALL reporting complete (Section 4)  
✅ Independent reviewer confirms methodology

**TRL 5 is NOT achieved if:**

❌ ANY data requirement not met  
❌ ANY baseline threshold not met  
❌ ANY test criterion failed  
❌ Thresholds adjusted post-hoc  
❌ Results cherry-picked or selectively reported

---

## 8. Approval

This criteria document must be:
1. Committed to repository BEFORE validation begins
2. Locked (no modifications during validation)
3. Referenced in validation report
4. Used for pass/fail decisions

**Any deviation from these criteria invalidates the TRL 5 claim.**

---

**Document Status:** PREDECLARED  
**Established:** 2026-11-08  
**Next Review:** Before any TRL 5 validation attempt  
**Custodian:** Project technical lead

---

## Appendix: Rationale for Key Thresholds

### Temporal Coverage (70%)

**Sources:**
- Time series forecasting literature: minimum 2 full cycles recommended
- Seasonal patterns: need sufficient data across all seasons
- Statistical power: 511 days provides adequate sample size

**Trade-off:** Could require 100%, but allows for reasonable data gaps in operational systems.

### Forecast MAPE (30%)

**Sources:**
- Gas demand forecasting literature: 5-20% typical, up to 30% for difficult cases
- Optimization sensitivity: >30% error makes optimization unreliable
- Industry standards: Most utilities achieve <25% MAPE

**Trade-off:** 30% is generous to account for public data quality, but still requires usable forecasts.

### Optimizer Performance (90% of baseline liquid fuel)

**Sources:**
- SRS objective 2: "At least a 10 percent reduction in fuel oil and gas oil consumption"
- This is the stated product requirement
- No room for interpretation

### Daily Imbalance (30%)

**Sources:**
- Operational gas networks: typically maintain <5% imbalance
- Storage operations: add 10-15% variability
- Data incompleteness: add 10% margin
- Total: 30% is reasonable upper bound

**>30% suggests systematic data quality issues, not operational reality.**
