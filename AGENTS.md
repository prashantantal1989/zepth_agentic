# Document AI - Agent & API Reference

> Auto-generated reference for all **API-based agents** in the Document AI platform.
> RAG-based agents (FIDIC Contract, Dubai Building Code, Green Building, OSH Code) are excluded from this document.

---

## Table of Contents

- [Application Endpoints](#application-endpoints)
- [Project Management Agents](#project-management-agents)
  - [Document Register Agent](#1-document-register-agent)
  - [Submittal Agent](#2-submittal-agent)
  - [RFI Agent](#3-rfi-agent)
  - [Authority Approval Agent](#4-authority-approval-agent)
  - [Risk Module Agent](#5-risk-module-agent)

---

## Application Endpoints

These are the FastAPI routes exposed by the application itself (`/api` prefix).

| Method | Endpoint                          | Description                                      |
|--------|-----------------------------------|--------------------------------------------------|
| GET    | `/api/agents`                     | List all available agents (for frontend dropdown) |
| GET    | `/api/health`                     | Health check with auth status                    |
| POST   | `/api/chat`                       | Legacy single-agent chat (doc_register only)     |
| POST   | `/api/agent/chat`                 | Multi-agent chat with user JWT token             |
| GET    | `/api/kpis/{project_id}`          | Compute KPI dashboard metrics                   |
| GET    | `/api/daily-report/{project_id}`  | Retrieve cached daily report                     |
| POST   | `/api/daily-report/{project_id}`  | Force recompute daily report                     |

### POST `/api/agent/chat` - Request Body

```json
{
  "agent_type": "doc_register | submittal | rfi | authority_approval | risk_module",
  "project_id": "string",
  "user_id": "string",
  "client_id": "string",
  "token": "string (Zepth JWT)",
  "query": "string",
  "history": [{"role": "user|assistant", "content": "string"}]
}
```

---

## Project Management Agents

All agents in this category query the **Zepth REST API** using authenticated HTTP requests. They are built at runtime via the agent registry and use `auth` + `base_url` to communicate with Zepth.

---

### 1. Document Register Agent

| Property    | Value                                                        |
|-------------|--------------------------------------------------------------|
| Registry ID | `doc_register`                                               |
| Display Name| Document Register                                            |
| Icon        | FileText                                                     |
| Tools File  | `backend/tools/doc_register.py`                              |
| Prompt File | `backend/agent/prompt.py`                                    |
| Middleware  | `backend/tools/middleware.py`                                 |
| Description | Expert at construction document management across the portfolio. Queries document registers, reviews, and transmittals. |

#### Zepth APIs Used

| # | Tool Function                | HTTP Method | Zepth API Endpoint                                    | Description                                              |
|---|------------------------------|-------------|--------------------------------------------------------|----------------------------------------------------------|
| 1 | `get_doc_schema`             | POST        | `/document-register/index`                             | Returns document count, filter options (types, stages, disciplines, statuses) |
| 2 | `get_documents`              | POST        | `/document-register/filterDocs`                        | Returns filtered document list with pagination           |
| 3 | `get_doc_detail`             | POST        | `/document-register/details`                           | Returns full document details including review history, versions, transmittal history, audit log |
| 4 | `get_doc_transmittal_history`| GET         | `/document-register/{doc_id}/transmittal-history`      | Returns complete transmittal history with recipients and acknowledgments |

#### Filter Parameters (get_documents)

| Parameter    | Example Values                                    |
|--------------|---------------------------------------------------|
| `status`     | `A - Approved`, `D - Rejected`, `Issued For Review`, `Forwarded To Reviewer` |
| `discipline` | `ST` (Structure), `AR` (Architecture)             |
| `doc_type`   | `DD` (Detailed Design Drawing)                    |
| `stage`      | `Concept Design`, `Issue for Construction`         |
| `date_from`  | ISO date string                                   |
| `date_to`    | ISO date string                                   |
| `search`     | Free text search                                  |
| `page`       | Page number (starts at 1)                         |
| `limit`      | `10`, `25`, or `50`                               |

---

### 2. Submittal Agent

| Property    | Value                                                        |
|-------------|--------------------------------------------------------------|
| Registry ID | `submittal`                                                  |
| Display Name| Submittals                                                   |
| Icon        | ClipboardCheck                                               |
| Tools File  | `backend/tools/submittal.py`                                 |
| Prompt File | `backend/agent/submittal_prompt.py`                          |
| Middleware  | `backend/tools/submittal_middleware.py`                       |
| Description | Expert at submittal management - material approvals, shop drawings, method statements, product data, samples, and contractor submissions. |

#### Zepth APIs Used

| # | Tool Function          | HTTP Method | Zepth API Endpoint                                 | Description                                              |
|---|------------------------|-------------|-----------------------------------------------------|----------------------------------------------------------|
| 1 | `get_submittal_schema` | POST        | `/submittal/index`                                  | Returns valid filter values (types, statuses, responsible companies) |
| 2 | `get_submittals`       | POST        | `/submittal/getAllSubmittalItemFilter`               | Returns filtered submittal list with metadata (id, number, title, status, type, discipline, company, ball-in-court, dates) |
| 3 | `get_submittal_detail` | POST        | `/submittal/view`                                   | Returns full submittal details including workflow chain and revision history |
| 4 | `get_ball_in_court`    | POST        | `/submittal/get-ball-in-court-submittal`            | Returns pending action items showing which submittals need user action |

#### Filter Parameters (get_submittals)

| Parameter                    | Example Values                         |
|------------------------------|----------------------------------------|
| `status`                     | `Active`, `Completed`, `Needs Rework`, `Not Counted` |
| `submittal_type`             | Name from schema                       |
| `responsible_company`        | Company name from schema               |
| `search`                     | Free text search                       |
| `include_previous_revisions` | `true` / `false` (default: false)      |
| `start`                      | Offset for pagination (starts at 0)    |
| `limit`                      | Results per page (default: 50)         |

#### Filter Parameters (get_ball_in_court)

| Parameter        | Description                              |
|------------------|------------------------------------------|
| `user_name`      | Filter by user who has the ball          |
| `status`         | Filter by submittal status               |
| `submittal_type` | Filter by submittal type                 |
| `search`         | Free text search                         |

---

### 3. RFI Agent

| Property    | Value                                                        |
|-------------|--------------------------------------------------------------|
| Registry ID | `rfi`                                                        |
| Display Name| RFI                                                          |
| Icon        | ClipboardList                                                |
| Tools File  | `backend/tools/rfi.py`                                       |
| Prompt File | `backend/agent/rfi_prompt.py`                                |
| Middleware  | `backend/tools/rfi_middleware.py`                             |
| Description | Expert on all RFI (Request for Information) tracking - information requests, clarifications, approvals, response workflows, and ball-in-court tracking. |

#### Zepth APIs Used

| # | Tool Function    | HTTP Method | Zepth API Endpoint                              | Description                                              |
|---|------------------|-------------|--------------------------------------------------|----------------------------------------------------------|
| 1 | `get_rfi_schema` | POST        | `/request-for-information/index`                 | Returns RFI module context, project metadata, user role/permissions |
| 2 | `get_rfi_list`   | POST        | `/request-for-information/getRfiList`            | Returns all RFI records with metadata (title, status, priority, responsible company, due date, ball-in-court, created by, overdue status) |
| 3 | `get_rfi_detail` | POST        | `/request-for-information/details`               | Returns full RFI details including approver chain, reviewer responses, ball-in-court, distribution list |

#### RFI ID Resolution

`get_rfi_detail` supports multiple ID formats:

| Format          | Example                  |
|-----------------|--------------------------|
| Database ID     | `119`                    |
| RFI Number      | `RFI/01`                 |
| Sequence Number | `1`                      |
| Title           | `Sample Test RFI 01`     |

#### Status Codes

| Status    | Code |
|-----------|------|
| Submitted | 1    |
| Open      | 3    |
| Closed    | 4    |

#### Priority Levels

| Priority | Code |
|----------|------|
| Normal   | 1    |
| High     | 2    |
| Urgent   | 3    |

---

### 4. Authority Approval Agent

| Property    | Value                                                        |
|-------------|--------------------------------------------------------------|
| Registry ID | `authority_approval`                                         |
| Display Name| Authority Approvals                                          |
| Icon        | Landmark                                                     |
| Tools File  | `backend/tools/authority_approval.py`                        |
| Prompt File | `backend/agent/authority_approval_prompt.py`                 |
| Middleware  | `backend/tools/authority_approval_middleware.py`              |
| Description | Expert at tracking regulatory approvals, municipal permits, NOCs, and third-party sign-offs for construction projects. |

#### Zepth APIs Used

| # | Tool Function              | HTTP Method | Zepth API Endpoint                                       | Description                                              |
|---|----------------------------|-------------|-----------------------------------------------------------|----------------------------------------------------------|
| 1 | `get_authority_schema`     | POST        | `/authority-approval-tracker/index`                       | Returns project metadata, user role/permissions, module configuration |
| 2 | `get_authority_approvals`  | POST        | `/authority-approval-tracker/getAuthorityApprovals`       | Returns all approval tracker categories with publish status, version info, creation metadata |

#### Filter Parameters (get_authority_approvals)

| Parameter      | Example Values               |
|----------------|------------------------------|
| `status`       | `published`, `draft`         |
| `tracker_name` | Partial match (e.g. `Design`, `Structural`) |
| `created_by`   | Creator name                 |

#### Status Definitions

| Label     | Description                                  |
|-----------|----------------------------------------------|
| Active    | Published trackers                           |
| Draft     | Unpublished trackers                         |
| Stale     | Published but >90 days old                   |
| Abandoned | Draft >30 days old, never published          |

---

### 5. Risk Module Agent

| Property    | Value                                                        |
|-------------|--------------------------------------------------------------|
| Registry ID | `risk_module`                                                |
| Display Name| Risk Module                                                  |
| Icon        | AlertTriangle                                                |
| Tools File  | `backend/tools/risk_module.py`                               |
| Prompt File | `backend/agent/risk_module_prompt.py`                        |
| Middleware  | `backend/tools/risk_module_middleware.py`                     |
| Description | Expert on formal Risk Register management - risk counts, assessment status, overdue tracking, and risk scoring definitions (likelihood x consequence scales). |

#### Zepth APIs Used

| # | Tool Function        | HTTP Method | Zepth API Endpoint     | Description                                              |
|---|----------------------|-------------|------------------------|----------------------------------------------------------|
| 1 | `get_risk_dashboard` | POST        | `/risk/dashboard`      | Returns risk summary statistics (total, assessed, overdue, unassessed counts), companies, stages, categories, risk type configuration |
| 2 | `get_risk_schema`    | POST        | `/risk/index`          | Returns the complete risk scoring framework (likelihood scale + 7 consequence dimension scales) |

#### Risk Severity Bands

| Score Range | Severity | Color    |
|-------------|----------|----------|
| 1 - 6      | Low      | Green    |
| 7 - 12     | Medium   | Amber    |
| 13 - 24    | High     | Red      |
| 25 - 36    | Critical | Dark Red |

---

## Agent Summary

| # | Agent               | Registry ID          | Category            | Zepth APIs | Tools |
|---|---------------------|----------------------|---------------------|------------|-------|
| 1 | Document Register   | `doc_register`       | Project Management  | 4          | 4     |
| 2 | Submittals          | `submittal`          | Project Management  | 4          | 4     |
| 3 | RFI                 | `rfi`                | Project Management  | 3          | 3     |
| 4 | Authority Approvals | `authority_approval` | Project Management  | 2          | 2     |
| 5 | Risk Module         | `risk_module`        | Project Management  | 2          | 2     |

**Total: 5 API-based agents, 15 Zepth API endpoints consumed, 15 tool functions**

---

## Architecture Notes

- **LLM**: OpenAI `gpt-4o` (temperature 0.1), shared across all agents
- **Agent Framework**: LangGraph `create_react_agent` with per-request tool binding
- **Auth**: Per-request `UserTokenAuth` using the calling user's Zepth JWT token
- **HTTP Client**: `httpx` with standardized timeout (connect=30s, read=60s)
- **Caching**: Module-level schema caches per `project_id` to reduce redundant API calls
- **Scheduler**: APScheduler runs daily report generation at 9:00 AM
