# Transmittal — Test Results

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
python3 -m backend.tests.agent_test_runner --agent transmittal --project-id 36 --client-id 1552 --user-id 108 --email "ps@prasoon.design" --password "user@123"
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
| Q1 | Portfolio Overview | How many transmittals have been published across the portfol... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q2 | Draft Health | How many transmittals are currently in Draft status? How man... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q3 | Transmittal Detail | Show me the full detail for the most recent transmittal - do... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q4 | Company Distribution | Which companies have received the most transmittals? Show th... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q5 | Purpose Filter | What transmittals were issued for Construction in the last 3... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q6 | Data Quality | Are there any transmittals with zero documents attached? Thi... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q7 | Draft Ratio | What's the draft ratio? How many drafts vs published transmi... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q8 | Pending Actions | Show me all transmittals pending action from me. | 1.00 | FAIL | Evaluation failed — LLM error |
| Q9 | Delivery Tracking | Who sent this transmittal and who received it? Show the emai... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q10 | Volume Metrics | What's the average number of documents per transmittal? | 1.00 | FAIL | Evaluation failed — LLM error |
| Q11 | Acknowledgement Gaps | Which transmittals have unacknowledged recipients? | 1.00 | FAIL | Evaluation failed — LLM error |
| Q12 | Dashboard Mode | Generate the daily dashboard report for the Transmittal modu... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q13 | Trend Analysis | What's the trend in transmittal volume over the last 4 weeks... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q14 | Discipline Analysis | Which disciplines have the most documents being transmitted? | 1.00 | FAIL | Evaluation failed — LLM error |
| Q15 | Confidentiality Filter | Show me all confidential transmittals. | 1.00 | FAIL | Evaluation failed — LLM error |
| Q16 | Risk Assessment | What's the risk from stale drafts? Are there any drafts olde... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q17 | Risk Sweep | Prepare a risk assessment for the Risk Supervisor on transmi... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q18 | Purpose Comparison | Compare transmittal volumes between 'Issued for Construction... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q19 | Sent Filter | What transmittals did I send in the last 7 days? | 1.00 | FAIL | Evaluation failed — LLM error |
| Q20 | Action Items | What transmittals need my immediate attention today? | 1.00 | FAIL | Evaluation failed — LLM error |
| Q21 | Company Filter | Show me all transmittals received from the Main Contractor. | 1.00 | FAIL | Evaluation failed — LLM error |
| Q22 | Cross-Reference | What's the document review status for documents attached to ... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q23 | Boundary Test | What submittals are linked to these transmitted documents? | 1.00 | FAIL | Evaluation failed — LLM error |
| Q24 | Internal vs External | What transmittals were sent to external parties vs internal ... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q25 | Estimation | What transmittals need to be issued before the end of this w... | 1.00 | FAIL | Evaluation failed — LLM error |

## Failing Questions — Detail

### Q1 — Portfolio Overview (Score: 1.00)

**Question:** How many transmittals have been published across the portfolio? Break it down by purpose of issue.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q2 — Draft Health (Score: 1.00)

**Question:** How many transmittals are currently in Draft status? How many are stale (older than 14 days)?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q3 — Transmittal Detail (Score: 1.00)

**Question:** Show me the full detail for the most recent transmittal - documents, recipients, and delivery status.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q4 — Company Distribution (Score: 1.00)

**Question:** Which companies have received the most transmittals? Show the distribution.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q5 — Purpose Filter (Score: 1.00)

**Question:** What transmittals were issued for Construction in the last 30 days?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q6 — Data Quality (Score: 1.00)

**Question:** Are there any transmittals with zero documents attached? This is a data quality issue.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q7 — Draft Ratio (Score: 1.00)

**Question:** What's the draft ratio? How many drafts vs published transmittals?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q8 — Pending Actions (Score: 1.00)

**Question:** Show me all transmittals pending action from me.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q9 — Delivery Tracking (Score: 1.00)

**Question:** Who sent this transmittal and who received it? Show the email delivery history.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q10 — Volume Metrics (Score: 1.00)

**Question:** What's the average number of documents per transmittal?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q11 — Acknowledgement Gaps (Score: 1.00)

**Question:** Which transmittals have unacknowledged recipients?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q12 — Dashboard Mode (Score: 1.00)

**Question:** Generate the daily dashboard report for the Transmittal module.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q13 — Trend Analysis (Score: 1.00)

**Question:** What's the trend in transmittal volume over the last 4 weeks?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q14 — Discipline Analysis (Score: 1.00)

**Question:** Which disciplines have the most documents being transmitted?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q15 — Confidentiality Filter (Score: 1.00)

**Question:** Show me all confidential transmittals.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q16 — Risk Assessment (Score: 1.00)

**Question:** What's the risk from stale drafts? Are there any drafts older than 30 days?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q17 — Risk Sweep (Score: 1.00)

**Question:** Prepare a risk assessment for the Risk Supervisor on transmittal delays, stale drafts, and acknowledgement gaps.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q18 — Purpose Comparison (Score: 1.00)

**Question:** Compare transmittal volumes between 'Issued for Construction' and 'Issued for Review'.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q19 — Sent Filter (Score: 1.00)

**Question:** What transmittals did I send in the last 7 days?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q20 — Action Items (Score: 1.00)

**Question:** What transmittals need my immediate attention today?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q21 — Company Filter (Score: 1.00)

**Question:** Show me all transmittals received from the Main Contractor.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q22 — Cross-Reference (Score: 1.00)

**Question:** What's the document review status for documents attached to the latest transmittals?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q23 — Boundary Test (Score: 1.00)

**Question:** What submittals are linked to these transmitted documents?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q24 — Internal vs External (Score: 1.00)

**Question:** What transmittals were sent to external parties vs internal recipients?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q25 — Estimation (Score: 1.00)

**Question:** What transmittals need to be issued before the end of this week based on current project milestones?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error
