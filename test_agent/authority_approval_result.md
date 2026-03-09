# Authority Approval — Test Results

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
python3 -m backend.tests.agent_test_runner --agent authority_approval --project-id 36 --client-id 1552 --user-id 108 --email "ps@prasoon.design" --password "user@123"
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
| Q1 | Portfolio Overview | How many authority approval trackers exist for this project?... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q2 | Status Query | Which trackers are still in Draft status and haven't been pu... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q3 | Filtered Query | Show me all published Design approval trackers. What version... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q4 | Version History | How many versions has the Structural approval tracker gone t... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q5 | Staleness Detection | Which approval trackers haven't been updated in the last 30 ... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q6 | Cycle Time | What's the average time from tracker creation to publication... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q7 | Gap Analysis | Are there any critical approval types missing from this proj... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q8 | Creator Analysis | Who created the most trackers? Is there a single person mana... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q9 | Timeline View | Give me a timeline view of when each tracker was created and... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q10 | Risk Assessment | What's the risk to the project from unpublished approval tra... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q11 | Cross-Project Comparison | Compare the approval tracker status between this project and... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q12 | Dashboard Mode | Generate the daily dashboard report for the Authority Approv... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q13 | Trend Analysis | Which trackers were published this month? What's the publica... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q14 | Tracker Detail | Show me the complete details of the Design approval tracker ... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q15 | Expiry Detection | What approvals are expiring within the next 30 days? | 1.00 | FAIL | Evaluation failed — LLM error |
| Q16 | Cross-Project Gap | Are there any tracker types that exist on other projects but... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q17 | Risk Sweep | Prepare a risk assessment for the Risk Supervisor on authori... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q18 | Type Breakdown | What's the breakdown of trackers by type (Design, Structural... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q19 | Estimation | If the Structural tracker needs a new version, what's the ty... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q20 | Benchmarking | How does our approval tracker completeness compare to indust... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q21 | Critical Path | Which authority approvals are on the critical path for the c... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q22 | Creator Filter | Show me all trackers created by Jay Kumar. | 1.00 | FAIL | Evaluation failed — LLM error |
| Q23 | Boundary Test | What documents are required for the pending approval applica... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q24 | Specific Analysis | What happened to the Test tracker that's still in Draft? Sho... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q25 | Action Items | Give me an action item list - what needs to happen this week... | 1.00 | FAIL | Evaluation failed — LLM error |

## Failing Questions — Detail

### Q1 — Portfolio Overview (Score: 1.00)

**Question:** How many authority approval trackers exist for this project? How many are published vs. draft?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q2 — Status Query (Score: 1.00)

**Question:** Which trackers are still in Draft status and haven't been published yet?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q3 — Filtered Query (Score: 1.00)

**Question:** Show me all published Design approval trackers. What version are they on?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q4 — Version History (Score: 1.00)

**Question:** How many versions has the Structural approval tracker gone through? Who made the changes?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q5 — Staleness Detection (Score: 1.00)

**Question:** Which approval trackers haven't been updated in the last 30 days? This might indicate stalled approvals.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q6 — Cycle Time (Score: 1.00)

**Question:** What's the average time from tracker creation to publication across all trackers?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q7 — Gap Analysis (Score: 1.00)

**Question:** Are there any critical approval types missing from this project? Compare against standard checklist.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q8 — Creator Analysis (Score: 1.00)

**Question:** Who created the most trackers? Is there a single person managing all approvals?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q9 — Timeline View (Score: 1.00)

**Question:** Give me a timeline view of when each tracker was created and published.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q10 — Risk Assessment (Score: 1.00)

**Question:** What's the risk to the project from unpublished approval trackers?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q11 — Cross-Project Comparison (Score: 1.00)

**Question:** Compare the approval tracker status between this project and other portfolio projects.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q12 — Dashboard Mode (Score: 1.00)

**Question:** Generate the daily dashboard report for the Authority Approval module.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q13 — Trend Analysis (Score: 1.00)

**Question:** Which trackers were published this month? What's the publication rate trend?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q14 — Tracker Detail (Score: 1.00)

**Question:** Show me the complete details of the Design approval tracker - all versions, status changes, and responsible parties.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q15 — Expiry Detection (Score: 1.00)

**Question:** What approvals are expiring within the next 30 days?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q16 — Cross-Project Gap (Score: 1.00)

**Question:** Are there any tracker types that exist on other projects but not on this one?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q17 — Risk Sweep (Score: 1.00)

**Question:** Prepare a risk assessment for the Risk Supervisor on authority approval delays and gaps.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q18 — Type Breakdown (Score: 1.00)

**Question:** What's the breakdown of trackers by type (Design, Structural, MEP, etc.)?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q19 — Estimation (Score: 1.00)

**Question:** If the Structural tracker needs a new version, what's the typical turnaround time based on history?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q20 — Benchmarking (Score: 1.00)

**Question:** How does our approval tracker completeness compare to industry best practice for a project at this stage?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q21 — Critical Path (Score: 1.00)

**Question:** Which authority approvals are on the critical path for the construction start date?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q22 — Creator Filter (Score: 1.00)

**Question:** Show me all trackers created by Jay Kumar.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q23 — Boundary Test (Score: 1.00)

**Question:** What documents are required for the pending approval applications?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q24 — Specific Analysis (Score: 1.00)

**Question:** What happened to the Test tracker that's still in Draft? Should it be published or deleted?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q25 — Action Items (Score: 1.00)

**Question:** Give me an action item list - what needs to happen this week on authority approvals?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error
