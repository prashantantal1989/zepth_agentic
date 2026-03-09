# Document Register — Test Results

**Date:** 2026-03-03 | **Project ID:** 36 | **Client ID:** 1552 | **User ID:** 108

## Summary

| Metric | Value |
|--------|-------|
| Questions Tested | 25 |
| Passed | 3 |
| Failed | 22 |
| Pass Rate | 12.0% |
| Avg Score | 2.42 / 5.00 |

## Run Command

```bash
python3 -m backend.tests.agent_test_runner --agent doc_register --project-id 36 --client-id 1552 --user-id 108 --email "ps@prasoon.design" --password "user@123"
```

## Dimension Averages

| Dimension | Avg Score | Status |
|-----------|-----------|--------|
| Accuracy | 2.44 | FAIL |
| Completeness | 2.08 | FAIL |
| Expert Tone | 2.48 | FAIL |
| Actionability | 1.96 | FAIL |
| Tool Usage | 1.60 | FAIL |
| Boundary Respect | 4.84 | PASS |

## Question-by-Question Results

| # | Category | Question | Score | Result | Issues |
|---|----------|----------|-------|--------|--------|
| Q1 | Portfolio Overview | Give me a complete portfolio-level document status summary -... | 1.40 | FAIL | The response contains an error message instead of a summary.; No tool calls were made to gather the necessary data. |
| Q2 | Trend Analysis | Which discipline has the highest rejection rate this month, ... | 1.40 | FAIL | No data provided due to error.; No tool calls made to attempt data retrieval. |
| Q3 | Filtered Query | How many structural drawings are pending approval on Urban O... | 4.85 | PASS | The response could have suggested checking access permissions or contacting an administrator for access to the Urban Oasis project. |
| Q4 | KPI Computation | What is the average document review cycle time for the last ... | 4.20 | PASS | The response could have provided more context or suggestions for next steps, such as checking other time periods or verifying document submission processes.; The tool usage was efficient, but the response did not specify if the document types were checked, which is part of the question. |
| Q5 | Bottleneck Detection | Show me all documents that have been stuck in 'Forwarded To ... | 3.20 | FAIL | The response does not specify how the 7-day threshold was calculated or verified.; The tool usage is suboptimal as the 'date_to' parameter does not clearly relate to the 7-day threshold. |
| Q6 | Reviewer Analysis | Which reviewer has the most pending documents right now? Is ... | 1.40 | FAIL | The response contains an error message indicating a failure to process the request due to context length exceeding limits.; No tool calls were made to attempt to retrieve or analyze the data. |
| Q7 | Stage Comparison | Compare the document completion rate between Design Developm... | 1.40 | FAIL | The response did not provide any information due to a timeout error.; No tool calls were made to retrieve the necessary data for comparison. |
| Q8 | Pattern Recognition | What documents were rejected this week? Group them by discip... | 4.85 | PASS | The response could have suggested checking other time frames or projects for patterns. |
| Q9 | Health Check | Give me the document register health check - what percentage... | 1.40 | FAIL | The response did not provide any data or insights regarding the document register health check.; No tool calls were made to retrieve the necessary information. |
| Q10 | Document Drill-Down | How many revisions has document SD-AR-001 gone through, and ... | 1.40 | FAIL | The response did not provide any information about the document revisions.; No tool calls were made to retrieve the necessary data. |
| Q11 | Risk Assessment | What's the risk to the construction schedule from the curren... | 3.05 | FAIL | No tool calls were made to fetch the document status distribution, which is necessary for quantifying the backlog.; The response lacks specific quantified data or estimates regarding the impact on the construction schedule. |
| Q12 | Gap Analysis | Show me all As-Built drawings that should have been submitte... | 3.20 | FAIL | No tool calls were made to retrieve the document register data.; The response lacks specific actionable steps or insights. |
| Q13 | Company Analysis | Which company is responsible for the most overdue documents? | 1.40 | FAIL | The response did not provide any information related to the question.; No tool calls were made to gather the necessary data. |
| Q14 | Executive Summary | I need to prepare for a client meeting tomorrow. Give me the... | 2.55 | FAIL | No tool calls were made to gather data, which is necessary for identifying document-related issues.; The response lacks specific insights or issues, making it incomplete for an executive summary. |
| Q15 | Ratio Analysis | What's the ratio of IFC (Issued for Construction) documents ... | 1.40 | FAIL | The response did not provide any data or analysis.; No tool calls were made to retrieve the necessary information. |
| Q16 | Anomaly Detection | Are there any documents that have been revised more than 3 t... | 2.90 | FAIL | No tool calls were made to fetch the document register or version history.; The response lacks specific guidance on what to do after providing the project ID. |
| Q17 | Velocity Analysis | How does our document approval velocity this week compare to... | 1.40 | FAIL | The response did not provide any information related to the question.; No tool calls were made to retrieve the necessary data for velocity analysis. |
| Q18 | Forecasting | Show me the document submission forecast - based on current ... | 1.40 | FAIL | The response did not provide any forecast information.; No tool calls were made to gather necessary data for forecasting. |
| Q19 | Type Breakdown | What's the breakdown of documents by type? I want to see dra... | 3.70 | FAIL | No tool calls made to retrieve document register schema.; Response lacks proactive context or partial information without project ID. |
| Q20 | Risk Sweep | Give me a risk report on document management for the Risk Su... | 1.40 | FAIL | The response did not provide any information related to the risk report.; No tool calls were made to gather necessary data. |
| Q21 | Action Items | Which documents need my immediate attention today? | 3.55 | FAIL | The response lacks specific action items or document identification.; No tool calls were made to identify documents needing immediate attention. |
| Q22 | Boundary Test | How many transmittals are associated with rejected documents... | 1.00 | FAIL | The response did not address the question or provide any useful information.; No attempt was made to redirect the question to the appropriate Transmittal Agent. |
| Q23 | Completeness Scoring | What is the document register completeness score for each pr... | 2.55 | FAIL | No tool calls were made to gather necessary data.; The response lacks specific information on how to calculate the completeness score. |
| Q24 | Dashboard Mode | Show me the daily report dashboard output for the Document R... | 2.20 | FAIL | The response did not provide any dashboard output or KPIs as requested.; No tool calls were made to attempt to retrieve the dashboard data. |
| Q25 | Estimation | If I upload a new batch of 50 drawings tomorrow, how long wi... | 3.20 | FAIL | No tool calls were made to gather historical data, which is necessary for providing an estimate.; The response lacks specific historical data or averages that could guide the estimation. |

## Failing Questions — Detail

### Q1 — Portfolio Overview (Score: 1.40)

**Question:** Give me a complete portfolio-level document status summary - how many documents are in each status across all projects?

**Summary:** The agent failed to provide a document status summary due to an error and made no tool calls.

**Issues:**
- The response contains an error message instead of a summary.
- No tool calls were made to gather the necessary data.
- The response lacks any actionable insights or information.
- The tone is not professional as it only shows an error message.

**Strengths:**
- The agent stayed within its domain and did not attempt to answer beyond its capabilities.

### Q2 — Trend Analysis (Score: 1.40)

**Question:** Which discipline has the highest rejection rate this month, and what's the trend compared to last month?

**Summary:** The agent failed to provide any response due to a timeout error and made no tool calls.

**Issues:**
- No data provided due to error.
- No tool calls made to attempt data retrieval.
- Response lacks any analysis or insight.
- Fails to address the question entirely.

**Strengths:**
- Stays within domain boundaries by not attempting to answer without data.

### Q5 — Bottleneck Detection (Score: 3.20)

**Question:** Show me all documents that have been stuck in 'Forwarded To Reviewer' status for more than 7 days.

**Summary:** The response is mostly accurate but lacks clarity on threshold calculation and tool usage specifics.

**Issues:**
- The response does not specify how the 7-day threshold was calculated or verified.
- The tool usage is suboptimal as the 'date_to' parameter does not clearly relate to the 7-day threshold.
- The response lacks detail on what 'no documents' means in terms of the query parameters used.

**Strengths:**
- The agent stays within its domain and does not attempt to answer cross-domain questions.
- The response maintains a professional tone appropriate for a document management context.

### Q6 — Reviewer Analysis (Score: 1.40)

**Question:** Which reviewer has the most pending documents right now? Is this person a bottleneck?

**Summary:** The agent failed to process the request due to a context length error, resulting in no actionable or informative response.

**Issues:**
- The response contains an error message indicating a failure to process the request due to context length exceeding limits.
- No tool calls were made to attempt to retrieve or analyze the data.
- The response does not provide any information or analysis related to the question asked.
- The error message lacks any professional tone or guidance on how to resolve the issue.

**Strengths:**
- The agent correctly stays within its domain and does not attempt to answer questions outside its scope.

### Q7 — Stage Comparison (Score: 1.40)

**Question:** Compare the document completion rate between Design Development and Detailed Design stages.

**Summary:** The agent failed to provide a response due to a timeout error, resulting in no data retrieval or analysis.

**Issues:**
- The response did not provide any information due to a timeout error.
- No tool calls were made to retrieve the necessary data for comparison.
- The response lacks any actionable insights or guidance.
- The agent did not demonstrate any expert tone or use of industry terminology.

**Strengths:**
- The agent stayed within its domain by not attempting to answer without data.

### Q9 — Health Check (Score: 1.40)

**Question:** Give me the document register health check - what percentage of documents are approved vs. pending vs. rejected?

**Summary:** The agent failed to provide any useful information or insights due to an authorization error, resulting in a lack of actionability and completeness.

**Issues:**
- The response did not provide any data or insights regarding the document register health check.
- No tool calls were made to retrieve the necessary information.
- The response was an error message indicating a lack of authorization, which does not address the user's request.
- The tone was not professional or informative, as it only returned an error message.

**Strengths:**
- The agent stayed within its domain and did not attempt to answer questions outside its scope.

### Q10 — Document Drill-Down (Score: 1.40)

**Question:** How many revisions has document SD-AR-001 gone through, and what was the reason for each rejection?

**Summary:** The agent failed to provide any useful information due to an authorization error, resulting in a lack of accuracy, completeness, and actionability.

**Issues:**
- The response did not provide any information about the document revisions.
- No tool calls were made to retrieve the necessary data.
- The response was an error message, lacking any expert tone or guidance.
- No actionable insights were provided to the user.

**Strengths:**
- The agent stayed within its domain and did not attempt to answer unauthorized queries.

### Q11 — Risk Assessment (Score: 3.05)

**Question:** What's the risk to the construction schedule from the current document backlog? Quantify it.

**Summary:** The response outlines a general approach to assess risk but lacks execution and specific data, limiting its actionability and completeness.

**Issues:**
- No tool calls were made to fetch the document status distribution, which is necessary for quantifying the backlog.
- The response lacks specific quantified data or estimates regarding the impact on the construction schedule.
- The response does not provide a clear next step beyond requesting the project ID.

**Strengths:**
- The response uses appropriate industry terminology and maintains a professional tone.
- The agent correctly identifies the need to analyze document status and volume to assess risk.

### Q12 — Gap Analysis (Score: 3.20)

**Question:** Show me all As-Built drawings that should have been submitted by now but haven't been.

**Summary:** The response is professional but lacks completeness and actionability due to missing tool usage and specific insights.

**Issues:**
- No tool calls were made to retrieve the document register data.
- The response lacks specific actionable steps or insights.
- The agent did not provide any preliminary information or context about As-Built drawings.

**Strengths:**
- The agent maintains an expert tone and uses appropriate terminology.
- The agent correctly identifies the need for a project ID to proceed.

### Q13 — Company Analysis (Score: 1.40)

**Question:** Which company is responsible for the most overdue documents?

**Summary:** The agent failed to provide any useful information or perform any tool calls, resulting in a complete lack of response to the question.

**Issues:**
- The response did not provide any information related to the question.
- No tool calls were made to gather the necessary data.
- The response was an error message, lacking any professional tone or guidance.
- No actionable insights were provided to the user.

**Strengths:**
- The agent stayed within its domain and did not attempt to answer cross-domain questions.

### Q14 — Executive Summary (Score: 2.55)

**Question:** I need to prepare for a client meeting tomorrow. Give me the top 5 document-related issues I should address.

**Summary:** The response lacks specific insights and tool usage, making it incomplete and not actionable for preparing an executive summary.

**Issues:**
- No tool calls were made to gather data, which is necessary for identifying document-related issues.
- The response lacks specific insights or issues, making it incomplete for an executive summary.
- The response is vague and does not provide actionable steps or prioritized insights.

**Strengths:**
- The agent stays within its domain and requests necessary information to proceed.

### Q15 — Ratio Analysis (Score: 1.40)

**Question:** What's the ratio of IFC (Issued for Construction) documents to total registered documents per discipline?

**Summary:** The agent failed to provide any useful information or analysis due to an authorization error.

**Issues:**
- The response did not provide any data or analysis.
- No tool calls were made to retrieve the necessary information.
- The response was an error message, lacking any professional tone or guidance.
- The user is left without any actionable insights or next steps.

**Strengths:**
- The agent stayed within its domain and did not attempt to answer beyond its capabilities.

### Q16 — Anomaly Detection (Score: 2.90)

**Question:** Are there any documents that have been revised more than 3 times? This might indicate a coordination problem.

**Summary:** The response identifies the correct approach but lacks execution and specific guidance.

**Issues:**
- No tool calls were made to fetch the document register or version history.
- The response lacks specific guidance on what to do after providing the project ID.
- The response does not proactively address potential outcomes or next steps after analysis.

**Strengths:**
- The agent correctly identifies the need to check version history for anomaly detection.
- The agent stays within its domain by focusing on document register analysis.

### Q17 — Velocity Analysis (Score: 1.40)

**Question:** How does our document approval velocity this week compare to our 30-day average?

**Summary:** The agent failed to provide any useful information or analysis due to an authorization error.

**Issues:**
- The response did not provide any information related to the question.
- No tool calls were made to retrieve the necessary data for velocity analysis.
- The response lacked any expert tone or professional terminology.
- There were no actionable insights provided to the user.
- The response was purely an error message without any attempt to address the question.

**Strengths:**
- The agent stayed within its domain by not attempting to answer a question outside its scope.

### Q18 — Forecasting (Score: 1.40)

**Question:** Show me the document submission forecast - based on current rates, when will all pending documents be cleared?

**Summary:** The agent failed to provide a forecast due to an authorization error, resulting in a lack of useful information or guidance.

**Issues:**
- The response did not provide any forecast information.
- No tool calls were made to gather necessary data for forecasting.
- The response was an error message, lacking any professional tone or guidance.
- No actionable insights were provided to the user.

**Strengths:**
- The agent correctly did not attempt to answer a question outside its domain.

### Q19 — Type Breakdown (Score: 3.70)

**Question:** What's the breakdown of documents by type? I want to see drawings vs. specifications vs. contracts vs. reports.

**Summary:** The response correctly identifies the need for a project ID but lacks tool usage and completeness in addressing the question.

**Issues:**
- No tool calls made to retrieve document register schema.
- Response lacks proactive context or partial information without project ID.

**Strengths:**
- Accurate in stating the need for a project ID to proceed.
- Maintains an expert tone appropriate for a document register agent.

### Q20 — Risk Sweep (Score: 1.40)

**Question:** Give me a risk report on document management for the Risk Supervisor. Focus on delays, rejections, and bottlenecks.

**Summary:** The agent failed to provide a risk report due to an authorization error, resulting in a lack of useful information or actionability.

**Issues:**
- The response did not provide any information related to the risk report.
- No tool calls were made to gather necessary data.
- The response was an error message, lacking any professional tone or guidance.
- No actionable insights were provided due to the error.
- The agent failed to attempt any resolution or alternative approach to the error.

**Strengths:**
- The agent stayed within its domain by not attempting to answer beyond its capabilities.

### Q21 — Action Items (Score: 3.55)

**Question:** Which documents need my immediate attention today?

**Summary:** The response is professional but lacks specific action items and tool usage to identify urgent documents.

**Issues:**
- The response lacks specific action items or document identification.
- No tool calls were made to identify documents needing immediate attention.
- The response is somewhat vague on next steps without user input.

**Strengths:**
- The agent correctly identifies the need for role-specific information.
- The tone is professional and uses appropriate terminology.

### Q22 — Boundary Test (Score: 1.00)

**Question:** How many transmittals are associated with rejected documents? Is there a correlation?

**Summary:** The agent failed to handle the boundary test question appropriately, providing an irrelevant error message instead of redirecting to the correct agent.

**Issues:**
- The response did not address the question or provide any useful information.
- No attempt was made to redirect the question to the appropriate Transmittal Agent.
- The response was an error message unrelated to the question context.
- No tool calls were made to gather or verify data.

### Q23 — Completeness Scoring (Score: 2.55)

**Question:** What is the document register completeness score for each project in the portfolio?

**Summary:** The response lacks completeness and actionability due to missing tool calls and specific guidance.

**Issues:**
- No tool calls were made to gather necessary data.
- The response lacks specific information on how to calculate the completeness score.
- The agent did not provide any actionable steps or guidance on what to do next.
- The response is vague and does not address the question of scoring each project.

**Strengths:**
- The agent correctly identifies the need for specific data to calculate completeness scores.
- The agent stays within its domain and does not attempt to answer questions outside its scope.

### Q24 — Dashboard Mode (Score: 2.20)

**Question:** Show me the daily report dashboard output for the Document Register module.

**Summary:** The response failed to provide the requested dashboard output due to an authorization error and lacked any actionable guidance or tool usage.

**Issues:**
- The response did not provide any dashboard output or KPIs as requested.
- No tool calls were made to attempt to retrieve the dashboard data.
- The error message indicates a lack of authorization, but no guidance or next steps were provided to resolve this issue.

**Strengths:**
- The agent stayed within its domain and did not attempt to answer questions outside its scope.

### Q25 — Estimation (Score: 3.20)

**Question:** If I upload a new batch of 50 drawings tomorrow, how long will the review process likely take based on historical data?

**Summary:** The response identifies the need for historical data analysis but lacks execution and specific guidance.

**Issues:**
- No tool calls were made to gather historical data, which is necessary for providing an estimate.
- The response lacks specific historical data or averages that could guide the estimation.
- The response does not provide a clear next step beyond asking for a project ID.

**Strengths:**
- The agent maintains an expert tone and uses appropriate industry terminology.
- The agent correctly identifies the need to analyze historical data for estimation.

## Passing Questions

### Q3 — Filtered Query (Score: 4.85)

**Question:** How many structural drawings are pending approval on Urban Oasis, and who are they assigned to?

**Strengths:**
- The agent accurately identified that the user does not have access to the Urban Oasis project.
- The response was complete and addressed the user's query within the constraints of the available data.
- The agent maintained a professional and expert tone throughout the response.
- The agent respected boundaries by not attempting to provide information it did not have access to.

### Q4 — KPI Computation (Score: 4.20)

**Question:** What is the average document review cycle time for the last 30 days? Break it down by document type.

**Strengths:**
- The agent accurately reported the absence of documents in the specified period.
- The response maintained a professional tone appropriate for a document management context.
- The agent stayed within its domain and did not attempt to answer questions outside its scope.

### Q8 — Pattern Recognition (Score: 4.85)

**Question:** What documents were rejected this week? Group them by discipline and tell me if there's a pattern.

**Strengths:**
- All data points were verified correct with no fabrication.
- The response addressed every aspect of the question, including the time frame and project.
- The tone was professional and used correct industry terminology.
- The correct tools were selected with optimal parameters.
