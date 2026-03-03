# Document AI Agent Regression Report

**Date:** 2026-03-02
**Iteration:** 1 (Baseline)
**Project ID:** 67 | **Client ID:** 1

---

## Overview

This is the **Iteration 1 baseline** regression report for all 11 Document AI agents.
As the first iteration, there are no previous results to compare against.
This report establishes the baseline metrics that future iterations will be measured against.

---

## Pass/Fail Rates Per Agent

| # | Agent | Type | Tested | Passed | Failed | Pass Rate | Avg Score | Status |
|---|-------|------|--------|--------|--------|-----------|-----------|--------|
| 1 | Document Register | API | 25 | 12 | 13 | 48.0% | 3.7 | AT RISK |
| 2 | RFI (Request for Information) | API | 25 | 9 | 16 | 36.0% | 3.89 | CRITICAL |
| 3 | Submittal | API | 25 | 8 | 17 | 32.0% | 3.59 | CRITICAL |
| 4 | Authority Approval | API | 25 | 2 | 23 | 8.0% | 2.07 | CRITICAL |
| 5 | Risk Module | API | 25 | 15 | 10 | 60.0% | 4.06 | MONITOR |
| 6 | Mail / Correspondence | API | 25 | 12 | 13 | 48.0% | 3.89 | AT RISK |
| 7 | Transmittal | API | 25 | 10 | 15 | 40.0% | 3.91 | AT RISK |
| 8 | Dubai Building Code (RAG) | RAG | 25 | 14 | 11 | 56.0% | 4.22 | AT RISK |
| 9 | FIDIC Contract (RAG) | RAG | 25 | 19 | 6 | 76.0% | 4.43 | MONITOR |
| 10 | Green Building (RAG) | RAG | 25 | 12 | 13 | 48.0% | 3.98 | AT RISK |
| 11 | OSH Code (RAG) | RAG | 25 | 19 | 6 | 76.0% | 4.41 | MONITOR |
| | **TOTAL** | | **275** | **132** | **143** | **48.0%** | **3.83** | |

---

## Key Risk Areas

### 1. Agents with Critical Pass Rate (<50%)

- **Document Register**: 48.0% pass rate, avg score 3.7
  - 13 questions failing out of 25
  - Weakest dimension: `actionability` (2.92)
  - Root cause: The response lacks detailed status information for the documents, which is a key part of the request.

- **RFI (Request for Information)**: 36.0% pass rate, avg score 3.89
  - 16 questions failing out of 25
  - Weakest dimension: `actionability` (3.48)
  - Root cause: The total counts of open and overdue RFIs are incorrect; they should be 10 each, but the breakdown suggests otherwise.

- **Submittal**: 32.0% pass rate, avg score 3.59
  - 17 questions failing out of 25
  - Weakest dimension: `actionability` (3.12)
  - Root cause: The response contains an error message indicating a lack of subscription, which does not provide any useful information to the user.

- **Authority Approval**: 8.0% pass rate, avg score 2.07
  - 23 questions failing out of 25
  - Weakest dimension: `tool_usage` (1.32)
  - Root cause: The response lacks any actionable insights or guidance for the user.

- **Mail / Correspondence**: 48.0% pass rate, avg score 3.89
  - 13 questions failing out of 25
  - Weakest dimension: `actionability` (3.28)
  - Root cause: The response lacks a professional tone and reads more like a generic assistant.

- **Transmittal**: 40.0% pass rate, avg score 3.91
  - 15 questions failing out of 25
  - Weakest dimension: `actionability` (3.36)
  - Root cause: The response contains an error message indicating a lack of subscription, which does not provide any data or insights.

- **Green Building (RAG)**: 48.0% pass rate, avg score 3.98
  - 13 questions failing out of 25
  - Weakest dimension: `accuracy` (3.4)
  - Root cause: The tool usage could have included more specific parameters to ensure the most relevant data was retrieved.

### 2. Dimension-Level Risk Areas

- **actionability** (global avg: 3.3): Below 3.5 threshold across multiple agents
  - Authority Approval: 1.68
  - Document Register: 2.92
  - Submittal: 3.12

### 3. Agents with Systematic Failures

- **Authority Approval**: 19 questions scored <= 1.5 (near-zero performance)
  - Likely cause: API connectivity issues, subscription errors, or missing tool implementations

### 4. Tool Usage Gaps

- **Authority Approval**: Tool usage avg = 1.32
  - Questions with 0 tool calls that failed: 23

---

## Optimization Priority

Agents ranked by optimization urgency (lowest score first):

| Priority | Agent | Score | Pass Rate | Primary Action |
|----------|-------|-------|-----------|----------------|
| 1 | Authority Approval | 2.07 | 8.0% | Improve tool usage and data accuracy |
| 2 | Submittal | 3.59 | 32.0% | Improve actionability dimension |
| 3 | Document Register | 3.7 | 48.0% | Improve actionability dimension |
| 4 | RFI (Request for Information) | 3.89 | 36.0% | Improve actionability dimension |
| 5 | Mail / Correspondence | 3.89 | 48.0% | Improve actionability dimension |
| 6 | Transmittal | 3.91 | 40.0% | Improve actionability dimension |
| 7 | Green Building (RAG) | 3.98 | 48.0% | Improve accuracy dimension |
| 8 | Risk Module | 4.06 | 60.0% | Fine-tune for edge cases |
| 9 | Dubai Building Code (RAG) | 4.22 | 56.0% | Fine-tune for edge cases |
| 10 | OSH Code (RAG) | 4.41 | 76.0% | Fine-tune for edge cases |
| 11 | FIDIC Contract (RAG) | 4.43 | 76.0% | Fine-tune for edge cases |

---

## Baseline Metrics (for Future Regression Comparison)

The following metrics are established as the Iteration 1 baseline:

```json
{
  "iteration": 1,
  "date": "2026-03-02",
  "grand_totals": {
    "total_questions": 275,
    "total_passed": 132,
    "total_failed": 143,
    "grand_pass_rate": 48.0,
    "grand_avg_score": 3.83
  },
  "dimension_baselines": {
    "accuracy": 3.68,
    "completeness": 3.77,
    "expert_tone": 4.17,
    "actionability": 3.3,
    "tool_usage": 3.59,
    "boundary_respect": 4.99
  },
  "per_agent_baselines": {
    "doc_register": {
      "avg_score": 3.7,
      "pass_rate": 48.0,
      "weakest_dim": "actionability"
    },
    "rfi": {
      "avg_score": 3.89,
      "pass_rate": 36.0,
      "weakest_dim": "actionability"
    },
    "submittal": {
      "avg_score": 3.59,
      "pass_rate": 32.0,
      "weakest_dim": "actionability"
    },
    "authority_approval": {
      "avg_score": 2.07,
      "pass_rate": 8.0,
      "weakest_dim": "tool_usage"
    },
    "risk_module": {
      "avg_score": 4.06,
      "pass_rate": 60.0,
      "weakest_dim": "actionability"
    },
    "mail": {
      "avg_score": 3.89,
      "pass_rate": 48.0,
      "weakest_dim": "actionability"
    },
    "transmittal": {
      "avg_score": 3.91,
      "pass_rate": 40.0,
      "weakest_dim": "actionability"
    },
    "dubai_building_code": {
      "avg_score": 4.22,
      "pass_rate": 56.0,
      "weakest_dim": "accuracy"
    },
    "fidic_contract": {
      "avg_score": 4.43,
      "pass_rate": 76.0,
      "weakest_dim": "tool_usage"
    },
    "green_building": {
      "avg_score": 3.98,
      "pass_rate": 48.0,
      "weakest_dim": "accuracy"
    },
    "osh_code": {
      "avg_score": 4.41,
      "pass_rate": 76.0,
      "weakest_dim": "actionability"
    }
  }
}
```

---

## Iteration History

| Iteration | Date | Pass Rate | Avg Score | Notes |
|-----------|------|-----------|-----------|-------|
| 1 | 2026-03-02 | 48.0% | 3.83 | Baseline - initial test run |

---

*Regression report generated on 2026-03-02 | Iteration 1 (Baseline) | Document AI Agent Testing Framework*
