# Document_AI – Claude Context

## Project Overview
Multi-agent AI platform for construction document management, tightly integrated with the Zepth SaaS backend. Built with FastAPI + LangGraph; serves 18+ specialized AI agents via a REST API consumed by the Zepth React frontend.

## Tech Stack
- **Backend**: Python 3.12, FastAPI 0.115+, Uvicorn
- **Agent framework**: LangGraph 0.4+ (StateGraph), LangChain (tools, prompts)
- **LLM**: OpenAI (gpt-4o / gpt-4o-mini) via `langchain-openai`
- **Vector DB**: Qdrant (semantic search / RAG)
- **HTTP client**: httpx (async, with retry logic in `tools/http_client.py`)
- **Config**: Pydantic BaseSettings loading from `.env`
- **Scheduling**: APScheduler (daily reports at 09:00)

## Project Layout
```
backend/
  main.py            # FastAPI app + lifespan init (LLM, Qdrant, dirs)
  config.py          # All settings via BaseSettings
  api/
    routes.py        # All HTTP endpoints
    models.py        # Pydantic request/response models
  agent/
    registry.py      # Central agent registry (agent_type → tools + prompt)
    {type}_prompt.py # Per-agent system prompts (legacy domain agents)
    state.py         # AgentState TypedDict
  tools/
    http_client.py   # Shared safe_request() wrapper with retry
    {agent}.py       # Tool factories for legacy Zepth domain agents
    {agent}_middleware.py  # Request/response transformers
  platforms/         # Multi-platform agent packages (see PLATFORMS.md)
    zepth_core/      # Zepth Core (Supabase + Express :4000)
      tools/doc_register.py   # create_core_doc_tools()
      prompts/doc_register.py # CORE_DOC_REGISTER_SYSTEM_PROMPT
    zepth_vector/    # ZepthVector (MongoDB) — future use
      tools/placeholder.py
      prompts/placeholder.py
    zepth_edge/      # ZepthEdge (PostgreSQL) — future use
      tools/placeholder.py
      prompts/placeholder.py
  supervisor/
    graph.py         # 10-node multi-agent orchestrator StateGraph
    nodes/           # classify_intent, plan_queries, invoke, synthesize, …
  rfi_review/
    graph.py         # 9-node RFI review LangGraph (v1.3)
  submittal_review/
    graph.py         # Submittal review LangGraph
  services/
    rfi_review_service.py
    submittal_review_service.py
    kpi.py           # Deterministic KPI computation (no LLM)
    daily_report.py
    document_downloader.py
    drawing_processor.py
  rag/
    client.py        # Qdrant client factory
    chunker.py
    embeddings.py
  auth/
    user_token.py    # UserTokenAuth (per-request token, works for any platform JWT)
  analysis/
    graph.py         # Analysis/report generation StateGraph
  tests/
    agent_test_runner.py  # CLI: python -m backend.tests.agent_test_runner
scripts/             # One-off RAG ingestion scripts
uploads/             # Drawing files (gitignored)
PLATFORMS.md         # Multi-platform architecture documentation
```

## Multi-Platform Architecture

Document_AI serves agents for multiple Zepth platform variants. Each platform has a
dedicated prefix that determines which API it calls and which folder its code lives in.

| Prefix | Platform | API Base | Folder |
|--------|----------|----------|--------|
| *(none)* | Zepth Legacy (PHP) | `:8765` | `backend/tools/` + `backend/agent/` |
| `core_` | Zepth Core (Supabase) | `:4000/api` | `backend/platforms/core/` |
| `vec_` | ZepthVector (MongoDB) | TBD | `backend/platforms/vec/` |
| `edge_` | ZepthEdge (PostgreSQL) | TBD | `backend/platforms/edge/` |

**Key rule**: The `_NEW_PLATFORM_PREFIXES = ("core_", "edge_", "vec_")` guard in
`backend/api/routes.py` ensures `fetch_user_projects()` and `fetch_user_profile()`
(which call the PHP API at `:8765`) are **never called** for new-platform agents.

See `PLATFORMS.md` for the full architecture documentation including how to add new
platform agents.

## Key Conventions
- **Snake_case** for files, functions, variables; **CamelCase** for classes
- **Tool factories**: each agent exposes `create_{agent}_tools(auth)` returning `list[BaseTool]`
- **Per-request auth**: `UserTokenAuth` passed into every tool factory; never stored globally
- **Middleware pattern**: `build_filter_request()` / `transform_filter_response()` separate API shape from business logic
- **TypedDict state**: LangGraph nodes receive and return `TypedDict` state dicts
- **Routing functions**: `_route_*()` functions drive conditional edges in StateGraphs
- **Module-level caching**: `_schema_cache` in tools avoids redundant Zepth API calls
- **Async-first**: all I/O uses `httpx` + `async/await`; blocking calls wrapped in `asyncio.to_thread()`
- **Error handling**: `safe_request()` in `tools/http_client.py`; raise `HTTPException` at route layer
- **Logging**: `logging.getLogger(__name__)` in every module; INFO level in production

## API Endpoints (summary)
| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/agent/chat` | Single-agent chat (primary) |
| POST | `/api/supervisor/chat` | Multi-agent orchestrator |
| POST | `/api/kpis/{project_id}` | Dashboard KPIs |
| POST | `/api/rfi-review/trigger` | Trigger RFI review graph |
| POST | `/api/submittal-review/trigger` | Trigger submittal review |
| POST | `/api/drawing/upload` | Upload drawing for vision processing |
| GET  | `/api/health` | Health check |

## How to Run (Development)
```bash
cd /var/www/html/Document_AI
source venv/bin/activate
python -m uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

## How to Run Tests
```bash
python -m backend.tests.agent_test_runner --agent all
python -m backend.tests.agent_test_runner --agent doc_register --project-id 67
```
Results saved to `test_results/`.

## RAG Ingestion
```bash
python -m scripts.ingest_mechanical_spec --pdf "Mechanical Specification.pdf"
python -m scripts.ingest_architectural_spec --pdf "Architectural Specification.pdf"
# etc. — one script per spec document
```

## Environment Variables (see .env.example)
Key vars: `OPENAI_API_KEY`, `ZEPTH_BASE_URL`, `ZEPTH_SUBDOMAIN`, `QDRANT_URL`, `QDRANT_API_KEY`, `LANGCHAIN_API_KEY`, `ZEPTH_CDN_URL`, `RFI_DRAFT_MODEL`, `RFI_PLANNER_MODEL`

## Agent Reference
See `AGENTS.md` for the full list of 18+ agents with their Zepth API endpoints, tools, and filter parameters.

## Important Notes for Claude
- Always check `backend/tools/http_client.py` `safe_request()` before writing new HTTP calls
- The Zepth API shape (request/response) lives in middleware files — don't change it without checking the frontend
- `rfi_list` from the Zepth details API may be a dict OR a list — always guard with `isinstance(..., list)`
- LLM instances live on `request.app.state.llm`; do not instantiate new `ChatOpenAI` inside request handlers
- Background tasks (RFI review, submittal review) update `ai_review_status` in Zepth on start, success, and failure
