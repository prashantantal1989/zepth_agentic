"""Download submittal documents from Zepth's S3 storage.

Fetches document metadata via the Zepth API and downloads PDFs
for local processing by the submittal review pipeline.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import httpx

from backend.tools.http_client import safe_request, DEFAULT_TIMEOUT

logger = logging.getLogger(__name__)

# Extended timeout for file downloads (large PDFs)
DOWNLOAD_TIMEOUT = httpx.Timeout(connect=30.0, read=120.0, write=30.0, pool=30.0)


def fetch_ai_review_docs(
    token: str,
    user_id: str,
    submittal_item_id: int,
    base_url: str,
) -> dict[str, Any]:
    """Call Zepth API to get the AI review doc selections for a submittal.

    Returns dict with 'specifications', 'linked_documents', 'submittal_attachments'.
    """
    url = f"{base_url}/submittal/getAiReviewDocs"
    payload = {
        "submittal_item_id": submittal_item_id,
        "user_id": int(user_id),
        "token": token,
    }

    logger.info("[REVIEW-DEBUG] Fetching AI review docs from: %s", url)
    logger.info("[REVIEW-DEBUG] Payload: submittal_item_id=%s, user_id=%s", submittal_item_id, user_id)

    result = safe_request(
        "POST", url,
        json=payload,
        headers={"Content-Type": "application/json"},
        context=f"fetching AI review docs for submittal {submittal_item_id}",
    )

    logger.info("[REVIEW-DEBUG] getAiReviewDocs raw response: %s", str(result)[:1000])

    if isinstance(result, dict) and "error" in result:
        logger.error("[REVIEW-DEBUG] FAILED to fetch AI review docs: %s", result["error"])
        return {"specifications": [], "linked_documents": [], "submittal_attachments": []}

    data = result.get("data", result) if isinstance(result, dict) else {}
    specs = data.get("specifications", [])
    linked = data.get("linked_documents", [])
    attachments = data.get("submittal_attachments", [])

    logger.info("[REVIEW-DEBUG] Found %d specifications, %d linked_documents, %d submittal_attachments",
                len(specs), len(linked), len(attachments))

    for i, spec in enumerate(specs):
        logger.info("[REVIEW-DEBUG]   Spec[%d]: id=%s, title=%s, url=%s",
                    i, spec.get("doc_reg_id") or spec.get("id"), spec.get("document_title", "N/A"),
                    (spec.get("doc_url", "N/A") or "N/A")[:80])

    for i, att in enumerate(attachments):
        logger.info("[REVIEW-DEBUG]   Attachment[%d]: id=%s, name=%s, url=%s",
                    i, att.get("id"), att.get("document_name") or att.get("document_number", "N/A"),
                    (att.get("doc_url", "N/A") or "N/A")[:80])

    for i, link in enumerate(linked):
        doc_info = link.get("doc_info", {})
        logger.info("[REVIEW-DEBUG]   LinkedDoc[%d]: id=%s, title=%s, url=%s",
                    i, doc_info.get("id"), doc_info.get("document_title", "N/A"),
                    (doc_info.get("doc_url", "N/A") or "N/A")[:80])

    return {
        "specifications": specs,
        "linked_documents": linked,
        "submittal_attachments": attachments,
    }


def update_ai_review_status(
    token: str,
    submittal_item_id: int,
    project_id: str,
    status: str,
    base_url: str,
    user_id: str = "",
    error_message: str | None = None,
) -> dict[str, Any]:
    """Call Zepth PHP API to update AI review status in the database."""
    url = f"{base_url}/submittal/updateAiReviewStatus"
    payload: dict[str, Any] = {
        "submittal_item_id": submittal_item_id,
        "project_id": int(project_id) if project_id else None,
        "ai_review_status": status,
        "token": token,
    }
    if user_id:
        payload["created_by"] = int(user_id)
    if error_message:
        payload["error_message"] = error_message

    logger.info("[REVIEW-DEBUG] Updating review status: submittal=%d, status='%s', error=%s",
                submittal_item_id, status, error_message[:200] if error_message else "None")

    result = safe_request(
        "POST", url,
        json=payload,
        headers={"Content-Type": "application/json"},
        context=f"updating review status to '{status}' for submittal {submittal_item_id}",
    )
    logger.info("[REVIEW-DEBUG] updateAiReviewStatus response: %s", str(result)[:500])
    return result if isinstance(result, dict) else {}


def save_ai_review(
    token: str,
    submittal_item_id: int,
    review_text: str,
    approval_status: str,
    base_url: str,
    review_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Call Zepth PHP API to save the completed AI review."""
    url = f"{base_url}/submittal/saveAiReview"
    payload: dict[str, Any] = {
        "submittal_item_id": submittal_item_id,
        "ai_review_text": review_text,
        "ai_review_status": "completed",
        "approval_status": approval_status,
        "token": token,
    }
    if review_meta:
        import json
        payload["review_meta"] = json.dumps(review_meta)

    logger.info("[REVIEW-DEBUG] Saving AI review: submittal=%d, approval_status='%s', review_text_length=%d",
                submittal_item_id, approval_status, len(review_text))
    logger.info("[REVIEW-DEBUG] Review text preview: %s", review_text[:500])

    result = safe_request(
        "POST", url,
        json=payload,
        headers={"Content-Type": "application/json"},
        context=f"saving AI review for submittal {submittal_item_id}",
    )
    logger.info("[REVIEW-DEBUG] saveAiReview response: %s", str(result)[:500])
    return result if isinstance(result, dict) else {}


def download_document(url: str, dest_path: Path) -> bool:
    """Download a file from a URL (S3 presigned or direct) to a local path.

    Returns True on success, False on failure.
    """
    try:
        logger.info("[REVIEW-DEBUG] Downloading file: %s", url[:120])
        logger.info("[REVIEW-DEBUG]   → dest: %s", dest_path)
        with httpx.stream("GET", url, timeout=DOWNLOAD_TIMEOUT, follow_redirects=True) as response:
            response.raise_for_status()
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            with open(dest_path, "wb") as f:
                for chunk in response.iter_bytes(chunk_size=8192):
                    f.write(chunk)
        file_size = dest_path.stat().st_size
        logger.info("[REVIEW-DEBUG] ✓ Downloaded %s → %s (%d bytes / %.1f KB)",
                    url[:80], dest_path.name, file_size, file_size / 1024)
        return True
    except Exception as e:
        logger.error("[REVIEW-DEBUG] ✗ FAILED to download %s: %s", url[:120], e)
        return False


def _build_full_url(doc_url: str, has_full_path: bool, cdn_url: str, project_id: int | None = None, source: str = "") -> str:
    """Construct full download URL from a relative S3 key.

    When has_full_path is True, the doc_url already contains path separators
    and should be prepended with the CDN URL directly.
    When False, the URL is just a filename and needs module/project path.
    """
    # Already a full URL
    if doc_url.startswith("http://") or doc_url.startswith("https://"):
        return doc_url

    cdn_url = cdn_url.rstrip("/")

    if has_full_path:
        # doc_url already contains the full S3 path
        return f"{cdn_url}/{doc_url}"

    # For document register docs: doc_mgmt/{project_id}/docs/{doc_url}
    if project_id:
        return f"{cdn_url}/doc_mgmt/{project_id}/docs/{doc_url}"

    # For submittal uploaded docs: submittal/docs/{doc_url}
    if source == "uploaded":
        return f"{cdn_url}/submittal/docs/{doc_url}"

    # Fallback: just prepend CDN URL
    return f"{cdn_url}/{doc_url}"


def collect_document_urls(
    review_docs: dict[str, Any],
    base_url: str,
    cdn_url: str = "",
    submittal_project_id: int | None = None,
) -> list[dict[str, Any]]:
    """Extract downloadable document URLs from the AI review docs response.

    Returns a list of dicts: [{name, url, type: 'submittal'|'specification'}, ...]

    submittal_project_id is used as a fallback project_id when a linked doc or
    specification doesn't carry its own project_id in the API response.
    """
    docs = []

    # Submittal attachments (main documents to review)
    for att in review_docs.get("submittal_attachments", []):
        doc_url = att.get("doc_url", "")
        if doc_url:
            has_full_path = att.get("has_full_path", "/" in doc_url)
            project_id = att.get("project_id")
            source = att.get("source", "")
            full_url = _build_full_url(doc_url, has_full_path, cdn_url, project_id, source)
            # Bug #2 fix: use doc_url basename as final fallback so we never save as ".pdf"
            doc_url_basename = doc_url.split("/")[-1].split("_", 1)[-1]  # strip hash prefix
            docs.append({
                "name": (
                    att.get("document_name") or
                    att.get("document_number") or
                    att.get("file_name") or
                    att.get("name") or
                    doc_url_basename or
                    "unknown"
                ),
                "url": full_url,
                "type": "submittal",
                "id": att.get("id"),
            })

    # Specification documents (reference docs for comparison)
    for spec in review_docs.get("specifications", []):
        doc_url = spec.get("doc_url", "")
        if doc_url:
            has_full_path = spec.get("has_full_path", "/" in doc_url)
            # Bug #1 fix: fall back to submittal project_id if spec doesn't have one
            project_id = spec.get("project_id") or submittal_project_id
            full_url = _build_full_url(doc_url, has_full_path, cdn_url, project_id)
            docs.append({
                "name": spec.get("document_title") or spec.get("document_no") or spec.get("title", "unknown"),
                "url": full_url,
                "type": "specification",
                "id": spec.get("doc_reg_id") or spec.get("id"),
            })

    # Linked reference documents
    for link in review_docs.get("linked_documents", []):
        doc_info = link.get("doc_info", {})
        doc_url = doc_info.get("doc_url", "")
        if doc_url:
            has_full_path = doc_info.get("has_full_path", "/" in doc_url)
            # Bug #1 fix: fall back to submittal project_id if linked doc doesn't have one
            project_id = doc_info.get("project_id") or submittal_project_id
            full_url = _build_full_url(doc_url, has_full_path, cdn_url, project_id)
            docs.append({
                "name": doc_info.get("document_title") or doc_info.get("document_number") or doc_info.get("title", "unknown"),
                "url": full_url,
                "type": "reference",
                "id": doc_info.get("id"),
            })

    return docs


def download_all_documents(
    token: str,
    user_id: str,
    submittal_item_id: int,
    base_url: str,
    dest_dir: Path,
    cdn_url: str = "",
    project_id: int | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Fetch AI review doc list and download all documents.

    Returns dict with 'submittal_docs' and 'reference_docs' lists,
    each containing {name, local_path, type} dicts.
    """
    # 1. Get the doc selections
    review_docs = fetch_ai_review_docs(token, user_id, submittal_item_id, base_url)
    doc_urls = collect_document_urls(review_docs, base_url, cdn_url=cdn_url, submittal_project_id=project_id)

    if not doc_urls:
        logger.warning("No documents found for submittal %d", submittal_item_id)
        return {"submittal_docs": [], "reference_docs": []}

    logger.info("Found %d documents to download for submittal %d", len(doc_urls), submittal_item_id)

    # 2. Download each document
    submittal_docs = []
    reference_docs = []

    for doc in doc_urls:
        # Sanitize filename
        name = doc["name"].replace("/", "_").replace("\\", "_")
        if not name.lower().endswith(".pdf"):
            name += ".pdf"
        local_path = dest_dir / doc["type"] / name
        local_path.parent.mkdir(parents=True, exist_ok=True)

        success = download_document(doc["url"], local_path)
        if success:
            entry = {
                "name": doc["name"],
                "local_path": str(local_path),
                "type": doc["type"],
                "id": doc.get("id"),
            }
            if doc["type"] == "submittal":
                submittal_docs.append(entry)
            else:
                reference_docs.append(entry)

    logger.info(
        "Downloaded %d submittal docs + %d reference docs for submittal %d",
        len(submittal_docs), len(reference_docs), submittal_item_id,
    )
    return {"submittal_docs": submittal_docs, "reference_docs": reference_docs}
