# Submittal Review Agent — Full Technology Stack

## Overview

Two independent AI pipelines work together to provide automated submittal review on the Zepth platform.

| | Pipeline 1 — Submittal Review | Pipeline 2 — Gemini Annotations |
|---|---|---|
| **Trigger** | `POST /api/submittal-review/trigger` | `POST /api/submittal-review/gemini-trigger` |
| **Vision Model** | GPT-4o | Gemini Vision (`gemini-3.5-flash`) |
| **RAG** | Yes — 5 Qdrant collections | No |
| **Output** | Text report + approval status | Bounding-box annotations per PDF page |
| **Frontend use** | Review panel text | PDF viewer overlay markers (Syncfusion) |
| **Storage** | Zepth DB via `saveAiReview` | `gemini_annotation_store.py` |

---

## Pipeline 1 — Submittal Review (GPT-4o + RAG)

### 1.1 PDF Processing Pipeline — `drawing_processor.py`

| Step | Tool / Library | Details |
|---|---|---|
| Text extraction | **PyMuPDF** (`fitz`) | All pages — `get_text()` per page |
| Table extraction | **pdfplumber** | All pages *(not installed — currently skipped)* |
| Page → Image | **PyMuPDF** | Max 10 pages at 150 DPI → PNG |
| Vision analysis | **GPT-4o** (`gpt-4o`) | Each PNG analyzed: equipment, annotations, dims, standards |
| Cache result | JSON file | Saved to `uploads/drawings/{upload_id}/result.json` |

**Vision prompt extracts:** page type, drawing number, revision, room labels, equipment/systems, annotations, dimensions, referenced standards (NFPA, ASTM, UL, etc.), and issues.

---

### 1.2 Language Models

| Purpose | Model | Source |
|---|---|---|
| Main review / reasoning | `gpt-4o` | `app.state.llm` (initialised at startup) |
| Vision page analysis | `gpt-4o` | Hardcoded in `drawing_processor.py:144` |
| RAG embeddings | `text-embedding-3-small` | `get_single_embedding()` in `rag/embeddings.py` |

---

### 1.3 RAG Agents — 5 Qdrant Collections, 12 Tools

| Collection | Search Tool | Section Tool | Covers |
|---|---|---|---|
| `mechanical_spec` | `search_mechanical_spec` | `get_spec_by_section` | HVAC, plumbing, fire, LPG, piping, insulation |
| `architectural_spec` | `search_architectural_spec` | `get_arch_spec_by_section` | Finishes, doors, windows, cladding, glazing |
| `electrical_spec` | `search_electrical_spec` | `get_elec_spec_by_section` | Power, switchboards, lighting, fire alarm, ELV |
| `ts_structure` | `search_structure_spec` | `get_structure_spec_by_section` | Concrete, rebar, post-tensioning, steel |
| `ts_landscape` | `search_landscape_spec` | `get_landscape_spec_by_section` | Paving, irrigation, planting, pools |

Plus 2 base tools: `get_drawing_extraction`, `get_upload_info` → **12 tools total**

- Score threshold: `0.25`
- Top-k: `10` (max `20`)
- Tools file: `backend/tools/submittal_review.py`

---

### 1.4 System Prompt — `backend/agent/submittal_review_prompt.py`

433-line prompt defining an **8-step mandatory review workflow**:

| Step | Name | Description |
|---|---|---|
| 1 | LOAD SUBMITTAL | Call `get_drawing_extraction(upload_id)` — read full extraction |
| 2 | UNDERSTAND | Identify doc type, discipline, system, contractor, key data |
| 3 | RETRIEVE SPEC | Call discipline search tool with ≥ 3 queries; fallback to `get_*_by_section` |
| 4 | REFERENCE DRAWING | Load original design drawings from linked reference docs |
| 5 | CROSS-REFERENCE | 3-way compare: submittal ↔ spec ↔ reference drawing |
| 6 | ESCALATE | Route to MEP / Architecture / Structural / Landscape audit agent if needed |
| 7 | QUALITY CHECK | Verify completeness, accuracy, citations, actionability |
| 8 | GENERATE REPORT | Structured report with approval status |

**Approval statuses:** `APPROVED` | `APPROVED AS NOTED` | `REVISE AND RESUBMIT` | `REJECTED`

---

### 1.5 End-to-End Pipeline Flow

```
Frontend trigger
  → POST /api/submittal-review/trigger
  → Background task  (submittal_review_service.py)
       Step 1:  Update status → 'processing'  (Zepth DB)
       Step 2:  Download PDFs from Zepth CDN (submittal + reference docs)
       Step 3:  Process submittal  → PyMuPDF text + GPT-4o vision → JSON cache
       Step 4:  Process reference docs  → same pipeline
       Step 5:  Build LangChain agent  (gpt-4o + 12 tools + system prompt)
       Step 6:  Build prompt  (submittal content + ref doc content injected)
       Step 7:  Run agent  → calls RAG tools → generates review text
       Step 8:  Extract approval_status from LLM response
       Step 9:  Save review → POST /api/submittal/saveAiReview  (Zepth DB)
```

---

## Pipeline 2 — Gemini Visual Annotations

### 2.1 Processing Pipeline — `gemini_vision_analyzer.py`

| Step | Tool / Library | Details |
|---|---|---|
| Fetch doc URLs | Zepth PHP API | `POST /submittal/getAiReviewDocs` → PDF CDN URL |
| Download PDF | `httpx` | Save to temp directory |
| Get page dims | **PyMuPDF** (`fitz`) | `page.rect.width / height` in PDF points |
| Page → Image | **PyMuPDF** | Max 8 pages (`gemini_max_pages`) at 150 DPI → PNG |
| Vision analysis | **Gemini Vision** | `gemini-3.5-flash` → JSON annotation array per page |
| Store annotations | `gemini_annotation_store.py` | Saved to JSON store; served via GET endpoint |

---

### 2.2 Gemini Output Schema — Annotation per Issue

```json
{
  "id":       "<uuid>",
  "page":     1,
  "type":     "Rectangle",
  "bounds":   { "x": 120.5, "y": 88.0, "width": 48.2, "height": 22.0 },
  "severity": "Error | Warning | Information",
  "element":  "Pipe Tag",
  "comment":  "Missing flow direction label on primary supply line",
  "status":   "pending | resolved | dismissed"
}
```

- Bounds are in **PDF points** (1 pt = 1/72 inch)
- `x_pct`/`y_pct` from Gemini multiplied by `page_w_pt`/`page_h_pt`
- Maximum **15 annotations per page**

---

### 2.3 API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/api/submittal-review/gemini-trigger` | Start Gemini annotation (async background task) |
| `GET` | `/api/submittal-review/gemini-annotations/{id}` | Fetch all annotations for a submittal |
| `PATCH` | `/api/submittal-review/gemini-annotations/{id}/status` | Update single annotation status |
| `PATCH` | `/api/submittal-review/gemini-annotations/{id}/all-status` | Bulk update all annotation statuses |

---

### 2.4 Gemini Vision Prompt

Instructs Gemini to identify ALL issues per page:

- Missing or illegible labels, tags, dimensions, or callouts
- Code compliance concerns or standard violations
- Incomplete specifications or details
- Discrepancies or inconsistencies
- Missing revision marks or title block information
- Any other concerns a project engineer should review

---

## Configuration Reference — `backend/config.py`

| Setting | Default | Used By |
|---|---|---|
| `OPENAI_API_KEY` | — | GPT-4o vision, RAG embeddings, main LLM |
| `GEMINI_API_KEY` | — | Gemini Vision (Pipeline 2) |
| `gemini_vision_model` | `gemini-3.5-flash` | Gemini annotation model name |
| `gemini_max_pages` | `8` | Max pages analyzed per Gemini run |
| `vision_dpi` | `150` | DPI for PDF → PNG conversion (both pipelines) |
| `QDRANT_URL` | — | Qdrant cluster URL |
| `QDRANT_API_KEY` | — | Qdrant auth key |
| `upload_dir` | `uploads/drawings` | Cache dir for processed PDF results |
| `ZEPTH_CDN_URL` | `https://devcdn.zepth.io/` | Base URL for downloading docs |

---

## Qdrant Collections — Ingestion Scripts

| Collection | Ingest Script | Source PDF |
|---|---|---|
| `mechanical_spec` | `scripts/ingest_mechanical_spec.py` | `Mechanical Specification.pdf` |
| `architectural_spec` | `scripts/ingest_architectural_spec.py` | `01&02_Architectural & ID Specifications_R2.pdf` |
| `electrical_spec` | `scripts/ingest_electrical_spec.py` | `Electrical Specification.pdf` |
| `ts_structure` | `scripts/ingest_ts_structure.py` | `TS_Structure.pdf` |
| `ts_landscape` | `scripts/ingest_ts_landscape.py` | `TS_Landscape.pdf` |
| `fidic` | `scripts/ingest_fidic.py` | `FIDIC Condition of Contract (General Conditions).pdf` |
| `green_building` | `scripts/ingest_green_building.py` | `Greenbuilding_Eng (2).pdf` |
| `osh_code` | `scripts/ingest_osh_code.py` | `OSH Code Processed.pdf` |

- Chunk size: **600 words** · Overlap: **80 words**
- Embedding model: **text-embedding-3-small** (1536 dims)
- Qdrant cluster: `eu-west-1` (AWS)
