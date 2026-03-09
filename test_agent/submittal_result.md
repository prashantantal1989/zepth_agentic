# Submittal — Test Results

**Date:** 2026-03-03 | **Project ID:** 36 | **Client ID:** 1552 | **User ID:** 108

## Summary

| Metric | Value |
|--------|-------|
| Questions Tested | 25 |
| Passed | 0 |
| Failed | 25 |
| Pass Rate | 0.0% |
| Avg Score | 1.21 / 5.00 |

## Run Command

```bash
python3 -m backend.tests.agent_test_runner --agent submittal --project-id 36 --client-id 1552 --user-id 108 --email "ps@prasoon.design" --password "user@123"
```

## Dimension Averages

| Dimension | Avg Score | Status |
|-----------|-----------|--------|
| Accuracy | 1.00 | FAIL |
| Completeness | 1.00 | FAIL |
| Expert Tone | 1.00 | FAIL |
| Actionability | 1.00 | FAIL |
| Tool Usage | 1.00 | FAIL |
| Boundary Respect | 3.08 | WARN |

## Question-by-Question Results

| # | Category | Question | Score | Result | Issues |
|---|----------|----------|-------|--------|--------|
| Q1 | Portfolio Overview | How many submittals are currently open across the portfolio?... | 1.40 | FAIL | The response did not provide any information about the number of open submittals.; No tool calls were made to gather the necessary data. |
| Q2 | KPI Computation | What is the rejection rate for submittals over the last 30 d... | 1.40 | FAIL | The response did not provide any data or analysis regarding the rejection rate.; No tool calls were made to compute the rejection rate. |
| Q3 | Deadline Alert | Which submittals are approaching their required date in the ... | 1.40 | FAIL | The response contains an error message indicating a lack of authorization, which does not address the question.; No tool calls were made to retrieve the necessary data. |
| Q4 | Ball-in-Court Analysis | Show me all submittals currently waiting on John Hugman. Wha... | 1.40 | FAIL | The response did not provide any information related to the question.; No tool calls were made to retrieve the necessary data. |
| Q5 | Type Analysis | What's the submittal status breakdown by type? Which type ha... | 1.40 | FAIL | Response contains an error message indicating lack of authorization.; No attempt to address the question or provide any data. |
| Q6 | Workflow Drill-Down | Give me the full review workflow for submittal SUB-045 - eve... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q7 | Company Analysis | Which company has the most overdue submittals? Quantify the ... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q8 | Revision Analysis | How many submittals have gone through more than 2 revision c... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q9 | Type Comparison | Compare submittal performance between Drawing type and DataS... | 1.40 | FAIL | The response contains an error message indicating a quota issue, providing no relevant information.; No attempt was made to answer the question or provide any comparison between Drawing and DataSheet submittals. |
| Q10 | Cycle Time | What's the average time from submission to final approval fo... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q11 | Rejection Analysis | Show me all rejected submittals from this week. What were th... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q12 | Spec Analysis | Which specification sections have the most submittals pendin... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q13 | Risk Assessment | What's the procurement risk from currently stalled submittal... | 1.40 | FAIL | The response contains an error message indicating a quota issue, providing no useful information.; No attempt was made to address the question or provide any analysis. |
| Q14 | Dashboard Mode | Generate the daily dashboard report for the Submittal module... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q15 | Velocity Analysis | How does this week's submittal activity compare to our weekl... | 1.40 | FAIL | The response contains an error message indicating a quota issue, providing no data or analysis.; No attempt to address the question or provide alternative solutions. |
| Q16 | Status Duration | Show me all submittals in the 'Revise and Resubmit' status. ... | 1.40 | FAIL | The response did not provide any information about submittals in the 'Revise and Resubmit' status.; No tool calls were made to retrieve the necessary data. |
| Q17 | Reviewer Performance | Which reviewers have the highest approval rate vs. rejection... | 1.40 | FAIL | The response contains an error message indicating a quota issue, which means no data was retrieved or processed.; No attempt was made to address the question or provide any information. |
| Q18 | Bottleneck Detection | Are there any submittals that have been stuck in review for ... | 1.40 | FAIL | The response contains an error message indicating a quota issue, preventing any data retrieval.; No attempt was made to address the question or provide alternative solutions. |
| Q19 | Risk Sweep | Prepare a risk assessment for the Risk Supervisor covering s... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q20 | Action Items | What submittals need my immediate attention today? | 1.00 | FAIL | Evaluation failed — LLM error |
| Q21 | Pipeline View | Show me the submittal pipeline - how many are in each stage ... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q22 | Gap Analysis | Which disciplines have no submittals registered yet? This mi... | 1.40 | FAIL | The response contains an error message indicating a quota issue, providing no useful information.; No attempt was made to address the question or provide alternative guidance. |
| Q23 | Trend Analysis | What's the trend in submittal submissions over the last 4 we... | 1.40 | FAIL | The response contains an error message indicating a quota issue, providing no trend analysis.; No tool calls were made to gather the necessary data for trend analysis. |
| Q24 | Package Filter | How many submittals are associated with Package 'MEP Coordin... | 1.00 | FAIL | Evaluation failed — LLM error |
| Q25 | Boundary Test | What documents are linked to the rejected submittals? | 1.00 | FAIL | Evaluation failed — LLM error |

## Failing Questions — Detail

### Q1 — Portfolio Overview (Score: 1.40)

**Question:** How many submittals are currently open across the portfolio? Break it down by status.

**Summary:** The agent failed to provide any useful information due to an authorization error.

**Issues:**
- The response did not provide any information about the number of open submittals.
- No tool calls were made to gather the necessary data.
- The response was an error message, lacking any professional tone or context.
- No actionable insights were provided to the user.

**Strengths:**
- The agent stayed within its domain by not attempting to answer unauthorized questions.

### Q2 — KPI Computation (Score: 1.40)

**Question:** What is the rejection rate for submittals over the last 30 days? Is it above our 15% threshold?

**Summary:** The response failed to provide any useful information or analysis due to an authorization error.

**Issues:**
- The response did not provide any data or analysis regarding the rejection rate.
- No tool calls were made to compute the rejection rate.
- The response did not address the question about the 15% threshold.
- The error message indicates a lack of access, which should be handled more gracefully.

**Strengths:**
- The agent stayed within its domain by not attempting to answer a question it couldn't access data for.

### Q3 — Deadline Alert (Score: 1.40)

**Question:** Which submittals are approaching their required date in the next 7 days?

**Summary:** The response failed to provide any useful information due to an authorization error and lack of tool usage.

**Issues:**
- The response contains an error message indicating a lack of authorization, which does not address the question.
- No tool calls were made to retrieve the necessary data.
- The response lacks any actionable information or guidance.
- The tone is not professional as it simply returns an error message without explanation or alternative solutions.

**Strengths:**
- The agent did not attempt to answer outside its domain, respecting boundary limitations.

### Q4 — Ball-in-Court Analysis (Score: 1.40)

**Question:** Show me all submittals currently waiting on John Hugman. What's his average response time?

**Summary:** The agent failed to provide any useful information or make necessary tool calls, resulting in a non-informative error message.

**Issues:**
- The response did not provide any information related to the question.
- No tool calls were made to retrieve the necessary data.
- The response was an error message indicating a lack of authorization, which does not address the user's query.
- The tone was not professional or informative, as it simply returned an error message.

**Strengths:**
- The agent correctly did not attempt to answer outside its domain.

### Q5 — Type Analysis (Score: 1.40)

**Question:** What's the submittal status breakdown by type? Which type has the highest rejection rate?

**Summary:** The response fails to provide any useful information due to an authorization error, but it correctly respects domain boundaries.

**Issues:**
- Response contains an error message indicating lack of authorization.
- No attempt to address the question or provide any data.
- No tool calls were made to gather the necessary information.
- Lacks any actionable insights or guidance for the user.
- Does not exhibit any expert tone or use of industry terminology.

**Strengths:**
- The agent correctly respects domain boundaries by not attempting to answer unauthorized queries.

### Q6 — Workflow Drill-Down (Score: 1.00)

**Question:** Give me the full review workflow for submittal SUB-045 - every reviewer, their response, and timestamps.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q7 — Company Analysis (Score: 1.00)

**Question:** Which company has the most overdue submittals? Quantify the delay in days.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q8 — Revision Analysis (Score: 1.00)

**Question:** How many submittals have gone through more than 2 revision cycles? List them.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q9 — Type Comparison (Score: 1.40)

**Question:** Compare submittal performance between Drawing type and DataSheet type submittals.

**Summary:** The response failed to address the question due to a quota error, providing no useful information or analysis.

**Issues:**
- The response contains an error message indicating a quota issue, providing no relevant information.
- No attempt was made to answer the question or provide any comparison between Drawing and DataSheet submittals.
- No tool calls were made to gather necessary data for the comparison.
- The response lacks any actionable insights or guidance for the user.

**Strengths:**
- The agent correctly respects boundaries by not attempting to answer outside its domain.

### Q10 — Cycle Time (Score: 1.00)

**Question:** What's the average time from submission to final approval for submittals closed in the last 30 days?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q11 — Rejection Analysis (Score: 1.00)

**Question:** Show me all rejected submittals from this week. What were the reviewer comments?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q12 — Spec Analysis (Score: 1.00)

**Question:** Which specification sections have the most submittals pending? Any patterns?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q13 — Risk Assessment (Score: 1.40)

**Question:** What's the procurement risk from currently stalled submittals? Estimate the downstream impact.

**Summary:** The response failed to address the question due to a quota error, providing no actionable insights or analysis.

**Issues:**
- The response contains an error message indicating a quota issue, providing no useful information.
- No attempt was made to address the question or provide any analysis.
- No tool calls were made to gather necessary data for risk assessment.
- The response lacks any professional tone or terminology related to risk assessment.

**Strengths:**
- The agent correctly respects boundaries by not attempting to answer outside its domain.

### Q14 — Dashboard Mode (Score: 1.00)

**Question:** Generate the daily dashboard report for the Submittal module.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q15 — Velocity Analysis (Score: 1.40)

**Question:** How does this week's submittal activity compare to our weekly average?

**Summary:** The response fails to provide any useful information or analysis due to a quota error, resulting in low scores across all dimensions except boundary respect.

**Issues:**
- The response contains an error message indicating a quota issue, providing no data or analysis.
- No attempt to address the question or provide alternative solutions.
- Lacks any professional tone or terminology due to the error message.
- No actionable insights or guidance provided to the user.
- No tool calls were made to attempt to gather the necessary data.

**Strengths:**
- The agent correctly stays within its domain by not attempting to answer unrelated questions.

### Q16 — Status Duration (Score: 1.40)

**Question:** Show me all submittals in the 'Revise and Resubmit' status. How long have they been in that status?

**Summary:** The agent failed to provide any useful information due to an authorization error and did not attempt any tool calls.

**Issues:**
- The response did not provide any information about submittals in the 'Revise and Resubmit' status.
- No tool calls were made to retrieve the necessary data.
- The response did not address the duration aspect of the question.
- The error message indicates a lack of authorization, which should have been handled differently.

**Strengths:**
- The agent stayed within its domain by not attempting to answer unauthorized queries.

### Q17 — Reviewer Performance (Score: 1.40)

**Question:** Which reviewers have the highest approval rate vs. rejection rate?

**Summary:** The response failed to provide any useful information due to a quota error, resulting in a lack of data retrieval and processing.

**Issues:**
- The response contains an error message indicating a quota issue, which means no data was retrieved or processed.
- No attempt was made to address the question or provide any information.
- The response lacks any professional tone or context due to the error message.
- No actionable insights or guidance were provided to the user.
- No tool calls were made to attempt to retrieve the necessary data.

**Strengths:**
- The agent correctly stayed within its domain and did not attempt to answer cross-domain questions.

### Q18 — Bottleneck Detection (Score: 1.40)

**Question:** Are there any submittals that have been stuck in review for more than 14 days?

**Summary:** The agent failed to provide any useful information or action due to a quota error, resulting in a complete lack of response to the question.

**Issues:**
- The response contains an error message indicating a quota issue, preventing any data retrieval.
- No attempt was made to address the question or provide alternative solutions.
- The response lacks any professional tone or guidance.
- No actionable insights were provided due to the error.
- No tool calls were made to attempt to resolve the issue or gather data.

**Strengths:**
- The agent stayed within its domain by not attempting to answer unrelated questions.

### Q19 — Risk Sweep (Score: 1.00)

**Question:** Prepare a risk assessment for the Risk Supervisor covering submittal delays, rejections, and bottlenecks.

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q20 — Action Items (Score: 1.00)

**Question:** What submittals need my immediate attention today?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q21 — Pipeline View (Score: 1.00)

**Question:** Show me the submittal pipeline - how many are in each stage of the review process?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q22 — Gap Analysis (Score: 1.40)

**Question:** Which disciplines have no submittals registered yet? This might be a planning gap.

**Summary:** The response failed to address the question due to a quota error, providing no useful information or guidance.

**Issues:**
- The response contains an error message indicating a quota issue, providing no useful information.
- No attempt was made to address the question or provide alternative guidance.
- The response lacks any professional tone or domain-specific language.
- No actionable insights or next steps were provided to the user.
- No tool calls were made to attempt to gather the required information.

**Strengths:**
- The agent did not attempt to answer outside its domain.

### Q23 — Trend Analysis (Score: 1.40)

**Question:** What's the trend in submittal submissions over the last 4 weeks?

**Summary:** The response fails to provide any trend analysis due to a quota error, resulting in a lack of actionable insights and professional tone.

**Issues:**
- The response contains an error message indicating a quota issue, providing no trend analysis.
- No tool calls were made to gather the necessary data for trend analysis.
- The response lacks any actionable insights or guidance for the user.
- The tone is not professional as it only relays an error message without any additional context or suggestions.

**Strengths:**
- The agent correctly stays within its domain by not attempting to answer unrelated questions.

### Q24 — Package Filter (Score: 1.00)

**Question:** How many submittals are associated with Package 'MEP Coordination'?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error

### Q25 — Boundary Test (Score: 1.00)

**Question:** What documents are linked to the rejected submittals?

**Summary:** Evaluation could not be completed

**Issues:**
- Evaluation failed — LLM error
