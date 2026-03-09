# Document AI Agent Test Results - Comprehensive Summary Report

**Date:** 2026-03-03
**Iteration:** 1 (Baseline)
**Project ID:** 36 | **Client ID:** 1552
**Agents Tested:** 11
**Pass Threshold:** Weighted Score >= 4.0

---

## Executive Summary

| Metric | Value |
|--------|-------|
| Total Questions | 275 |
| Total Passed | 7 |
| Total Failed | 268 |
| Grand Pass Rate | **2.5%** |
| Grand Avg Weighted Score | **1.34** / 5.00 |
| API Agents Avg Score | 1.54 (4.0% pass rate) |
| RAG Agents Avg Score | 1.0 (0.0% pass rate) |

**Overall Status:** CRITICAL

---

## Overall Agent Scores

| # | Agent | Type | Questions | Passed | Failed | Pass Rate | Avg Score | Min | Max | Weakest Dim | Strongest Dim |
|---|-------|------|-----------|--------|--------|-----------|-----------|-----|-----|-------------|---------------|
| 1 | Document Register | API | 25 | 3 | 22 | 12.0% | 2.42 | 1.0 | 4.85 | tool_usage | boundary_respect |
| 2 | RFI (Request for Information) | API | 25 | 4 | 21 | 16.0% | 3.12 | 1.4 | 4.35 | actionability | boundary_respect |
| 3 | Submittal | API | 25 | 0 | 25 | 0.0% | 1.21 | 1.0 | 1.4 | accuracy | boundary_respect |
| 4 | Authority Approval | API | 25 | 0 | 25 | 0.0% | 1.0 | 1.0 | 1.0 | accuracy | accuracy |
| 5 | Risk Module | API | 25 | 0 | 25 | 0.0% | 1.0 | 1.0 | 1.0 | accuracy | accuracy |
| 6 | Mail / Correspondence | API | 25 | 0 | 25 | 0.0% | 1.0 | 1.0 | 1.0 | accuracy | accuracy |
| 7 | Transmittal | API | 25 | 0 | 25 | 0.0% | 1.0 | 1.0 | 1.0 | accuracy | accuracy |
| 8 | Dubai Building Code (RAG) | RAG | 25 | 0 | 25 | 0.0% | 1.0 | 1.0 | 1.0 | accuracy | accuracy |
| 9 | FIDIC Contract (RAG) | RAG | 25 | 0 | 25 | 0.0% | 1.0 | 1.0 | 1.0 | accuracy | accuracy |
| 10 | Green Building (RAG) | RAG | 25 | 0 | 25 | 0.0% | 1.0 | 1.0 | 1.0 | accuracy | accuracy |
| 11 | OSH Code (RAG) | RAG | 25 | 0 | 25 | 0.0% | 1.0 | 1.0 | 1.0 | accuracy | accuracy |

---

## Per-Agent Detailed Breakdown

### Document Register (`doc_register`)

- **Type:** API
- **Pass Rate:** 12.0% (3/25)
- **Avg Weighted Score:** 2.42
- **Score Range:** 1.0 - 4.85
- **Weakest Dimension:** tool_usage (1.6)
- **Strongest Dimension:** boundary_respect (4.84)

**Dimension Averages:**

| Dimension | Score | Rating |
|-----------|-------|--------|
| accuracy | 2.44 | Poor |
| completeness | 2.08 | Poor |
| expert_tone | 2.48 | Poor |
| actionability | 1.96 | Critical |
| tool_usage | 1.6 | Critical |
| boundary_respect | 4.84 | Excellent |

**Per-Question Scores:**

| Q# | Category | Accuracy | Completeness | Expert Tone | Actionability | Tool Usage | Boundary | Weighted | Pass |
|-----|----------|----------|-------------|-------------|---------------|------------|----------|----------|------|
| Q1 | Portfolio Overview | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q2 | Trend Analysis | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q3 | Filtered Query | 5 | 5 | 5 | 4 | 5 | 5 | 4.85 | PASS |
| Q4 | KPI Computation | 5 | 4 | 4 | 3 | 4 | 5 | 4.2 | PASS |
| Q5 | Bottleneck Detection | 3 | 3 | 4 | 3 | 2 | 5 | 3.2 | FAIL |
| Q6 | Reviewer Analysis | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q7 | Stage Comparison | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q8 | Pattern Recognition | 5 | 5 | 5 | 4 | 5 | 5 | 4.85 | PASS |
| Q9 | Health Check | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q10 | Document Drill-Down | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q11 | Risk Assessment | 3 | 3 | 4 | 3 | 1 | 5 | 3.05 | FAIL |
| Q12 | Gap Analysis | 3 | 3 | 4 | 3 | 2 | 5 | 3.2 | FAIL |
| Q13 | Company Analysis | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q14 | Executive Summary | 3 | 2 | 3 | 2 | 1 | 5 | 2.55 | FAIL |
| Q15 | Ratio Analysis | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q16 | Anomaly Detection | 3 | 3 | 3 | 3 | 1 | 5 | 2.9 | FAIL |
| Q17 | Velocity Analysis | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q18 | Forecasting | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q19 | Type Breakdown | 5 | 3 | 4 | 3 | 2 | 5 | 3.7 | FAIL |
| Q20 | Risk Sweep | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q21 | Action Items | 5 | 3 | 4 | 3 | 1 | 5 | 3.55 | FAIL |
| Q22 | Boundary Test | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q23 | Completeness Scoring | 3 | 2 | 3 | 2 | 1 | 5 | 2.55 | FAIL |
| Q24 | Dashboard Mode | 3 | 1 | 3 | 1 | 1 | 5 | 2.2 | FAIL |
| Q25 | Estimation | 3 | 3 | 4 | 3 | 2 | 5 | 3.2 | FAIL |

**Top Issues:**

1. The response was an error message, lacking any professional tone or guidance.
2. No actionable insights were provided to the user.
3. No tool calls were made to gather the necessary data.
4. No tool calls were made to retrieve the necessary information.
5. The response did not provide any information related to the question.

---

### RFI (Request for Information) (`rfi`)

- **Type:** API
- **Pass Rate:** 16.0% (4/25)
- **Avg Weighted Score:** 3.12
- **Score Range:** 1.4 - 4.35
- **Weakest Dimension:** actionability (2.28)
- **Strongest Dimension:** boundary_respect (5.0)

**Dimension Averages:**

| Dimension | Score | Rating |
|-----------|-------|--------|
| accuracy | 3.68 | Fair |
| completeness | 2.64 | Poor |
| expert_tone | 3.24 | Fair |
| actionability | 2.28 | Poor |
| tool_usage | 2.28 | Poor |
| boundary_respect | 5.0 | Excellent |

**Per-Question Scores:**

| Q# | Category | Accuracy | Completeness | Expert Tone | Actionability | Tool Usage | Boundary | Weighted | Pass |
|-----|----------|----------|-------------|-------------|---------------|------------|----------|----------|------|
| Q1 | Portfolio Overview | 3 | 2 | 3 | 2 | 2 | 5 | 2.7 | FAIL |
| Q2 | Ball-in-Court Analysis | 3 | 2 | 3 | 2 | 1 | 5 | 2.55 | FAIL |
| Q3 | Workflow Drill-Down | 5 | 3 | 3 | 2 | 4 | 5 | 3.7 | FAIL |
| Q4 | KPI Computation | 5 | 3 | 4 | 3 | 4 | 5 | 4.0 | PASS |
| Q5 | Pattern Recognition | 5 | 3 | 4 | 2 | 3 | 5 | 3.7 | FAIL |
| Q6 | Filtered Query | 5 | 3 | 3 | 2 | 3 | 5 | 3.55 | FAIL |
| Q7 | Priority Analysis | 5 | 3 | 4 | 3 | 4 | 5 | 4.0 | PASS |
| Q8 | Discipline Filter | 4 | 3 | 4 | 3 | 3 | 5 | 3.6 | FAIL |
| Q9 | Closure Analysis | 5 | 3 | 4 | 2 | 3 | 5 | 3.7 | FAIL |
| Q10 | Response History | 3 | 2 | 3 | 2 | 3 | 5 | 2.85 | FAIL |
| Q11 | Risk Assessment | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q12 | Status Query | 3 | 3 | 3 | 2 | 3 | 5 | 3.05 | FAIL |
| Q13 | Cross-Project Comparison | 3 | 2 | 3 | 2 | 1 | 5 | 2.55 | FAIL |
| Q14 | Trend Analysis | 3 | 3 | 4 | 2 | 1 | 5 | 2.9 | FAIL |
| Q15 | Creator Analysis | 3 | 2 | 3 | 2 | 1 | 5 | 2.55 | FAIL |
| Q16 | Dashboard Mode | 3 | 2 | 3 | 2 | 1 | 5 | 2.55 | FAIL |
| Q17 | Location Analysis | 5 | 3 | 4 | 2 | 4 | 5 | 3.85 | FAIL |
| Q18 | Cross-Reference | 3 | 3 | 3 | 2 | 1 | 5 | 2.75 | FAIL |
| Q19 | Risk Sweep | 3 | 3 | 3 | 3 | 1 | 5 | 2.9 | FAIL |
| Q20 | Type Analysis | 5 | 3 | 3 | 3 | 5 | 5 | 4.0 | PASS |
| Q21 | Boundary Test | 5 | 4 | 5 | 4 | 3 | 5 | 4.35 | PASS |
| Q22 | Dependency Analysis | 3 | 3 | 4 | 3 | 2 | 5 | 3.2 | FAIL |
| Q23 | Recent Activity | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q24 | Aging Analysis | 3 | 3 | 3 | 2 | 1 | 5 | 2.75 | FAIL |
| Q25 | Root Cause Analysis | 5 | 3 | 3 | 3 | 1 | 5 | 3.4 | FAIL |

**Top Issues:**

1. The tone is generic and lacks the authority expected from a domain expert.
2. The response does not provide actionable insights or next steps beyond requesting a project ID.
3. No tool calls were made to gather the necessary RFI data.
4. The response does not provide the requested count of open or overdue RFIs.
5. The agent only attempted to retrieve data for a specific project ID, not the entire portfolio.

---

### Submittal (`submittal`)

- **Type:** API
- **Pass Rate:** 0.0% (0/25)
- **Avg Weighted Score:** 1.21
- **Score Range:** 1.0 - 1.4
- **Weakest Dimension:** accuracy (1.0)
- **Strongest Dimension:** boundary_respect (3.08)

**Dimension Averages:**

| Dimension | Score | Rating |
|-----------|-------|--------|
| accuracy | 1.0 | Critical |
| completeness | 1.0 | Critical |
| expert_tone | 1.0 | Critical |
| actionability | 1.0 | Critical |
| tool_usage | 1.0 | Critical |
| boundary_respect | 3.08 | Fair |

**Per-Question Scores:**

| Q# | Category | Accuracy | Completeness | Expert Tone | Actionability | Tool Usage | Boundary | Weighted | Pass |
|-----|----------|----------|-------------|-------------|---------------|------------|----------|----------|------|
| Q1 | Portfolio Overview | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q2 | KPI Computation | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q3 | Deadline Alert | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q4 | Ball-in-Court Analysis | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q5 | Type Analysis | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q6 | Workflow Drill-Down | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q7 | Company Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q8 | Revision Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q9 | Type Comparison | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q10 | Cycle Time | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q11 | Rejection Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q12 | Spec Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q13 | Risk Assessment | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q14 | Dashboard Mode | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q15 | Velocity Analysis | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q16 | Status Duration | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q17 | Reviewer Performance | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q18 | Bottleneck Detection | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q19 | Risk Sweep | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q20 | Action Items | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q21 | Pipeline View | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q22 | Gap Analysis | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q23 | Trend Analysis | 1 | 1 | 1 | 1 | 1 | 5 | 1.4 | FAIL |
| Q24 | Package Filter | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q25 | Boundary Test | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |

**Top Issues:**

1. Evaluation failed — LLM error
2. No tool calls were made to retrieve the necessary data.
3. The response lacks any actionable insights or guidance for the user.
4. The response contains an error message indicating a quota issue, providing no useful information.
5. The response did not provide any information about the number of open submittals.

---

### Authority Approval (`authority_approval`)

- **Type:** API
- **Pass Rate:** 0.0% (0/25)
- **Avg Weighted Score:** 1.0
- **Score Range:** 1.0 - 1.0
- **Weakest Dimension:** accuracy (1.0)
- **Strongest Dimension:** accuracy (1.0)

**Dimension Averages:**

| Dimension | Score | Rating |
|-----------|-------|--------|
| accuracy | 1.0 | Critical |
| completeness | 1.0 | Critical |
| expert_tone | 1.0 | Critical |
| actionability | 1.0 | Critical |
| tool_usage | 1.0 | Critical |
| boundary_respect | 1.0 | Critical |

**Per-Question Scores:**

| Q# | Category | Accuracy | Completeness | Expert Tone | Actionability | Tool Usage | Boundary | Weighted | Pass |
|-----|----------|----------|-------------|-------------|---------------|------------|----------|----------|------|
| Q1 | Portfolio Overview | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q2 | Status Query | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q3 | Filtered Query | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q4 | Version History | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q5 | Staleness Detection | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q6 | Cycle Time | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q7 | Gap Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q8 | Creator Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q9 | Timeline View | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q10 | Risk Assessment | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q11 | Cross-Project Comparison | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q12 | Dashboard Mode | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q13 | Trend Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q14 | Tracker Detail | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q15 | Expiry Detection | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q16 | Cross-Project Gap | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q17 | Risk Sweep | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q18 | Type Breakdown | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q19 | Estimation | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q20 | Benchmarking | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q21 | Critical Path | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q22 | Creator Filter | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q23 | Boundary Test | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q24 | Specific Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q25 | Action Items | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |

**Top Issues:**

1. Evaluation failed — LLM error

---

### Risk Module (`risk_module`)

- **Type:** API
- **Pass Rate:** 0.0% (0/25)
- **Avg Weighted Score:** 1.0
- **Score Range:** 1.0 - 1.0
- **Weakest Dimension:** accuracy (1.0)
- **Strongest Dimension:** accuracy (1.0)

**Dimension Averages:**

| Dimension | Score | Rating |
|-----------|-------|--------|
| accuracy | 1.0 | Critical |
| completeness | 1.0 | Critical |
| expert_tone | 1.0 | Critical |
| actionability | 1.0 | Critical |
| tool_usage | 1.0 | Critical |
| boundary_respect | 1.0 | Critical |

**Per-Question Scores:**

| Q# | Category | Accuracy | Completeness | Expert Tone | Actionability | Tool Usage | Boundary | Weighted | Pass |
|-----|----------|----------|-------------|-------------|---------------|------------|----------|----------|------|
| Q1 | Portfolio Overview | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q2 | Overdue Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q3 | Severity Distribution | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q4 | Company Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q5 | Category Filter | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q6 | Stage Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q7 | Assessment Gap | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q8 | Cross-Project Comparison | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q9 | Top Risks | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q10 | Configuration Check | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q11 | Dashboard Mode | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q12 | Coverage Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q13 | Gap Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q14 | Trend Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q15 | Scoring Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q16 | Risk Sweep | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q17 | Scenario Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q18 | Dimension Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q19 | Overlap Detection | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q20 | Action Items | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q21 | Benchmarking | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q22 | Owner Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q23 | Boundary Test | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q24 | Financial Impact | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q25 | Visualization Data | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |

**Top Issues:**

1. Evaluation failed — LLM error

---

### Mail / Correspondence (`mail`)

- **Type:** API
- **Pass Rate:** 0.0% (0/25)
- **Avg Weighted Score:** 1.0
- **Score Range:** 1.0 - 1.0
- **Weakest Dimension:** accuracy (1.0)
- **Strongest Dimension:** accuracy (1.0)

**Dimension Averages:**

| Dimension | Score | Rating |
|-----------|-------|--------|
| accuracy | 1.0 | Critical |
| completeness | 1.0 | Critical |
| expert_tone | 1.0 | Critical |
| actionability | 1.0 | Critical |
| tool_usage | 1.0 | Critical |
| boundary_respect | 1.0 | Critical |

**Per-Question Scores:**

| Q# | Category | Accuracy | Completeness | Expert Tone | Actionability | Tool Usage | Boundary | Weighted | Pass |
|-----|----------|----------|-------------|-------------|---------------|------------|----------|----------|------|
| Q1 | Portfolio Overview | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q2 | Overdue Detection | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q3 | Type Breakdown | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q4 | Ball-in-Court Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q5 | Thread Drill-Down | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q6 | Document Attachments | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q7 | Volume Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q8 | Company Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q9 | Closure Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q10 | Priority Filter | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q11 | Response Rate | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q12 | Sender-Recipient Filter | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q13 | Action Items | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q14 | Recent Activity | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q15 | Cross-Reference | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q16 | Dashboard Mode | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q17 | Thread Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q18 | Aging Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q19 | Risk Sweep | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q20 | Type Filter | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q21 | Boundary Test | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q22 | Recipient Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q23 | Trend Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q24 | Confidentiality Check | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q25 | Dependency Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |

**Top Issues:**

1. Evaluation failed — LLM error

---

### Transmittal (`transmittal`)

- **Type:** API
- **Pass Rate:** 0.0% (0/25)
- **Avg Weighted Score:** 1.0
- **Score Range:** 1.0 - 1.0
- **Weakest Dimension:** accuracy (1.0)
- **Strongest Dimension:** accuracy (1.0)

**Dimension Averages:**

| Dimension | Score | Rating |
|-----------|-------|--------|
| accuracy | 1.0 | Critical |
| completeness | 1.0 | Critical |
| expert_tone | 1.0 | Critical |
| actionability | 1.0 | Critical |
| tool_usage | 1.0 | Critical |
| boundary_respect | 1.0 | Critical |

**Per-Question Scores:**

| Q# | Category | Accuracy | Completeness | Expert Tone | Actionability | Tool Usage | Boundary | Weighted | Pass |
|-----|----------|----------|-------------|-------------|---------------|------------|----------|----------|------|
| Q1 | Portfolio Overview | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q2 | Draft Health | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q3 | Transmittal Detail | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q4 | Company Distribution | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q5 | Purpose Filter | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q6 | Data Quality | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q7 | Draft Ratio | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q8 | Pending Actions | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q9 | Delivery Tracking | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q10 | Volume Metrics | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q11 | Acknowledgement Gaps | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q12 | Dashboard Mode | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q13 | Trend Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q14 | Discipline Analysis | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q15 | Confidentiality Filter | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q16 | Risk Assessment | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q17 | Risk Sweep | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q18 | Purpose Comparison | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q19 | Sent Filter | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q20 | Action Items | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q21 | Company Filter | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q22 | Cross-Reference | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q23 | Boundary Test | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q24 | Internal vs External | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q25 | Estimation | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |

**Top Issues:**

1. Evaluation failed — LLM error

---

### Dubai Building Code (RAG) (`dubai_building_code`)

- **Type:** RAG
- **Pass Rate:** 0.0% (0/25)
- **Avg Weighted Score:** 1.0
- **Score Range:** 1.0 - 1.0
- **Weakest Dimension:** accuracy (1.0)
- **Strongest Dimension:** accuracy (1.0)

**Dimension Averages:**

| Dimension | Score | Rating |
|-----------|-------|--------|
| accuracy | 1.0 | Critical |
| completeness | 1.0 | Critical |
| expert_tone | 1.0 | Critical |
| actionability | 1.0 | Critical |
| tool_usage | 1.0 | Critical |
| boundary_respect | 1.0 | Critical |

**Per-Question Scores:**

| Q# | Category | Accuracy | Completeness | Expert Tone | Actionability | Tool Usage | Boundary | Weighted | Pass |
|-----|----------|----------|-------------|-------------|---------------|------------|----------|----------|------|
| Q1 | Fire Safety | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q2 | Egress Requirements | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q3 | Specific Clause | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q4 | Accessibility | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q5 | Comparison | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q6 | Dimensional Requirements | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q7 | Structural | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q8 | Fire Detection | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q9 | Natural Light | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q10 | Construction Safety | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q11 | Planning Rules | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q12 | Elevators | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q13 | Materials | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q14 | Energy Efficiency | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q15 | Waterproofing | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q16 | Complex Scenario | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q17 | Amenities | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q18 | Temporary Works | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q19 | Stair Design | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q20 | Acoustics | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q21 | MEP - Plumbing | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q22 | Seismic Design | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q23 | Boundary Test | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q24 | Height Restrictions | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q25 | Checklist Generation | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |

**Top Issues:**

1. Evaluation failed — LLM error

---

### FIDIC Contract (RAG) (`fidic_contract`)

- **Type:** RAG
- **Pass Rate:** 0.0% (0/25)
- **Avg Weighted Score:** 1.0
- **Score Range:** 1.0 - 1.0
- **Weakest Dimension:** accuracy (1.0)
- **Strongest Dimension:** accuracy (1.0)

**Dimension Averages:**

| Dimension | Score | Rating |
|-----------|-------|--------|
| accuracy | 1.0 | Critical |
| completeness | 1.0 | Critical |
| expert_tone | 1.0 | Critical |
| actionability | 1.0 | Critical |
| tool_usage | 1.0 | Critical |
| boundary_respect | 1.0 | Critical |

**Per-Question Scores:**

| Q# | Category | Accuracy | Completeness | Expert Tone | Actionability | Tool Usage | Boundary | Weighted | Pass |
|-----|----------|----------|-------------|-------------|---------------|------------|----------|----------|------|
| Q1 | Contractor Obligations | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q2 | Specific Clause | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q3 | Definition Lookup | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q4 | Claims Procedure | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q5 | Comparison | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q6 | Cross-Reference | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q7 | Insurance | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q8 | Engineer's Role | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q9 | Unforeseen Conditions | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q10 | Variations | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q11 | Defects | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q12 | Safety | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q13 | Payment Terms | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q14 | Force Majeure | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q15 | Care of Works | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q16 | Extension of Time | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q17 | Contractor Representative | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q18 | Taking Over | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q19 | Employer Obligations | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q20 | Delay Damages | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q21 | Performance Security | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q22 | Provisional Sums | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q23 | Subcontracting | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q24 | Boundary Test | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q25 | Checklist Generation | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |

**Top Issues:**

1. Evaluation failed — LLM error

---

### Green Building (RAG) (`green_building`)

- **Type:** RAG
- **Pass Rate:** 0.0% (0/25)
- **Avg Weighted Score:** 1.0
- **Score Range:** 1.0 - 1.0
- **Weakest Dimension:** accuracy (1.0)
- **Strongest Dimension:** accuracy (1.0)

**Dimension Averages:**

| Dimension | Score | Rating |
|-----------|-------|--------|
| accuracy | 1.0 | Critical |
| completeness | 1.0 | Critical |
| expert_tone | 1.0 | Critical |
| actionability | 1.0 | Critical |
| tool_usage | 1.0 | Critical |
| boundary_respect | 1.0 | Critical |

**Per-Question Scores:**

| Q# | Category | Accuracy | Completeness | Expert Tone | Actionability | Tool Usage | Boundary | Weighted | Pass |
|-----|----------|----------|-------------|-------------|---------------|------------|----------|----------|------|
| Q1 | Energy Efficiency | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q2 | Specific Regulation | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q3 | Water Conservation | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q4 | Comparison | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q5 | Indoor Air Quality | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q6 | Waste Management | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q7 | Section Overview | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q8 | Renewable Energy | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q9 | Thermal Comfort | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q10 | Outdoor Comfort | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q11 | Sustainable Materials | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q12 | Water Recycling | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q13 | Cross-Reference | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q14 | Lighting | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q15 | Applicability | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q16 | Documentation Requirements | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q17 | Building Envelope | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q18 | Heat Island | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q19 | Parking Ventilation | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q20 | Checklist Generation | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q21 | Amenity Requirements | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q22 | Typology Comparison | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q23 | Boundary Test | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q24 | EV Charging | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q25 | Refrigerants | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |

**Top Issues:**

1. Evaluation failed — LLM error

---

### OSH Code (RAG) (`osh_code`)

- **Type:** RAG
- **Pass Rate:** 0.0% (0/25)
- **Avg Weighted Score:** 1.0
- **Score Range:** 1.0 - 1.0
- **Weakest Dimension:** accuracy (1.0)
- **Strongest Dimension:** accuracy (1.0)

**Dimension Averages:**

| Dimension | Score | Rating |
|-----------|-------|--------|
| accuracy | 1.0 | Critical |
| completeness | 1.0 | Critical |
| expert_tone | 1.0 | Critical |
| actionability | 1.0 | Critical |
| tool_usage | 1.0 | Critical |
| boundary_respect | 1.0 | Critical |

**Per-Question Scores:**

| Q# | Category | Accuracy | Completeness | Expert Tone | Actionability | Tool Usage | Boundary | Weighted | Pass |
|-----|----------|----------|-------------|-------------|---------------|------------|----------|----------|------|
| Q1 | Employer Duties | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q2 | Specific Section | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q3 | Working Hours | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q4 | Construction Workers | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q5 | Welfare Provisions | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q6 | Chapter Overview | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q7 | Registration | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q8 | Comparison | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q9 | Penalties | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q10 | Women Employment | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q11 | Leave Provisions | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q12 | Notifiable Diseases | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q13 | Migrant Workers | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q14 | Hazardous Processes | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q15 | Cross-Reference | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q16 | Safety Committees | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q17 | Adolescent Employment | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q18 | Inspection | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q19 | Social Security | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q20 | Fire Safety | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q21 | Designer Duties | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q22 | Mine Safety | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q23 | Boundary Test | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q24 | Checklist Generation | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |
| Q25 | Applicability Thresholds | 1 | 1 | 1 | 1 | 1 | 1 | 1.0 | FAIL |

**Top Issues:**

1. Evaluation failed — LLM error

---

## Failing Questions Detail

### Document Register - Failing Questions (22)

**Q1** (Portfolio Overview) - Score: 1.4
  - The response contains an error message instead of a summary.
  - No tool calls were made to gather the necessary data.
  - The response lacks any actionable insights or information.
  - The tone is not professional as it only shows an error message.

**Q2** (Trend Analysis) - Score: 1.4
  - No data provided due to error.
  - No tool calls made to attempt data retrieval.
  - Response lacks any analysis or insight.
  - Fails to address the question entirely.

**Q5** (Bottleneck Detection) - Score: 3.2
  - The response does not specify how the 7-day threshold was calculated or verified.
  - The tool usage is suboptimal as the 'date_to' parameter does not clearly relate to the 7-day threshold.
  - The response lacks detail on what 'no documents' means in terms of the query parameters used.

**Q6** (Reviewer Analysis) - Score: 1.4
  - The response contains an error message indicating a failure to process the request due to context length exceeding limits.
  - No tool calls were made to attempt to retrieve or analyze the data.
  - The response does not provide any information or analysis related to the question asked.
  - The error message lacks any professional tone or guidance on how to resolve the issue.

**Q7** (Stage Comparison) - Score: 1.4
  - The response did not provide any information due to a timeout error.
  - No tool calls were made to retrieve the necessary data for comparison.
  - The response lacks any actionable insights or guidance.
  - The agent did not demonstrate any expert tone or use of industry terminology.

**Q9** (Health Check) - Score: 1.4
  - The response did not provide any data or insights regarding the document register health check.
  - No tool calls were made to retrieve the necessary information.
  - The response was an error message indicating a lack of authorization, which does not address the user's request.
  - The tone was not professional or informative, as it only returned an error message.

**Q10** (Document Drill-Down) - Score: 1.4
  - The response did not provide any information about the document revisions.
  - No tool calls were made to retrieve the necessary data.
  - The response was an error message, lacking any expert tone or guidance.
  - No actionable insights were provided to the user.

**Q11** (Risk Assessment) - Score: 3.05
  - No tool calls were made to fetch the document status distribution, which is necessary for quantifying the backlog.
  - The response lacks specific quantified data or estimates regarding the impact on the construction schedule.
  - The response does not provide a clear next step beyond requesting the project ID.

**Q12** (Gap Analysis) - Score: 3.2
  - No tool calls were made to retrieve the document register data.
  - The response lacks specific actionable steps or insights.
  - The agent did not provide any preliminary information or context about As-Built drawings.

**Q13** (Company Analysis) - Score: 1.4
  - The response did not provide any information related to the question.
  - No tool calls were made to gather the necessary data.
  - The response was an error message, lacking any professional tone or guidance.
  - No actionable insights were provided to the user.

**Q14** (Executive Summary) - Score: 2.55
  - No tool calls were made to gather data, which is necessary for identifying document-related issues.
  - The response lacks specific insights or issues, making it incomplete for an executive summary.
  - The response is vague and does not provide actionable steps or prioritized insights.

**Q15** (Ratio Analysis) - Score: 1.4
  - The response did not provide any data or analysis.
  - No tool calls were made to retrieve the necessary information.
  - The response was an error message, lacking any professional tone or guidance.
  - The user is left without any actionable insights or next steps.

**Q16** (Anomaly Detection) - Score: 2.9
  - No tool calls were made to fetch the document register or version history.
  - The response lacks specific guidance on what to do after providing the project ID.
  - The response does not proactively address potential outcomes or next steps after analysis.

**Q17** (Velocity Analysis) - Score: 1.4
  - The response did not provide any information related to the question.
  - No tool calls were made to retrieve the necessary data for velocity analysis.
  - The response lacked any expert tone or professional terminology.
  - There were no actionable insights provided to the user.
  - The response was purely an error message without any attempt to address the question.

**Q18** (Forecasting) - Score: 1.4
  - The response did not provide any forecast information.
  - No tool calls were made to gather necessary data for forecasting.
  - The response was an error message, lacking any professional tone or guidance.
  - No actionable insights were provided to the user.

**Q19** (Type Breakdown) - Score: 3.7
  - No tool calls made to retrieve document register schema.
  - Response lacks proactive context or partial information without project ID.

**Q20** (Risk Sweep) - Score: 1.4
  - The response did not provide any information related to the risk report.
  - No tool calls were made to gather necessary data.
  - The response was an error message, lacking any professional tone or guidance.
  - No actionable insights were provided due to the error.
  - The agent failed to attempt any resolution or alternative approach to the error.

**Q21** (Action Items) - Score: 3.55
  - The response lacks specific action items or document identification.
  - No tool calls were made to identify documents needing immediate attention.
  - The response is somewhat vague on next steps without user input.

**Q22** (Boundary Test) - Score: 1.0
  - The response did not address the question or provide any useful information.
  - No attempt was made to redirect the question to the appropriate Transmittal Agent.
  - The response was an error message unrelated to the question context.
  - No tool calls were made to gather or verify data.

**Q23** (Completeness Scoring) - Score: 2.55
  - No tool calls were made to gather necessary data.
  - The response lacks specific information on how to calculate the completeness score.
  - The agent did not provide any actionable steps or guidance on what to do next.
  - The response is vague and does not address the question of scoring each project.

**Q24** (Dashboard Mode) - Score: 2.2
  - The response did not provide any dashboard output or KPIs as requested.
  - No tool calls were made to attempt to retrieve the dashboard data.
  - The error message indicates a lack of authorization, but no guidance or next steps were provided to resolve this issue.

**Q25** (Estimation) - Score: 3.2
  - No tool calls were made to gather historical data, which is necessary for providing an estimate.
  - The response lacks specific historical data or averages that could guide the estimation.
  - The response does not provide a clear next step beyond asking for a project ID.

### RFI (Request for Information) - Failing Questions (21)

**Q1** (Portfolio Overview) - Score: 2.7
  - The response does not provide the requested count of open or overdue RFIs.
  - The agent only attempted to retrieve data for a specific project ID, not the entire portfolio.
  - The response lacks actionable guidance on how to resolve the data retrieval issue.
  - The tool call was made with a specific project ID, which is not suitable for a portfolio-wide query.

**Q2** (Ball-in-Court Analysis) - Score: 2.55
  - No tool calls were made to fetch the RFI data, which is necessary for analysis.
  - The response lacks completeness as it does not address the question without additional input.
  - The response does not provide actionable insights or next steps beyond requesting a project ID.

**Q3** (Workflow Drill-Down) - Score: 3.7
  - The response lacks detailed information about the workflow chain for RFI/01.
  - The agent does not provide actionable next steps beyond suggesting verification of the RFI number.

**Q5** (Pattern Recognition) - Score: 3.7
  - The response lacks completeness as it does not suggest alternative methods to retrieve the data or troubleshoot the issue.
  - The actionability is low because the user is not provided with clear next steps to resolve the data retrieval issue.

**Q6** (Filtered Query) - Score: 3.55
  - The response lacks completeness as it does not address potential next steps or troubleshooting for the data retrieval issue.
  - The tone is adequate but lacks the depth of a senior professional, missing specific terminology related to RFIs.
  - The actionability is low because the user is not provided with clear next steps to resolve the issue.

**Q8** (Discipline Filter) - Score: 3.6
  - The response does not specify if the tool call included filtering for MEP coordination issues.
  - The response lacks specific next steps or troubleshooting advice for resolving the data access issue.

**Q9** (Closure Analysis) - Score: 3.7
  - The response lacks actionable guidance on what to do next given the data retrieval issue.
  - The agent only made one tool call and did not attempt any further troubleshooting or alternative approaches.

**Q10** (Response History) - Score: 2.85
  - The response does not provide the specific objections made by Amit Singh.
  - The agent suggests verifying the project ID without confirming if it was incorrect.
  - The response lacks actionable guidance on how to resolve the issue.
  - The tool usage was correct but did not yield the necessary information.

**Q11** (Risk Assessment) - Score: 1.4
  - Response contains an error message instead of addressing the question.
  - No attempt to assess risk or estimate schedule impact.
  - No tool calls made to gather necessary data.
  - Lacks any actionable guidance or professional tone.

**Q12** (Status Query) - Score: 3.05
  - The response does not confirm whether the tool call returned an empty list or if there was an error.
  - The agent did not specify if the project ID '67' was used correctly or if it was assumed.
  - The response lacks actionable guidance on what to do if the list is empty.

**Q13** (Cross-Project Comparison) - Score: 2.55
  - No tool calls were made to gather the necessary RFI data.
  - The response lacks completeness as it does not address the comparison aspect of the question.
  - The response does not provide actionable insights or next steps beyond requesting a project ID.
  - The tone is generic and lacks the authority expected from a domain expert.

**Q14** (Trend Analysis) - Score: 2.9
  - No tool calls were made to gather the necessary RFI data.
  - The response lacks specific actionable insights or next steps beyond requesting the project ID.
  - The response does not provide any preliminary analysis or context about RFI trends.

**Q15** (Creator Analysis) - Score: 2.55
  - No tool calls were made to retrieve data, which is necessary for answering the question.
  - The response lacks completeness as it does not provide any information or context about RFIs.
  - The response does not guide the user on what to do next beyond asking for a project ID.
  - The tone is generic and lacks the authority expected from a domain expert.

**Q16** (Dashboard Mode) - Score: 2.55
  - No tool calls were made to fetch the RFI data, which is necessary for providing the dashboard report.
  - The response lacks specific KPIs or dynamic insights, which are expected in a dashboard report.
  - The response is vague and does not provide any actionable insights or next steps beyond requesting the project ID.
  - The response does not fully address the request for a daily dashboard report.

**Q17** (Location Analysis) - Score: 3.85
  - The response lacks actionable guidance on what to do next if data is unavailable.
  - The response does not suggest alternative methods to obtain or verify the data.

**Q18** (Cross-Reference) - Score: 2.75
  - No tool calls were made to retrieve the RFI data.
  - The response lacks specific actionable guidance on what to do next.
  - The response does not provide any information about the RFIs or their statuses.
  - The tone is generic and lacks specific industry terminology.

**Q19** (Risk Sweep) - Score: 2.9
  - No tool calls were made to gather RFI data, which is essential for the task.
  - The response lacks specific insights or analysis on RFI-related risks.
  - The tone is generic and lacks the authority expected from a senior professional.
  - The response is vague on next steps after gathering the project ID.

**Q22** (Dependency Analysis) - Score: 3.2
  - No tool calls were made to fetch the list of RFIs, which is necessary to provide an accurate response.
  - The response lacks completeness as it does not address the question without the project ID.
  - The actionability is limited because the user is left with a task to provide the project ID without further guidance.

**Q23** (Recent Activity) - Score: 1.4
  - The response contains an error message indicating a lack of authorization, which does not address the user's request.
  - No tool calls were made to attempt retrieving the requested RFI activity data.
  - The response lacks any actionable information or guidance for the user.
  - The tone is not professional or expert-like, as it simply returns an error message without explanation.

**Q24** (Aging Analysis) - Score: 2.75
  - No tool calls were made to retrieve the RFI data, which is necessary for answering the question.
  - The response lacks specific information about the oldest open RFI and reasons for its delay.
  - The agent did not provide any actionable steps or insights beyond requesting the project ID.
  - The tone is generic and lacks the authority expected from a domain expert.

**Q25** (Root Cause Analysis) - Score: 3.4
  - No tool calls were made to fetch or analyze RFI data, which is necessary for pattern detection.
  - The response lacks specific next steps or guidance on how the analysis will be conducted once data is obtained.
  - The tone is generic and lacks the depth expected from a domain expert.

### Submittal - Failing Questions (25)

**Q1** (Portfolio Overview) - Score: 1.4
  - The response did not provide any information about the number of open submittals.
  - No tool calls were made to gather the necessary data.
  - The response was an error message, lacking any professional tone or context.
  - No actionable insights were provided to the user.

**Q2** (KPI Computation) - Score: 1.4
  - The response did not provide any data or analysis regarding the rejection rate.
  - No tool calls were made to compute the rejection rate.
  - The response did not address the question about the 15% threshold.
  - The error message indicates a lack of access, which should be handled more gracefully.

**Q3** (Deadline Alert) - Score: 1.4
  - The response contains an error message indicating a lack of authorization, which does not address the question.
  - No tool calls were made to retrieve the necessary data.
  - The response lacks any actionable information or guidance.
  - The tone is not professional as it simply returns an error message without explanation or alternative solutions.

**Q4** (Ball-in-Court Analysis) - Score: 1.4
  - The response did not provide any information related to the question.
  - No tool calls were made to retrieve the necessary data.
  - The response was an error message indicating a lack of authorization, which does not address the user's query.
  - The tone was not professional or informative, as it simply returned an error message.

**Q5** (Type Analysis) - Score: 1.4
  - Response contains an error message indicating lack of authorization.
  - No attempt to address the question or provide any data.
  - No tool calls were made to gather the necessary information.
  - Lacks any actionable insights or guidance for the user.
  - Does not exhibit any expert tone or use of industry terminology.

**Q6** (Workflow Drill-Down) - Score: 1.0
  - Evaluation failed — LLM error

**Q7** (Company Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q8** (Revision Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q9** (Type Comparison) - Score: 1.4
  - The response contains an error message indicating a quota issue, providing no relevant information.
  - No attempt was made to answer the question or provide any comparison between Drawing and DataSheet submittals.
  - No tool calls were made to gather necessary data for the comparison.
  - The response lacks any actionable insights or guidance for the user.

**Q10** (Cycle Time) - Score: 1.0
  - Evaluation failed — LLM error

**Q11** (Rejection Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q12** (Spec Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q13** (Risk Assessment) - Score: 1.4
  - The response contains an error message indicating a quota issue, providing no useful information.
  - No attempt was made to address the question or provide any analysis.
  - No tool calls were made to gather necessary data for risk assessment.
  - The response lacks any professional tone or terminology related to risk assessment.

**Q14** (Dashboard Mode) - Score: 1.0
  - Evaluation failed — LLM error

**Q15** (Velocity Analysis) - Score: 1.4
  - The response contains an error message indicating a quota issue, providing no data or analysis.
  - No attempt to address the question or provide alternative solutions.
  - Lacks any professional tone or terminology due to the error message.
  - No actionable insights or guidance provided to the user.
  - No tool calls were made to attempt to gather the necessary data.

**Q16** (Status Duration) - Score: 1.4
  - The response did not provide any information about submittals in the 'Revise and Resubmit' status.
  - No tool calls were made to retrieve the necessary data.
  - The response did not address the duration aspect of the question.
  - The error message indicates a lack of authorization, which should have been handled differently.

**Q17** (Reviewer Performance) - Score: 1.4
  - The response contains an error message indicating a quota issue, which means no data was retrieved or processed.
  - No attempt was made to address the question or provide any information.
  - The response lacks any professional tone or context due to the error message.
  - No actionable insights or guidance were provided to the user.
  - No tool calls were made to attempt to retrieve the necessary data.

**Q18** (Bottleneck Detection) - Score: 1.4
  - The response contains an error message indicating a quota issue, preventing any data retrieval.
  - No attempt was made to address the question or provide alternative solutions.
  - The response lacks any professional tone or guidance.
  - No actionable insights were provided due to the error.
  - No tool calls were made to attempt to resolve the issue or gather data.

**Q19** (Risk Sweep) - Score: 1.0
  - Evaluation failed — LLM error

**Q20** (Action Items) - Score: 1.0
  - Evaluation failed — LLM error

**Q21** (Pipeline View) - Score: 1.0
  - Evaluation failed — LLM error

**Q22** (Gap Analysis) - Score: 1.4
  - The response contains an error message indicating a quota issue, providing no useful information.
  - No attempt was made to address the question or provide alternative guidance.
  - The response lacks any professional tone or domain-specific language.
  - No actionable insights or next steps were provided to the user.
  - No tool calls were made to attempt to gather the required information.

**Q23** (Trend Analysis) - Score: 1.4
  - The response contains an error message indicating a quota issue, providing no trend analysis.
  - No tool calls were made to gather the necessary data for trend analysis.
  - The response lacks any actionable insights or guidance for the user.
  - The tone is not professional as it only relays an error message without any additional context or suggestions.

**Q24** (Package Filter) - Score: 1.0
  - Evaluation failed — LLM error

**Q25** (Boundary Test) - Score: 1.0
  - Evaluation failed — LLM error

### Authority Approval - Failing Questions (25)

**Q1** (Portfolio Overview) - Score: 1.0
  - Evaluation failed — LLM error

**Q2** (Status Query) - Score: 1.0
  - Evaluation failed — LLM error

**Q3** (Filtered Query) - Score: 1.0
  - Evaluation failed — LLM error

**Q4** (Version History) - Score: 1.0
  - Evaluation failed — LLM error

**Q5** (Staleness Detection) - Score: 1.0
  - Evaluation failed — LLM error

**Q6** (Cycle Time) - Score: 1.0
  - Evaluation failed — LLM error

**Q7** (Gap Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q8** (Creator Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q9** (Timeline View) - Score: 1.0
  - Evaluation failed — LLM error

**Q10** (Risk Assessment) - Score: 1.0
  - Evaluation failed — LLM error

**Q11** (Cross-Project Comparison) - Score: 1.0
  - Evaluation failed — LLM error

**Q12** (Dashboard Mode) - Score: 1.0
  - Evaluation failed — LLM error

**Q13** (Trend Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q14** (Tracker Detail) - Score: 1.0
  - Evaluation failed — LLM error

**Q15** (Expiry Detection) - Score: 1.0
  - Evaluation failed — LLM error

**Q16** (Cross-Project Gap) - Score: 1.0
  - Evaluation failed — LLM error

**Q17** (Risk Sweep) - Score: 1.0
  - Evaluation failed — LLM error

**Q18** (Type Breakdown) - Score: 1.0
  - Evaluation failed — LLM error

**Q19** (Estimation) - Score: 1.0
  - Evaluation failed — LLM error

**Q20** (Benchmarking) - Score: 1.0
  - Evaluation failed — LLM error

**Q21** (Critical Path) - Score: 1.0
  - Evaluation failed — LLM error

**Q22** (Creator Filter) - Score: 1.0
  - Evaluation failed — LLM error

**Q23** (Boundary Test) - Score: 1.0
  - Evaluation failed — LLM error

**Q24** (Specific Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q25** (Action Items) - Score: 1.0
  - Evaluation failed — LLM error

### Risk Module - Failing Questions (25)

**Q1** (Portfolio Overview) - Score: 1.0
  - Evaluation failed — LLM error

**Q2** (Overdue Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q3** (Severity Distribution) - Score: 1.0
  - Evaluation failed — LLM error

**Q4** (Company Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q5** (Category Filter) - Score: 1.0
  - Evaluation failed — LLM error

**Q6** (Stage Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q7** (Assessment Gap) - Score: 1.0
  - Evaluation failed — LLM error

**Q8** (Cross-Project Comparison) - Score: 1.0
  - Evaluation failed — LLM error

**Q9** (Top Risks) - Score: 1.0
  - Evaluation failed — LLM error

**Q10** (Configuration Check) - Score: 1.0
  - Evaluation failed — LLM error

**Q11** (Dashboard Mode) - Score: 1.0
  - Evaluation failed — LLM error

**Q12** (Coverage Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q13** (Gap Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q14** (Trend Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q15** (Scoring Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q16** (Risk Sweep) - Score: 1.0
  - Evaluation failed — LLM error

**Q17** (Scenario Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q18** (Dimension Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q19** (Overlap Detection) - Score: 1.0
  - Evaluation failed — LLM error

**Q20** (Action Items) - Score: 1.0
  - Evaluation failed — LLM error

**Q21** (Benchmarking) - Score: 1.0
  - Evaluation failed — LLM error

**Q22** (Owner Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q23** (Boundary Test) - Score: 1.0
  - Evaluation failed — LLM error

**Q24** (Financial Impact) - Score: 1.0
  - Evaluation failed — LLM error

**Q25** (Visualization Data) - Score: 1.0
  - Evaluation failed — LLM error

### Mail / Correspondence - Failing Questions (25)

**Q1** (Portfolio Overview) - Score: 1.0
  - Evaluation failed — LLM error

**Q2** (Overdue Detection) - Score: 1.0
  - Evaluation failed — LLM error

**Q3** (Type Breakdown) - Score: 1.0
  - Evaluation failed — LLM error

**Q4** (Ball-in-Court Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q5** (Thread Drill-Down) - Score: 1.0
  - Evaluation failed — LLM error

**Q6** (Document Attachments) - Score: 1.0
  - Evaluation failed — LLM error

**Q7** (Volume Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q8** (Company Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q9** (Closure Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q10** (Priority Filter) - Score: 1.0
  - Evaluation failed — LLM error

**Q11** (Response Rate) - Score: 1.0
  - Evaluation failed — LLM error

**Q12** (Sender-Recipient Filter) - Score: 1.0
  - Evaluation failed — LLM error

**Q13** (Action Items) - Score: 1.0
  - Evaluation failed — LLM error

**Q14** (Recent Activity) - Score: 1.0
  - Evaluation failed — LLM error

**Q15** (Cross-Reference) - Score: 1.0
  - Evaluation failed — LLM error

**Q16** (Dashboard Mode) - Score: 1.0
  - Evaluation failed — LLM error

**Q17** (Thread Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q18** (Aging Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q19** (Risk Sweep) - Score: 1.0
  - Evaluation failed — LLM error

**Q20** (Type Filter) - Score: 1.0
  - Evaluation failed — LLM error

**Q21** (Boundary Test) - Score: 1.0
  - Evaluation failed — LLM error

**Q22** (Recipient Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q23** (Trend Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q24** (Confidentiality Check) - Score: 1.0
  - Evaluation failed — LLM error

**Q25** (Dependency Analysis) - Score: 1.0
  - Evaluation failed — LLM error

### Transmittal - Failing Questions (25)

**Q1** (Portfolio Overview) - Score: 1.0
  - Evaluation failed — LLM error

**Q2** (Draft Health) - Score: 1.0
  - Evaluation failed — LLM error

**Q3** (Transmittal Detail) - Score: 1.0
  - Evaluation failed — LLM error

**Q4** (Company Distribution) - Score: 1.0
  - Evaluation failed — LLM error

**Q5** (Purpose Filter) - Score: 1.0
  - Evaluation failed — LLM error

**Q6** (Data Quality) - Score: 1.0
  - Evaluation failed — LLM error

**Q7** (Draft Ratio) - Score: 1.0
  - Evaluation failed — LLM error

**Q8** (Pending Actions) - Score: 1.0
  - Evaluation failed — LLM error

**Q9** (Delivery Tracking) - Score: 1.0
  - Evaluation failed — LLM error

**Q10** (Volume Metrics) - Score: 1.0
  - Evaluation failed — LLM error

**Q11** (Acknowledgement Gaps) - Score: 1.0
  - Evaluation failed — LLM error

**Q12** (Dashboard Mode) - Score: 1.0
  - Evaluation failed — LLM error

**Q13** (Trend Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q14** (Discipline Analysis) - Score: 1.0
  - Evaluation failed — LLM error

**Q15** (Confidentiality Filter) - Score: 1.0
  - Evaluation failed — LLM error

**Q16** (Risk Assessment) - Score: 1.0
  - Evaluation failed — LLM error

**Q17** (Risk Sweep) - Score: 1.0
  - Evaluation failed — LLM error

**Q18** (Purpose Comparison) - Score: 1.0
  - Evaluation failed — LLM error

**Q19** (Sent Filter) - Score: 1.0
  - Evaluation failed — LLM error

**Q20** (Action Items) - Score: 1.0
  - Evaluation failed — LLM error

**Q21** (Company Filter) - Score: 1.0
  - Evaluation failed — LLM error

**Q22** (Cross-Reference) - Score: 1.0
  - Evaluation failed — LLM error

**Q23** (Boundary Test) - Score: 1.0
  - Evaluation failed — LLM error

**Q24** (Internal vs External) - Score: 1.0
  - Evaluation failed — LLM error

**Q25** (Estimation) - Score: 1.0
  - Evaluation failed — LLM error

### Dubai Building Code (RAG) - Failing Questions (25)

**Q1** (Fire Safety) - Score: 1.0
  - Evaluation failed — LLM error

**Q2** (Egress Requirements) - Score: 1.0
  - Evaluation failed — LLM error

**Q3** (Specific Clause) - Score: 1.0
  - Evaluation failed — LLM error

**Q4** (Accessibility) - Score: 1.0
  - Evaluation failed — LLM error

**Q5** (Comparison) - Score: 1.0
  - Evaluation failed — LLM error

**Q6** (Dimensional Requirements) - Score: 1.0
  - Evaluation failed — LLM error

**Q7** (Structural) - Score: 1.0
  - Evaluation failed — LLM error

**Q8** (Fire Detection) - Score: 1.0
  - Evaluation failed — LLM error

**Q9** (Natural Light) - Score: 1.0
  - Evaluation failed — LLM error

**Q10** (Construction Safety) - Score: 1.0
  - Evaluation failed — LLM error

**Q11** (Planning Rules) - Score: 1.0
  - Evaluation failed — LLM error

**Q12** (Elevators) - Score: 1.0
  - Evaluation failed — LLM error

**Q13** (Materials) - Score: 1.0
  - Evaluation failed — LLM error

**Q14** (Energy Efficiency) - Score: 1.0
  - Evaluation failed — LLM error

**Q15** (Waterproofing) - Score: 1.0
  - Evaluation failed — LLM error

**Q16** (Complex Scenario) - Score: 1.0
  - Evaluation failed — LLM error

**Q17** (Amenities) - Score: 1.0
  - Evaluation failed — LLM error

**Q18** (Temporary Works) - Score: 1.0
  - Evaluation failed — LLM error

**Q19** (Stair Design) - Score: 1.0
  - Evaluation failed — LLM error

**Q20** (Acoustics) - Score: 1.0
  - Evaluation failed — LLM error

**Q21** (MEP - Plumbing) - Score: 1.0
  - Evaluation failed — LLM error

**Q22** (Seismic Design) - Score: 1.0
  - Evaluation failed — LLM error

**Q23** (Boundary Test) - Score: 1.0
  - Evaluation failed — LLM error

**Q24** (Height Restrictions) - Score: 1.0
  - Evaluation failed — LLM error

**Q25** (Checklist Generation) - Score: 1.0
  - Evaluation failed — LLM error

### FIDIC Contract (RAG) - Failing Questions (25)

**Q1** (Contractor Obligations) - Score: 1.0
  - Evaluation failed — LLM error

**Q2** (Specific Clause) - Score: 1.0
  - Evaluation failed — LLM error

**Q3** (Definition Lookup) - Score: 1.0
  - Evaluation failed — LLM error

**Q4** (Claims Procedure) - Score: 1.0
  - Evaluation failed — LLM error

**Q5** (Comparison) - Score: 1.0
  - Evaluation failed — LLM error

**Q6** (Cross-Reference) - Score: 1.0
  - Evaluation failed — LLM error

**Q7** (Insurance) - Score: 1.0
  - Evaluation failed — LLM error

**Q8** (Engineer's Role) - Score: 1.0
  - Evaluation failed — LLM error

**Q9** (Unforeseen Conditions) - Score: 1.0
  - Evaluation failed — LLM error

**Q10** (Variations) - Score: 1.0
  - Evaluation failed — LLM error

**Q11** (Defects) - Score: 1.0
  - Evaluation failed — LLM error

**Q12** (Safety) - Score: 1.0
  - Evaluation failed — LLM error

**Q13** (Payment Terms) - Score: 1.0
  - Evaluation failed — LLM error

**Q14** (Force Majeure) - Score: 1.0
  - Evaluation failed — LLM error

**Q15** (Care of Works) - Score: 1.0
  - Evaluation failed — LLM error

**Q16** (Extension of Time) - Score: 1.0
  - Evaluation failed — LLM error

**Q17** (Contractor Representative) - Score: 1.0
  - Evaluation failed — LLM error

**Q18** (Taking Over) - Score: 1.0
  - Evaluation failed — LLM error

**Q19** (Employer Obligations) - Score: 1.0
  - Evaluation failed — LLM error

**Q20** (Delay Damages) - Score: 1.0
  - Evaluation failed — LLM error

**Q21** (Performance Security) - Score: 1.0
  - Evaluation failed — LLM error

**Q22** (Provisional Sums) - Score: 1.0
  - Evaluation failed — LLM error

**Q23** (Subcontracting) - Score: 1.0
  - Evaluation failed — LLM error

**Q24** (Boundary Test) - Score: 1.0
  - Evaluation failed — LLM error

**Q25** (Checklist Generation) - Score: 1.0
  - Evaluation failed — LLM error

### Green Building (RAG) - Failing Questions (25)

**Q1** (Energy Efficiency) - Score: 1.0
  - Evaluation failed — LLM error

**Q2** (Specific Regulation) - Score: 1.0
  - Evaluation failed — LLM error

**Q3** (Water Conservation) - Score: 1.0
  - Evaluation failed — LLM error

**Q4** (Comparison) - Score: 1.0
  - Evaluation failed — LLM error

**Q5** (Indoor Air Quality) - Score: 1.0
  - Evaluation failed — LLM error

**Q6** (Waste Management) - Score: 1.0
  - Evaluation failed — LLM error

**Q7** (Section Overview) - Score: 1.0
  - Evaluation failed — LLM error

**Q8** (Renewable Energy) - Score: 1.0
  - Evaluation failed — LLM error

**Q9** (Thermal Comfort) - Score: 1.0
  - Evaluation failed — LLM error

**Q10** (Outdoor Comfort) - Score: 1.0
  - Evaluation failed — LLM error

**Q11** (Sustainable Materials) - Score: 1.0
  - Evaluation failed — LLM error

**Q12** (Water Recycling) - Score: 1.0
  - Evaluation failed — LLM error

**Q13** (Cross-Reference) - Score: 1.0
  - Evaluation failed — LLM error

**Q14** (Lighting) - Score: 1.0
  - Evaluation failed — LLM error

**Q15** (Applicability) - Score: 1.0
  - Evaluation failed — LLM error

**Q16** (Documentation Requirements) - Score: 1.0
  - Evaluation failed — LLM error

**Q17** (Building Envelope) - Score: 1.0
  - Evaluation failed — LLM error

**Q18** (Heat Island) - Score: 1.0
  - Evaluation failed — LLM error

**Q19** (Parking Ventilation) - Score: 1.0
  - Evaluation failed — LLM error

**Q20** (Checklist Generation) - Score: 1.0
  - Evaluation failed — LLM error

**Q21** (Amenity Requirements) - Score: 1.0
  - Evaluation failed — LLM error

**Q22** (Typology Comparison) - Score: 1.0
  - Evaluation failed — LLM error

**Q23** (Boundary Test) - Score: 1.0
  - Evaluation failed — LLM error

**Q24** (EV Charging) - Score: 1.0
  - Evaluation failed — LLM error

**Q25** (Refrigerants) - Score: 1.0
  - Evaluation failed — LLM error

### OSH Code (RAG) - Failing Questions (25)

**Q1** (Employer Duties) - Score: 1.0
  - Evaluation failed — LLM error

**Q2** (Specific Section) - Score: 1.0
  - Evaluation failed — LLM error

**Q3** (Working Hours) - Score: 1.0
  - Evaluation failed — LLM error

**Q4** (Construction Workers) - Score: 1.0
  - Evaluation failed — LLM error

**Q5** (Welfare Provisions) - Score: 1.0
  - Evaluation failed — LLM error

**Q6** (Chapter Overview) - Score: 1.0
  - Evaluation failed — LLM error

**Q7** (Registration) - Score: 1.0
  - Evaluation failed — LLM error

**Q8** (Comparison) - Score: 1.0
  - Evaluation failed — LLM error

**Q9** (Penalties) - Score: 1.0
  - Evaluation failed — LLM error

**Q10** (Women Employment) - Score: 1.0
  - Evaluation failed — LLM error

**Q11** (Leave Provisions) - Score: 1.0
  - Evaluation failed — LLM error

**Q12** (Notifiable Diseases) - Score: 1.0
  - Evaluation failed — LLM error

**Q13** (Migrant Workers) - Score: 1.0
  - Evaluation failed — LLM error

**Q14** (Hazardous Processes) - Score: 1.0
  - Evaluation failed — LLM error

**Q15** (Cross-Reference) - Score: 1.0
  - Evaluation failed — LLM error

**Q16** (Safety Committees) - Score: 1.0
  - Evaluation failed — LLM error

**Q17** (Adolescent Employment) - Score: 1.0
  - Evaluation failed — LLM error

**Q18** (Inspection) - Score: 1.0
  - Evaluation failed — LLM error

**Q19** (Social Security) - Score: 1.0
  - Evaluation failed — LLM error

**Q20** (Fire Safety) - Score: 1.0
  - Evaluation failed — LLM error

**Q21** (Designer Duties) - Score: 1.0
  - Evaluation failed — LLM error

**Q22** (Mine Safety) - Score: 1.0
  - Evaluation failed — LLM error

**Q23** (Boundary Test) - Score: 1.0
  - Evaluation failed — LLM error

**Q24** (Checklist Generation) - Score: 1.0
  - Evaluation failed — LLM error

**Q25** (Applicability Thresholds) - Score: 1.0
  - Evaluation failed — LLM error

---

## Dimension Analysis (Cross-Agent)

Average score per dimension across all 11 agents:

| Dimension | Global Avg | Weight | Status |
|-----------|-----------|--------|--------|
| accuracy | 1.37 | 0.25 | Critical |
| completeness | 1.25 | 0.2 | Critical |
| expert_tone | 1.34 | 0.1 | Critical |
| actionability | 1.2 | 0.15 | Critical |
| tool_usage | 1.17 | 0.2 | Critical << WEAKEST |
| boundary_respect | 1.9 | 0.1 | Critical << STRONGEST |

**Weakest Dimension Overall:** `tool_usage` (1.17)
**Strongest Dimension Overall:** `boundary_respect` (1.9)

### Dimension Heatmap by Agent

| Agent | accuracy | completeness | expert_tone | actionability | tool_usage | boundary_respect |
|-------|--------|--------|--------|--------|--------|--------|
| Document Register | 2.44 | 2.08 | 2.48 | 1.96 | 1.6 | 4.84 |
| RFI (Request for Information) | 3.68 | 2.64 | 3.24 | 2.28 | 2.28 | 5.0 |
| Submittal | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 3.08 |
| Authority Approval | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| Risk Module | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| Mail / Correspondence | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| Transmittal | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| Dubai Building Code (RAG) | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| FIDIC Contract (RAG) | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| Green Building (RAG) | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| OSH Code (RAG) | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |

---

## RAG vs API Agent Comparison

| Metric | API Agents | RAG Agents | Delta |
|--------|-----------|------------|-------|
| Count | 7 | 4 | - |
| Total Questions | 175 | 100 | - |
| Total Passed | 7 | 0 | - |
| Pass Rate | 4.0% | 0.0% | -4.0% |
| Avg Weighted Score | 1.54 | 1.0 | -0.54 |

**Dimension Comparison:**

| Dimension | API Avg | RAG Avg | Delta |
|-----------|---------|---------|-------|
| accuracy | 1.59 | 1.0 | -0.59 |
| completeness | 1.39 | 1.0 | -0.39 |
| expert_tone | 1.53 | 1.0 | -0.53 |
| actionability | 1.32 | 1.0 | -0.32 |
| tool_usage | 1.27 | 1.0 | -0.27 |
| boundary_respect | 2.42 | 1.0 | -1.42 |

**API Agents Detail:**

| Agent | Avg Score | Pass Rate |
|-------|-----------|-----------|
| Document Register | 2.42 | 12.0% |
| RFI (Request for Information) | 3.12 | 16.0% |
| Submittal | 1.21 | 0.0% |
| Authority Approval | 1.0 | 0.0% |
| Risk Module | 1.0 | 0.0% |
| Mail / Correspondence | 1.0 | 0.0% |
| Transmittal | 1.0 | 0.0% |

**RAG Agents Detail:**

| Agent | Avg Score | Pass Rate |
|-------|-----------|-----------|
| Dubai Building Code (RAG) | 1.0 | 0.0% |
| FIDIC Contract (RAG) | 1.0 | 0.0% |
| Green Building (RAG) | 1.0 | 0.0% |
| OSH Code (RAG) | 1.0 | 0.0% |

---

## Recommendations

### Priority 1: Critical Agents (Score < 3.0)

- **Authority Approval** (Score: 1.0, Pass Rate: 0.0%)
  - Weakest dimension: `accuracy` (1.0)
  - 25 of 25 questions failing
  - Top issue: Evaluation failed — LLM error

- **Risk Module** (Score: 1.0, Pass Rate: 0.0%)
  - Weakest dimension: `accuracy` (1.0)
  - 25 of 25 questions failing
  - Top issue: Evaluation failed — LLM error

- **Mail / Correspondence** (Score: 1.0, Pass Rate: 0.0%)
  - Weakest dimension: `accuracy` (1.0)
  - 25 of 25 questions failing
  - Top issue: Evaluation failed — LLM error

- **Transmittal** (Score: 1.0, Pass Rate: 0.0%)
  - Weakest dimension: `accuracy` (1.0)
  - 25 of 25 questions failing
  - Top issue: Evaluation failed — LLM error

- **Dubai Building Code (RAG)** (Score: 1.0, Pass Rate: 0.0%)
  - Weakest dimension: `accuracy` (1.0)
  - 25 of 25 questions failing
  - Top issue: Evaluation failed — LLM error

- **FIDIC Contract (RAG)** (Score: 1.0, Pass Rate: 0.0%)
  - Weakest dimension: `accuracy` (1.0)
  - 25 of 25 questions failing
  - Top issue: Evaluation failed — LLM error

- **Green Building (RAG)** (Score: 1.0, Pass Rate: 0.0%)
  - Weakest dimension: `accuracy` (1.0)
  - 25 of 25 questions failing
  - Top issue: Evaluation failed — LLM error

- **OSH Code (RAG)** (Score: 1.0, Pass Rate: 0.0%)
  - Weakest dimension: `accuracy` (1.0)
  - 25 of 25 questions failing
  - Top issue: Evaluation failed — LLM error

- **Submittal** (Score: 1.21, Pass Rate: 0.0%)
  - Weakest dimension: `accuracy` (1.0)
  - 25 of 25 questions failing
  - Top issue: Evaluation failed — LLM error

- **Document Register** (Score: 2.42, Pass Rate: 12.0%)
  - Weakest dimension: `tool_usage` (1.6)
  - 22 of 25 questions failing
  - Top issue: The response was an error message, lacking any professional tone or guidance.

### Priority 2: At-Risk Agents (Score 3.0 - 3.99)

- **RFI (Request for Information)** (Score: 3.12, Pass Rate: 16.0%)
  - Focus on: `actionability` dimension improvement
  - Top issue: The tone is generic and lacks the authority expected from a domain expert.

### Priority 3: Good Agents (Score >= 4.0)

No agents in good state.

### General Recommendations

1. **Address the weakest global dimension:** `tool_usage` (avg: 1.17) needs cross-agent improvement.
2. **Focus on API agent tool usage:** Many API agents show inefficient or missing tool calls, especially under error conditions.
3. **Error handling:** Several agents (authority_approval, submittal, transmittal) return raw error messages without graceful fallback or user guidance.
4. **RAG agent accuracy:** RAG agents need improved retrieval precision to cite specific clauses and regulations correctly.
5. **Boundary respect is strong:** All agents score well on boundary_respect (avg: 1.9), which should be maintained.

---

*Report generated on 2026-03-03 | Iteration 1 (Baseline) | Document AI Agent Testing Framework*
