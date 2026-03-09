# Risk Module — Test Results

**Date:** 2026-03-03 | **Project ID:** 36 | **Client ID:** 1552 | **User ID:** 108

## Summary

| Metric | Value |
|--------|-------|
| Questions Tested | 25 |
| Passed | 0 |
| Failed | 25 |
| Pass Rate | 0.0% |
| Avg Score | 1.00 / 5.00 |

## Run Command

```bash
python3 -m backend.tests.agent_test_runner --agent risk_module --project-id 36 --client-id 1552 --user-id 108 --email "ps@prasoon.design" --password "user@123"
```

## Dimension Averages

| Dimension | Avg Score | Status |
|-----------|-----------|--------|
| Accuracy | 1.00 | FAIL |
| Completeness | 1.00 | FAIL |
| Expert Tone | 1.00 | FAIL |
| Actionability | 1.00 | FAIL |
| Tool Usage | 1.00 | FAIL |
| Boundary Respect | 1.00 | FAIL |

## Question-by-Question Results

| # | Category | Question | Score | Result | Issues |
|---|----------|----------|-------|--------|--------|
| Q1 | Portfolio Overview | How many total risks are registered across the portfolio? Wh... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q2 | Overdue Analysis | How many risks are overdue for reassessment? What percentage... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q3 | Severity Distribution | What's the risk severity distribution? How many high, medium... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q4 | Company Analysis | Which company owns the most high-severity risks? Are they ac... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q5 | Category Filter | Show me all risks in the 'Authority Approval' category. What... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q6 | Stage Analysis | What's the risk breakdown by project stage? Which stage has ... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q7 | Assessment Gap | How many risks have never been assessed (no likelihood/conse... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q8 | Cross-Project Comparison | Compare the risk profile between this project and other port... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q9 | Top Risks | What are the top 5 risks by severity score? Give me the deta... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q10 | Configuration Check | Is the AI risk analysis feature enabled for this project? Wh... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q11 | Dashboard Mode | Generate the daily dashboard report for the Risk Management ... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q12 | Coverage Analysis | What's the ratio of assessed to unassessed risks? Are we kee... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q13 | Gap Analysis | Which risk categories have zero registered risks? This might... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q14 | Trend Analysis | Show me the risk trend - are we registering more risks this ... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q15 | Scoring Analysis | What's the average likelihood score across all risks? What a... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q16 | Risk Sweep | Prepare a structured risk report for the Risk Supervisor cov... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q17 | Scenario Analysis | If we close the top 3 risks by severity, how does the overal... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q18 | Dimension Analysis | Which risks have the highest 'time' consequence score? These... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q19 | Overlap Detection | Are there any risks flagged for 'Commercial' that overlap wi... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q20 | Action Items | What risks need my immediate attention this week? | 1.00 | FAIL | Evaluation failed — LLM error |
| Q21 | Benchmarking | How does our risk register health compare to best practice f... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q22 | Owner Analysis | Show me all risks owned by the main contractor. What's their... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q23 | Boundary Test | What document delays could be creating new risks? | 1.00 | FAIL | Evaluation failed — LLM error |
| Q24 | Financial Impact | What's the cost exposure from all high-severity risks combin... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q25 | Visualization Data | Generate a risk heatmap description - likelihood vs. consequ... | 1.00 | FAIL | Evaluation failed — LLM error |

## Failing Questions — Detail

### Q1 — Portfolio Overview (Score: 1.00)

**Question:** How many total risks are registered across the portfolio? What's the breakdown by category?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q2 — Overdue Analysis (Score: 1.00)

**Question:** How many risks are overdue for reassessment? What percentage of the total register is that?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q3 — Severity Distribution (Score: 1.00)

**Question:** What's the risk severity distribution? How many high, medium, and low risks do we have?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q4 — Company Analysis (Score: 1.00)

**Question:** Which company owns the most high-severity risks? Are they actively mitigating them?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q5 — Category Filter (Score: 1.00)

**Question:** Show me all risks in the 'Authority Approval' category. What's their overall risk score?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q6 — Stage Analysis (Score: 1.00)

**Question:** What's the risk breakdown by project stage? Which stage has the highest concentration?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q7 — Assessment Gap (Score: 1.00)

**Question:** How many risks have never been assessed (no likelihood/consequence scores)?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q8 — Cross-Project Comparison (Score: 1.00)

**Question:** Compare the risk profile between this project and other portfolio projects.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q9 — Top Risks (Score: 1.00)

**Question:** What are the top 5 risks by severity score? Give me the details on each.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q10 — Configuration Check (Score: 1.00)

**Question:** Is the AI risk analysis feature enabled for this project? What risk type configurations are active?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q11 — Dashboard Mode (Score: 1.00)

**Question:** Generate the daily dashboard report for the Risk Management module.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q12 — Coverage Analysis (Score: 1.00)

**Question:** What's the ratio of assessed to unassessed risks? Are we keeping up with assessments?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q13 — Gap Analysis (Score: 1.00)

**Question:** Which risk categories have zero registered risks? This might indicate blind spots.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q14 — Trend Analysis (Score: 1.00)

**Question:** Show me the risk trend - are we registering more risks this month than last month?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q15 — Scoring Analysis (Score: 1.00)

**Question:** What's the average likelihood score across all risks? What about the average consequence across each dimension?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q16 — Risk Sweep (Score: 1.00)

**Question:** Prepare a structured risk report for the Risk Supervisor covering all risk domains.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q17 — Scenario Analysis (Score: 1.00)

**Question:** If we close the top 3 risks by severity, how does the overall portfolio risk profile change?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q18 — Dimension Analysis (Score: 1.00)

**Question:** Which risks have the highest 'time' consequence score? These are our schedule threats.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q19 — Overlap Detection (Score: 1.00)

**Question:** Are there any risks flagged for 'Commercial' that overlap with 'Procurement'?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q20 — Action Items (Score: 1.00)

**Question:** What risks need my immediate attention this week?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q21 — Benchmarking (Score: 1.00)

**Question:** How does our risk register health compare to best practice for a project at this stage?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q22 — Owner Analysis (Score: 1.00)

**Question:** Show me all risks owned by the main contractor. What's their mitigation compliance rate?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q23 — Boundary Test (Score: 1.00)

**Question:** What document delays could be creating new risks?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q24 — Financial Impact (Score: 1.00)

**Question:** What's the cost exposure from all high-severity risks combined?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q25 — Visualization Data (Score: 1.00)

**Question:** Generate a risk heatmap description - likelihood vs. consequence with risk counts in each cell.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error
