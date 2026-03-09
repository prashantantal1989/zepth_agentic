# Document AI Agent Regression Report

**Date:** 2026-03-03
**Iteration:** 1 (Baseline)
**Project ID:** 36 | **Client ID:** 1552

---

## Overview

This is the **Iteration 1 baseline** regression report for all 11 Document AI agents.
As the first iteration, there are no previous results to compare against.
This report establishes the baseline metrics that future iterations will be measured against.

---

## Pass/Fail Rates Per Agent

| # | Agent | Type | Tested | Passed | Failed | Pass Rate | Avg Score | Status |
|---|-------|------|--------|--------|--------|-----------|-----------|--------|
| 1 | Document Register | API | 25 | 3 | 22 | 12.0% | 2.42 | CRITICAL |
| 2 | RFI (Request for Information) | API | 25 | 4 | 21 | 16.0% | 3.12 | CRITICAL |
| 3 | Submittal | API | 25 | 0 | 25 | 0.0% | 1.21 | CRITICAL |
| 4 | Authority Approval | API | 25 | 0 | 25 | 0.0% | 1.0 | CRITICAL |
| 5 | Risk Module | API | 25 | 0 | 25 | 0.0% | 1.0 | CRITICAL |
| 6 | Mail / Correspondence | API | 25 | 0 | 25 | 0.0% | 1.0 | CRITICAL |
| 7 | Transmittal | API | 25 | 0 | 25 | 0.0% | 1.0 | CRITICAL |
| 8 | Dubai Building Code (RAG) | RAG | 25 | 0 | 25 | 0.0% | 1.0 | CRITICAL |
| 9 | FIDIC Contract (RAG) | RAG | 25 | 0 | 25 | 0.0% | 1.0 | CRITICAL |
| 10 | Green Building (RAG) | RAG | 25 | 0 | 25 | 0.0% | 1.0 | CRITICAL |
| 11 | OSH Code (RAG) | RAG | 25 | 0 | 25 | 0.0% | 1.0 | CRITICAL |
| | **TOTAL** | | **275** | **7** | **268** | **2.5%** | **1.34** | |

---

## Key Risk Areas

### 1. Agents with Critical Pass Rate (<50%)

- **Document Register**: 12.0% pass rate, avg score 2.42
  - 22 questions failing out of 25
  - Weakest dimension: `tool_usage` (1.6)
  - Root cause: The response was an error message, lacking any professional tone or guidance.

- **RFI (Request for Information)**: 16.0% pass rate, avg score 3.12
  - 21 questions failing out of 25
  - Weakest dimension: `actionability` (2.28)
  - Root cause: The tone is generic and lacks the authority expected from a domain expert.

- **Submittal**: 0.0% pass rate, avg score 1.21
  - 25 questions failing out of 25
  - Weakest dimension: `accuracy` (1.0)
  - Root cause: Evaluation failed — LLM error

- **Authority Approval**: 0.0% pass rate, avg score 1.0
  - 25 questions failing out of 25
  - Weakest dimension: `accuracy` (1.0)
  - Root cause: Evaluation failed — LLM error

- **Risk Module**: 0.0% pass rate, avg score 1.0
  - 25 questions failing out of 25
  - Weakest dimension: `accuracy` (1.0)
  - Root cause: Evaluation failed — LLM error

- **Mail / Correspondence**: 0.0% pass rate, avg score 1.0
  - 25 questions failing out of 25
  - Weakest dimension: `accuracy` (1.0)
  - Root cause: Evaluation failed — LLM error

- **Transmittal**: 0.0% pass rate, avg score 1.0
  - 25 questions failing out of 25
  - Weakest dimension: `accuracy` (1.0)
  - Root cause: Evaluation failed — LLM error

- **Dubai Building Code (RAG)**: 0.0% pass rate, avg score 1.0
  - 25 questions failing out of 25
  - Weakest dimension: `accuracy` (1.0)
  - Root cause: Evaluation failed — LLM error

- **FIDIC Contract (RAG)**: 0.0% pass rate, avg score 1.0
  - 25 questions failing out of 25
  - Weakest dimension: `accuracy` (1.0)
  - Root cause: Evaluation failed — LLM error

- **Green Building (RAG)**: 0.0% pass rate, avg score 1.0
  - 25 questions failing out of 25
  - Weakest dimension: `accuracy` (1.0)
  - Root cause: Evaluation failed — LLM error

- **OSH Code (RAG)**: 0.0% pass rate, avg score 1.0
  - 25 questions failing out of 25
  - Weakest dimension: `accuracy` (1.0)
  - Root cause: Evaluation failed — LLM error

### 2. Dimension-Level Risk Areas

- **tool_usage** (global avg: 1.17): Below 3.5 threshold across multiple agents
  - Submittal: 1.0
  - Authority Approval: 1.0
  - Risk Module: 1.0

- **actionability** (global avg: 1.2): Below 3.5 threshold across multiple agents
  - Submittal: 1.0
  - Authority Approval: 1.0
  - Risk Module: 1.0

- **completeness** (global avg: 1.25): Below 3.5 threshold across multiple agents
  - Submittal: 1.0
  - Authority Approval: 1.0
  - Risk Module: 1.0

- **expert_tone** (global avg: 1.34): Below 3.5 threshold across multiple agents
  - Submittal: 1.0
  - Authority Approval: 1.0
  - Risk Module: 1.0

- **accuracy** (global avg: 1.37): Below 3.5 threshold across multiple agents
  - Submittal: 1.0
  - Authority Approval: 1.0
  - Risk Module: 1.0

- **boundary_respect** (global avg: 1.9): Below 3.5 threshold across multiple agents
  - Authority Approval: 1.0
  - Risk Module: 1.0
  - Mail / Correspondence: 1.0

### 3. Agents with Systematic Failures

- **Document Register**: 12 questions scored <= 1.5 (near-zero performance)
  - Likely cause: API connectivity issues, subscription errors, or missing tool implementations

- **Submittal**: 25 questions scored <= 1.5 (near-zero performance)
  - Likely cause: API connectivity issues, subscription errors, or missing tool implementations

- **Authority Approval**: 25 questions scored <= 1.5 (near-zero performance)
  - Likely cause: API connectivity issues, subscription errors, or missing tool implementations

- **Risk Module**: 25 questions scored <= 1.5 (near-zero performance)
  - Likely cause: API connectivity issues, subscription errors, or missing tool implementations

- **Mail / Correspondence**: 25 questions scored <= 1.5 (near-zero performance)
  - Likely cause: API connectivity issues, subscription errors, or missing tool implementations

- **Transmittal**: 25 questions scored <= 1.5 (near-zero performance)
  - Likely cause: API connectivity issues, subscription errors, or missing tool implementations

- **Dubai Building Code (RAG)**: 25 questions scored <= 1.5 (near-zero performance)
  - Likely cause: API connectivity issues, subscription errors, or missing tool implementations

- **FIDIC Contract (RAG)**: 25 questions scored <= 1.5 (near-zero performance)
  - Likely cause: API connectivity issues, subscription errors, or missing tool implementations

- **Green Building (RAG)**: 25 questions scored <= 1.5 (near-zero performance)
  - Likely cause: API connectivity issues, subscription errors, or missing tool implementations

- **OSH Code (RAG)**: 25 questions scored <= 1.5 (near-zero performance)
  - Likely cause: API connectivity issues, subscription errors, or missing tool implementations

### 4. Tool Usage Gaps

- **Document Register**: Tool usage avg = 1.6
  - Questions with 0 tool calls that failed: 21

- **RFI (Request for Information)**: Tool usage avg = 2.28
  - Questions with 0 tool calls that failed: 12

- **Submittal**: Tool usage avg = 1.0
  - Questions with 0 tool calls that failed: 25

- **Authority Approval**: Tool usage avg = 1.0
  - Questions with 0 tool calls that failed: 25

- **Risk Module**: Tool usage avg = 1.0
  - Questions with 0 tool calls that failed: 25

- **Mail / Correspondence**: Tool usage avg = 1.0
  - Questions with 0 tool calls that failed: 25

- **Transmittal**: Tool usage avg = 1.0
  - Questions with 0 tool calls that failed: 25

- **Dubai Building Code (RAG)**: Tool usage avg = 1.0
  - Questions with 0 tool calls that failed: 25

- **FIDIC Contract (RAG)**: Tool usage avg = 1.0
  - Questions with 0 tool calls that failed: 25

- **Green Building (RAG)**: Tool usage avg = 1.0
  - Questions with 0 tool calls that failed: 25

- **OSH Code (RAG)**: Tool usage avg = 1.0
  - Questions with 0 tool calls that failed: 25

---

## Optimization Priority

Agents ranked by optimization urgency (lowest score first):

| Priority | Agent | Score | Pass Rate | Primary Action |
|----------|-------|-------|-----------|----------------|
| 1 | Authority Approval | 1.0 | 0.0% | Fix API/connectivity errors; implement error handling |
| 2 | Risk Module | 1.0 | 0.0% | Fix API/connectivity errors; implement error handling |
| 3 | Mail / Correspondence | 1.0 | 0.0% | Fix API/connectivity errors; implement error handling |
| 4 | Transmittal | 1.0 | 0.0% | Fix API/connectivity errors; implement error handling |
| 5 | Dubai Building Code (RAG) | 1.0 | 0.0% | Fix API/connectivity errors; implement error handling |
| 6 | FIDIC Contract (RAG) | 1.0 | 0.0% | Fix API/connectivity errors; implement error handling |
| 7 | Green Building (RAG) | 1.0 | 0.0% | Fix API/connectivity errors; implement error handling |
| 8 | OSH Code (RAG) | 1.0 | 0.0% | Fix API/connectivity errors; implement error handling |
| 9 | Submittal | 1.21 | 0.0% | Fix API/connectivity errors; implement error handling |
| 10 | Document Register | 2.42 | 12.0% | Improve tool usage and data accuracy |
| 11 | RFI (Request for Information) | 3.12 | 16.0% | Improve actionability dimension |

---

## Baseline Metrics (for Future Regression Comparison)

The following metrics are established as the Iteration 1 baseline:

```json
{
  "iteration": 1,
  "date": "2026-03-03",
  "grand_totals": {
    "total_questions": 275,
    "total_passed": 7,
    "total_failed": 268,
    "grand_pass_rate": 2.5,
    "grand_avg_score": 1.34
  },
  "dimension_baselines": {
    "accuracy": 1.37,
    "completeness": 1.25,
    "expert_tone": 1.34,
    "actionability": 1.2,
    "tool_usage": 1.17,
    "boundary_respect": 1.9
  },
  "per_agent_baselines": {
    "doc_register": {
      "avg_score": 2.42,
      "pass_rate": 12.0,
      "weakest_dim": "tool_usage"
    },
    "rfi": {
      "avg_score": 3.12,
      "pass_rate": 16.0,
      "weakest_dim": "actionability"
    },
    "submittal": {
      "avg_score": 1.21,
      "pass_rate": 0.0,
      "weakest_dim": "accuracy"
    },
    "authority_approval": {
      "avg_score": 1.0,
      "pass_rate": 0.0,
      "weakest_dim": "accuracy"
    },
    "risk_module": {
      "avg_score": 1.0,
      "pass_rate": 0.0,
      "weakest_dim": "accuracy"
    },
    "mail": {
      "avg_score": 1.0,
      "pass_rate": 0.0,
      "weakest_dim": "accuracy"
    },
    "transmittal": {
      "avg_score": 1.0,
      "pass_rate": 0.0,
      "weakest_dim": "accuracy"
    },
    "dubai_building_code": {
      "avg_score": 1.0,
      "pass_rate": 0.0,
      "weakest_dim": "accuracy"
    },
    "fidic_contract": {
      "avg_score": 1.0,
      "pass_rate": 0.0,
      "weakest_dim": "accuracy"
    },
    "green_building": {
      "avg_score": 1.0,
      "pass_rate": 0.0,
      "weakest_dim": "accuracy"
    },
    "osh_code": {
      "avg_score": 1.0,
      "pass_rate": 0.0,
      "weakest_dim": "accuracy"
    }
  }
}
```

---

## Iteration History

| Iteration | Date | Pass Rate | Avg Score | Notes |
|-----------|------|-----------|-----------|-------|
| 1 | 2026-03-03 | 2.5% | 1.34 | Baseline - initial test run |

---

*Regression report generated on 2026-03-03 | Iteration 1 (Baseline) | Document AI Agent Testing Framework*
