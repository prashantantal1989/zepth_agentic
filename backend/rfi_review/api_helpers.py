"""Direct Zepth REST wrappers for the RFI Review graph.

These are plain callables (not @tool) that take an auth object and return parsed JSON.
They mirror the endpoints used by the existing @tool wrappers in backend/tools/* but
avoid the LangChain tool decoration so the graph can call them directly.
"""
from __future__ import annotations

import logging
import time
from typing import Any

from backend.config import get_settings
from backend.tools.http_client import safe_request

logger = logging.getLogger(__name__)


class WriteBackError(RuntimeError):
    """A Zepth write-back failed after all retry attempts."""


def _base() -> str:
    s = get_settings()
    return s.rfi_ai_callback_base_url or s.zepth_base_url


def _headers(auth) -> dict:
    headers = auth.get_auth_headers()
    # Service-account calls carry no user token — an empty "Bearer " value is an
    # illegal header (httpx refuses to send it), and the internal secret below
    # authenticates the request on its own.
    if not (headers.get("Authorization") or "Bearer").removeprefix("Bearer").strip():
        headers.pop("Authorization", None)
    secret = get_settings().zepth_webhook_secret
    if secret:
        headers["X-Internal-Secret"] = secret
    return headers


def _post(path: str, auth, payload: dict, context: str) -> Any:
    token = auth.get_valid_token()
    body = {"user_id": str(auth.user_id), "token": token, **payload}
    r = safe_request("POST", f"{_base()}{path}", headers=_headers(auth), json=body, context=context)
    if isinstance(r, dict) and "error" in r:
        logger.warning("%s error: %s", context, r["error"])
        return None
    if isinstance(r, dict) and r.get("status") == "success":
        return r.get("data", r)
    return r


def _post_write(path: str, auth, payload: dict, context: str, attempts: int = 3) -> Any:
    """Write-back variant of `_post`: bounded retry, raises WriteBackError on final failure.

    Reads may degrade silently; write-backs must not — a lost saveAiReview shows the
    user a review that never arrives.
    """
    token = auth.get_valid_token()
    body = {"user_id": str(auth.user_id), "token": token, **payload}
    last_err: Any = None
    for i in range(attempts):
        r = safe_request("POST", f"{_base()}{path}", headers=_headers(auth), json=body, context=context)
        if isinstance(r, dict) and "error" in r:
            last_err = r["error"]
            logger.warning("%s attempt %d/%d failed: %s", context, i + 1, attempts, last_err)
            if i < attempts - 1:
                time.sleep(min(2 ** i, 8))
            continue
        if isinstance(r, dict) and r.get("status") == "success":
            return r.get("data", r)
        return r
    raise WriteBackError(f"{context} failed after {attempts} attempts: {last_err}")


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
    return _post_write(
        "/request-for-information/addResponse",
        auth,
        payload,
        "rfi addResponse",
    ) or {}


# ── Transmittal (IFC gate) ─────────────────────────────────────────────────
def get_transmittal_by_tab(
    *, project_id: int, purpose_issue_filter: str, auth, to_company: int = 0
) -> list:
    payload: dict = {
        "project_id": project_id,
        "type": "sent",
        "purpose_issue_filter": purpose_issue_filter,
        "status": "Published",
    }
    if to_company:
        payload["to_company"] = to_company
    r = _post(
        "/transmittal/getTransmittalByTab",
        auth,
        payload,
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


_FILTER_DOCS_PER_PAGE = 50


def filter_docs(
    *, project_id: int, discipline: str | None = None, page: int = 1,
    per_page: int = _FILTER_DOCS_PER_PAGE, auth
) -> dict:
    """Return the full filterDocs response dict (includes total_page_number for pagination).

    NOTE: does NOT use _post() because _post() unwraps r["data"] to a list,
    which would strip the pagination fields needed by fetch_all_pages_filter_docs.
    """
    headers = auth.get_auth_headers()
    token = auth.get_valid_token()
    payload: dict = {
        "user_id": str(auth.user_id),
        "token": token,
        "project_id": project_id,
        "filter_type": "register",
        "length": per_page,
        "page_number": page,
        "get_previous_check": 0,
        "sort_by": "desc",
        "sort_column_idx": None,
    }
    if discipline:
        disc_filter = get_discipline_filter(project_id=project_id, discipline_name=discipline, auth=auth)
        if disc_filter:
            payload["discipline"] = disc_filter
    r = safe_request(
        "POST", f"{_base()}/document-register/filterDocs",
        headers=headers, json=payload, context="doc_register filterDocs",
    )
    if isinstance(r, dict) and r.get("status") == "success":
        return r  # full dict: {status, data, document_count, total_page_number, current_page}
    return {}


def fetch_all_pages_filter_docs(*, project_id: int, discipline: Any = None, auth) -> list:
    out: list = []
    page = 1
    while True:
        resp = filter_docs(project_id=project_id, discipline=discipline, page=page, auth=auth)
        if not isinstance(resp, dict):
            break
        docs = resp.get("data") or []
        if not docs:
            break
        out.extend(docs)
        total_pages = resp.get("total_page_number")
        if total_pages and page >= int(total_pages):
            break
        if len(docs) < _FILTER_DOCS_PER_PAGE:
            break
        page += 1
        if page > 20:
            break
    return out


def download_doc_details(*, project_id: int, document_id: int, auth) -> bytes | None:
    """Fetch document PDF bytes via /documents/details (returns a Supabase signed URL)."""
    import requests

    headers = auth.get_auth_headers()
    token = auth.get_valid_token()
    r = requests.post(
        f"{_base()}/documents/details",
        headers=headers,
        json={
            "id": document_id,
            "user_id": str(auth.user_id),
            "token": token,
        },
        timeout=60,
    )
    if r.status_code != 200:
        logger.warning(
            "[download_doc_details] document_id=%s: /documents/details returned HTTP %d",
            document_id, r.status_code,
        )
        return None
    try:
        data = r.json()
    except Exception:
        return None
    # Response shape: { status, code, data: [{ file_url, ... }] }
    doc_list = data.get("data") if isinstance(data, dict) else None
    if not doc_list or not isinstance(doc_list, list):
        logger.warning(
            "[download_doc_details] document_id=%s: unexpected response shape. body=%s",
            document_id, str(data)[:500],
        )
        return None
    url = doc_list[0].get("file_url") if doc_list else None
    if not url:
        logger.warning(
            "[download_doc_details] document_id=%s: no file_url in response. body=%s",
            document_id, str(data)[:500],
        )
        return None
    r2 = requests.get(url, timeout=60)
    return r2.content if r2.status_code == 200 else None


def get_doc_by_number(*, project_id: int, doc_number: str, auth) -> dict | None:
    resp = filter_docs(project_id=project_id, auth=auth)
    docs = resp.get("data") if isinstance(resp, dict) else None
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
        "page_number": 1,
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


def get_document_details(*, project_id: int, document_id: int, auth) -> dict | None:
    """POST /document-register/details → returns full document record with doc_details.

    Used to get discipline and Levels for IFC-whitelisted docs.
    Response: data.document_details[0] has .discipline and .doc_details[]
    """
    resp = _post(
        "/document-register/details",
        auth,
        {"document_id": document_id, "project_id": project_id},
        "doc_register details",
    )
    if not isinstance(resp, dict):
        return None
    docs = resp.get("document_details") or []
    return docs[0] if docs else None


def extract_doc_level(doc: dict) -> str | None:
    """Extract the Levels value from a document's doc_details list.

    Looks for the item where details_name == 'Levels' and returns details_value
    (e.g. 'Amenity Level', 'Level 01').
    """
    for detail in (doc.get("doc_details") or []):
        if (detail.get("details_name") or "").strip().lower() == "levels":
            return detail.get("details_value")
    return None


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
    return _post_write(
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
    return _post_write(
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
