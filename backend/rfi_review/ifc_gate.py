"""IFC gate — enforces Purpose of Issue=Construction + Published Transmittal."""
from __future__ import annotations

import asyncio
import logging
import time

from backend.config import get_settings
from backend.rfi_review import api_helpers as tx_tools

logger = logging.getLogger(__name__)

_CACHE: dict[tuple[int, int], tuple[float, dict]] = {}
_TTL = 3600.0


async def build_ifc_docs(auth, project_id: int, contractor_id: int) -> dict:
    key = (project_id, contractor_id)
    now = time.time()
    if key in _CACHE:
        ts, data = _CACHE[key]
        if now - ts < _TTL:
            return data

    def _build():
        purpose = get_settings().rfi_ifc_purpose_filter
        logger.info("[IFC-GATE] Fetching transmittals: project_id=%s purpose_issue_filter=%r", project_id, purpose)
        trs = tx_tools.get_transmittal_by_tab(
            project_id=project_id,
            purpose_issue_filter=purpose,
            auth=auth,
            to_company=contractor_id,
        ) or []
        logger.info("[IFC-GATE] getTransmittalByTab returned %d transmittal(s)", len(trs) if isinstance(trs, list) else 0)
        ifc_docs: dict[int, dict] = {}
        for tr in trs if isinstance(trs, list) else []:
            tid = tr.get("id") or tr.get("transmittal_id")
            tref = tr.get("transmittal_ref") or tr.get("reference") or str(tid)
            tname = tr.get("transmittal_name") or tr.get("name") or tr.get("subject") or tref
            dt = tr.get("date_transmitted") or tr.get("sent_date") or ""
            docs = tx_tools.get_transmittal_docs(
                transmittal_id=tid, project_id=project_id, auth=auth
            ) or []
            for d in docs if isinstance(docs, list) else []:
                doc_id = d.get("document_id") or d.get("id")
                if doc_id is None:
                    continue
                ifc_docs[doc_id] = {
                    "transmittal_ref": tref,
                    "transmittal_name": tname,
                    "date_transmitted": dt,
                    "revision": d.get("revision", ""),
                    "doc_number": d.get("doc_number") or d.get("document_number", ""),
                    "doc_title": (
                        d.get("document_title") or d.get("doc_title")
                        or d.get("title") or d.get("doc_name") or ""
                    ),
                }
        logger.info("[IFC-GATE] Built IFC doc whitelist: %d document(s)", len(ifc_docs))
        return ifc_docs

    data = await asyncio.to_thread(_build)
    _CACHE[key] = (now, data)
    return data
