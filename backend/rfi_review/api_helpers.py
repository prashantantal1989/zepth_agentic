"""Direct Zepth REST wrappers for the RFI Review graph.

These are plain callables (not @tool) that take an auth object and return parsed JSON.
They mirror the endpoints used by the existing @tool wrappers in backend/tools/* but
avoid the LangChain tool decoration so the graph can call them directly.
"""
from __future__ import annotations

import logging
from typing import Any

from backend.config import get_settings
from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


def _base() -> str:
    return get_settings().zepth_base_url


def _post(path: str, auth, payload: dict, context: str) -> Any:
    headers = auth.get_auth_headers()
    token = auth.get_valid_token()
    body = {"user_id": str(auth.user_id), "token": token, **payload}
    r = safe_request("POST", f"{_base()}{path}", headers=headers, json=body, context=context)
    if isinstance(r, dict) and "error" in r:
        logger.warning("%s error: %s", context, r["error"])
        return None
    if isinstance(r, dict) and r.get("status") == "success":
        return r.get("data", r)
    return r


# ── RFI ────────────────────────────────────────────────────────────────────
def get_rfi_detail(*, project_id: int, rfi_id: str, auth) -> dict:
    return _post(
        "/request-for-information/details",
        auth,
        {"project_id": project_id, "rfi_id": rfi_id},
        "rfi detail",
    ) or {}


def get_rfi_question_docs(*, project_id: int, rfi_id: str, auth) -> list:
    r = _post(
        "/request-for-information/getQuestionDocs",
        auth,
        {"project_id": project_id, "rfi_id": rfi_id},
        "rfi question docs",
    )
    if isinstance(r, dict):
        return r.get("documents") or r.get("docs") or []
    return r or []


def load_rfi_responses(*, project_id: int, rfi_id: str, auth) -> list:
    r = _post(
        "/request-for-information/loadRfiResponses",
        auth,
        {"project_id": project_id, "rfi_id": rfi_id},
        "rfi responses",
    )
    if isinstance(r, dict):
        return r.get("responses") or []
    return r or []


def add_response(
    *, project_id: int, rfi_id: str, user_id: int, response_type: str, response_text: str, auth,
    review_meta: dict | None = None,
) -> dict:
    payload = {
        "project_id": project_id,
        "rfi_id": rfi_id,
        "response_user_id": user_id,
        "response_type": response_type,
        "response": response_text,
    }
    if review_meta:
        import json as _json
        payload["review_meta"] = _json.dumps(review_meta, default=str)
    return _post(
        "/request-for-information/addResponse",
        auth,
        payload,
        "rfi addResponse",
    ) or {}


# ── Transmittal (IFC gate) ─────────────────────────────────────────────────
def get_transmittal_by_tab(
    *, project_id: int, purpose_issue_filter: str, auth
) -> list:
    r = _post(
        "/transmittal/getTransmittalByTab",
        auth,
        {
            "project_id": project_id,
            "type": "sent",
            "purpose_issue_filter": purpose_issue_filter,
            "status": "Published",
        },
        "transmittal by-tab",
    )
    if isinstance(r, dict):
        return r.get("transmittals") or r.get("list") or r.get("data") or []
    return r or []


def get_transmittal_docs(*, transmittal_id: int, project_id: int, auth) -> list:
    r = _post(
        "/transmittal/getTransmittalDocs",
        auth,
        {"transmittal_id": transmittal_id, "project_id": project_id},
        "transmittal docs",
    )
    if isinstance(r, dict):
        return r.get("documents") or r.get("docs") or []
    return r or []


# ── Document Register ──────────────────────────────────────────────────────
import time as _time

# Cache: project_id → (timestamp, {element_id, options: {lowercase_name: id}})
_DISCIPLINE_CACHE: dict[int, tuple[float, dict]] = {}


def get_discipline_filter(*, project_id: int, discipline_name: str, auth) -> str | None:
    """Return JSON-encoded discipline filter for filterDocs API.

    Accepts either a numeric ID string (e.g. "236") or a label string (e.g. "Acoustic").
    When a numeric ID is provided, only element_id is fetched from /document-register/index
    (no name lookup needed). Result cached per project for 1 hour.
    """
    import json as _json

    # Detect if discipline_name is already a numeric element_value ID
    try:
        numeric_id = int(str(discipline_name))
    except (ValueError, TypeError):
        numeric_id = None

    now = _time.time()
    if project_id in _DISCIPLINE_CACHE:
        ts, cached = _DISCIPLINE_CACHE[project_id]
        if now - ts < 3600:
            element_id = cached["element_id"]
            if numeric_id is not None:
                logger.info("get_discipline_filter: numeric_id=%d element_id=%d (cached)", numeric_id, element_id)
                return _json.dumps({"element_value": [numeric_id], "element_id": element_id})
            val_id = cached["options"].get(discipline_name.lower())
            if val_id:
                return _json.dumps({"element_value": [val_id], "element_id": element_id})
            logger.warning("Discipline '%s' not found in cached options: %s", discipline_name, list(cached["options"].keys())[:10])
            return None

    r = _post("/document-register/index", auth, {"project_id": project_id}, "doc_register index")
    elements = (r or {}).get("project_input_elements") or []
    discipline_el = next((e for e in elements if e.get("element_label_id") == 7), None)
    if not discipline_el:
        logger.warning("No discipline element (element_label_id=7) found in doc register index for project %s", project_id)
        return None
    element_id = discipline_el.get("id")
    options = {opt["name"].lower(): opt["id"] for opt in discipline_el.get("list_option", []) if opt.get("name")}
    _DISCIPLINE_CACHE[project_id] = (now, {"element_id": element_id, "options": options})

    if numeric_id is not None:
        logger.info("get_discipline_filter: numeric_id=%d element_id=%d", numeric_id, element_id)
        return _json.dumps({"element_value": [numeric_id], "element_id": element_id})

    val_id = options.get(discipline_name.lower())
    if not val_id:
        logger.warning("Discipline '%s' not in options: %s", discipline_name, list(options.keys())[:10])
        return None
    return _json.dumps({"element_value": [val_id], "element_id": element_id})


def filter_docs(
    *, project_id: int, discipline: str | None = None, page: int = 1, per_page: int = 50, auth
) -> dict:
    payload: dict = {
        "project_id": project_id,
        "filter_type": "register",
        "length": per_page,
        "page": page,
        "get_previous_check": 0,
        "sort_by": "desc",
        "sort_column_idx": None,
    }
    if discipline:
        disc_filter = get_discipline_filter(project_id=project_id, discipline_name=discipline, auth=auth)
        if disc_filter:
            payload["discipline"] = disc_filter
        # If discipline lookup fails, proceed without discipline filter
    return _post(
        "/document-register/filterDocs", auth, payload, "doc_register filterDocs"
    ) or {}


def fetch_all_pages_filter_docs(*, project_id: int, discipline: Any = None, auth) -> list:
    out: list = []
    page = 1
    while True:
        resp = filter_docs(project_id=project_id, discipline=discipline, page=page, auth=auth)
        if not isinstance(resp, dict):
            break
        docs = resp.get("documents") or resp.get("data") or []
        if not docs:
            break
        out.extend(docs)
        last = resp.get("last_page")
        if last and page >= int(last):
            break
        if len(docs) < 50:
            break
        page += 1
        if page > 20:
            break
    return out


def download_doc_details(*, project_id: int, document_id: int, auth) -> bytes | None:
    """POST downloadDocDetails → returns PDF bytes.

    TODO #3: API may return a signed URL; if so, fetch it.
    """
    import requests

    headers = auth.get_auth_headers()
    token = auth.get_valid_token()
    r = requests.post(
        f"{_base()}/document-register/downloadDocDetails",
        headers=headers,
        json={
            "project_id": project_id,
            "document_id": document_id,
            "user_id": str(auth.user_id),
            "token": token,
        },
        timeout=60,
    )
    if r.status_code != 200:
        return None
    ctype = r.headers.get("content-type", "").lower()
    if "application/pdf" in ctype or "octet-stream" in ctype:
        return r.content
    try:
        data = r.json()
    except Exception:
        return r.content
    url = None
    if isinstance(data, dict):
        url = (
            data.get("download_url")
            or data.get("file_path")
            or (data.get("data") or {}).get("download_url")
        )
    if not url:
        return None
    if not url.startswith("http"):
        url = get_settings().zepth_cdn_url.rstrip("/") + "/" + url.lstrip("/")
    r2 = requests.get(url, timeout=60)
    return r2.content if r2.status_code == 200 else None


def get_doc_by_number(*, project_id: int, doc_number: str, auth) -> dict | None:
    resp = filter_docs(project_id=project_id, auth=auth)
    docs = resp.get("documents") if isinstance(resp, dict) else None
    for d in docs or []:
        if (d.get("doc_number") or d.get("document_number")) == doc_number:
            return d
    return None


def get_documents_search(*, project_id: int, discipline: str, query: str, auth) -> dict:
    """Search document register by discipline + free-text query."""
    payload: dict = {
        "project_id": project_id,
        "filter_type": "register",
        "length": 50,
        "page": 1,
        "get_previous_check": 0,
        "sort_by": "desc",
        "sort_column_idx": None,
    }
    if discipline:
        disc_filter = get_discipline_filter(project_id=project_id, discipline_name=discipline, auth=auth)
        if disc_filter:
            payload["discipline"] = disc_filter
    if query:
        payload["advanced_search_text"] = query
    return _post(
        "/document-register/filterDocs", auth, payload, "doc_register search"
    ) or {}


# ── RFI AI Review APIs ────────────────────────────────────────────────────
def get_ai_review_docs(*, rfi_id: str, auth) -> dict:
    """POST get-ai-review-docs → returns {specifications: [...], linked_documents: [...]}."""
    return _post(
        "/request-for-information/get-ai-review-docs",
        auth,
        {"rfi_id": rfi_id},
        "rfi ai-review-docs",
    ) or {}


def update_ai_review_status(
    *, rfi_id: str, project_id: int, auth, status: str = "processing",
    error_message: str | None = None,
) -> dict:
    payload: dict = {
        "rfi_id": rfi_id,
        "project_id": project_id,
        "created_by": auth.user_id,
        "ai_review_status": status,
    }
    if error_message:
        payload["error_message"] = error_message
    return _post(
        "/request-for-information/updateAiReviewStatus",
        auth,
        payload,
        f"rfi updateAiReviewStatus ({status})",
    ) or {}


def save_ai_review(
    *, rfi_id: str, auth, ai_review_text: str,
    approval_status: str = "pending", review_meta: dict | None = None,
) -> dict:
    import json as _json
    payload: dict = {
        "rfi_id": rfi_id,
        "ai_review_text": ai_review_text,
        "approval_status": approval_status,
    }
    if review_meta:
        payload["review_meta"] = _json.dumps(review_meta, default=str)
    return _post(
        "/request-for-information/saveAiReview",
        auth,
        payload,
        "rfi saveAiReview",
    ) or {}


def get_ai_review(*, rfi_id: str, auth) -> dict:
    return _post(
        "/request-for-information/getAiReview",
        auth,
        {"rfi_id": rfi_id},
        "rfi getAiReview",
    ) or {}
