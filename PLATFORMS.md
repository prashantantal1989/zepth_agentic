# Document_AI — Multi-Platform Architecture

Document_AI is a shared AI backend that serves multiple Zepth platform variants.
Each platform has its own agent prefix, API base URL, and authentication mechanism.

---

## Platform Overview

| Prefix | Platform Name | Backend / DB | API Base URL | Auth Token | Status |
|--------|--------------|--------------|-------------|------------|--------|
| *(none)* | Zepth Legacy | PHP + MySQL | `http://localhost:8765` | PHP session JWT | Production |
| `core_` | Zepth Core | Express + Supabase | `http://localhost:4000/api` | Supabase JWT | Production |
| `vec_` | ZepthVector | Node + MongoDB | TBD | TBD | Planned |
| `edge_` | ZepthEdge | Node + PostgreSQL | TBD | TBD | Planned |

---

## Connected Projects

### 1. Zepth Legacy (Document_AI primary client)
- **Repo**: `/var/www/html/zepth_main` (PHP Laravel)
- **Frontend**: React SPA served by PHP
- **API port**: `:8765`
- **Agents used**: All legacy `domain` agents — `doc_register`, `submittal`, `rfi`, `mail`, `transmittal`, `authority_approval`, `risk_module`
- **Auth**: PHP-generated JWT passed in request body (`token` field)
- **How it connects**: React calls Document_AI `/api/agent/chat` directly

---

### 2. Zepth Core
- **Repo**: `/var/www/html/zepth_core/zepth-core-platform`
- **Frontend**: Next.js 14 (`src/app/`)
- **Express server**: `server/src/` (port `:4000`)
- **Agents used**: `core_*` prefix agents
- **Auth**: Supabase JWT (validated implicitly by Express middleware on every API call)
- **How it connects**:
  ```
  Next.js (/ai/copilot)
    → Next.js API route (/api/route.ts)  [proxy: forwards data field]
    → Express /api/ai/chat  (ai-chat.routes.ts + ai-chat.service.ts)
    → Document_AI /api/agent/chat  (port :8000)
  ```

---

### 3. ZepthVector *(planned)*
- **Stack**: Node.js + MongoDB
- **Agents**: `vec_*` prefix agents
- **Placeholder**: `backend/platforms/zepth_vector/tools/placeholder.py`

---

### 4. ZepthEdge *(planned)*
- **Stack**: Node.js + PostgreSQL
- **Agents**: `edge_*` prefix agents
- **Placeholder**: `backend/platforms/zepth_edge/tools/placeholder.py`

---

## Agent Naming Convention

```
{platform_prefix}_{module_name}
```

Examples:
- `core_document_register` — Document Register for Zepth Core
- `vec_document_register` — Document Register for ZepthVector *(future)*
- `edge_document_register` — Document Register for ZepthEdge *(future)*

Legacy agents have **no prefix**: `doc_register`, `submittal`, `rfi`, etc.

---

## Folder Structure

```
backend/
  platforms/                         ← New platform agents live here
    zepth_core/
      tools/
        doc_register.py              ← create_core_doc_tools()
      prompts/
        doc_register.py              ← CORE_DOC_REGISTER_SYSTEM_PROMPT
    zepth_vector/
      tools/placeholder.py           ← stub for future ZepthVector agents
      prompts/placeholder.py
    zepth_edge/
      tools/placeholder.py           ← stub for future ZepthEdge agents
      prompts/placeholder.py
  tools/                             ← Legacy Zepth domain agent tools (unchanged)
  agent/                             ← Legacy Zepth domain prompts + registry
```

---

## How to Add a New Platform Agent

1. **Create the tool factory** in `backend/platforms/zepth_{platform}/tools/{module}.py`
   - Export `create_{prefix}_{module}_tools(auth, base_url, **kwargs) -> list`
   - Use `get_settings().{prefix}_api_base_url` — ignore the passed `base_url`

2. **Create the system prompt** in `backend/platforms/zepth_{platform}/prompts/{module}.py`
   - Export `{PREFIX}_{MODULE}_SYSTEM_PROMPT: str`

3. **Register the agent** in `backend/agent/registry.py`
   - Add an entry to `AGENT_REGISTRY` with `create_tools` and `base_prompt`
   - Add the agent ID to the appropriate category in `AGENT_CATEGORIES`

4. **Add the API base URL** to `backend/config.py` if not already present
   - e.g. `vec_api_base_url: str = "http://localhost:5000/api"`

5. **Verify no PHP calls** — the `_NEW_PLATFORM_PREFIXES` guard in `backend/api/routes.py`
   automatically skips `fetch_user_projects()` and `fetch_user_profile()` for any agent
   whose type starts with `core_`, `vec_`, or `edge_`.

---

## Authentication Flow Per Platform

### Zepth Legacy
```
PHP frontend → Document_AI (passes PHP JWT in body)
Document_AI tools → PHP API :8765 (Bearer PHP JWT)
```

### Zepth Core
```
Next.js frontend (Supabase auth) → Document_AI (passes Supabase JWT in body)
Document_AI tools → Express :4000 (Bearer Supabase JWT)
Express :4000 middleware validates JWT against Supabase automatically
```

No separate auth API call is needed for `core_*` agents — the JWT is validated
implicitly by the Express server on every tool call.

---

## Config Settings (backend/config.py)

| Setting | Default | Used by |
|---------|---------|---------|
| `zepth_base_url` | `http://localhost:8765` | Legacy domain tools |
| `core_api_base_url` | `http://localhost:4000/api` | `core_*` tools |
| `edge_api_base_url` | `http://localhost:5000/api` | `edge_*` tools *(future)* |
| `vec_api_base_url` | `http://localhost:6000/api` | `vec_*` tools *(future)* |
