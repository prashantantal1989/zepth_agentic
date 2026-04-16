"""RFI Review service — orchestrates the 9-node graph for a single RFI."""
from __future__ import annotations

import asyncio
import argparse
import json
import logging
import time
from typing import Any

from backend.auth.user_token import UserTokenAuth
from backend.config import get_settings
from backend.rfi_review.graph import build_rfi_review_graph

logger = logging.getLogger(__name__)

_graph = None


def _get_graph():
    global _graph
    if _graph is None:
        _graph = build_rfi_review_graph()
    return _graph


async def run_rfi_review(
    *,
    rfi_id: str,
    project_id: int,
    user_id: int,
    token: str,
    client_id: int | None = None,
    dry_run: bool = False,
    selected_rag_agents: list[str] | None = None,
    trigger_form_fields: dict | None = None,
) -> dict:
    settings = get_settings()
    auth = UserTokenAuth(
        token=token,
        user_id=user_id,
        base_url=settings.zepth_base_url,
        client_id=client_id or 0,
        subdomain=settings.zepth_subdomain,
    )
    graph = _get_graph()
    start = time.time()
    _sep = "=" * 65
    logger.info("\n%s\n  RFI REVIEW AGENT v1.3  |  rfi_id=%s  project_id=%s\n%s",
                _sep, rfi_id, project_id, _sep)
    initial = {
        "rfi_id": str(rfi_id),
        "project_id": int(project_id),
        "user_id": int(user_id),
        "auth": auth,
        "_dry_run": dry_run,
        "selected_rag_agents": selected_rag_agents or [],
        "trigger_form_fields": trigger_form_fields or {},
    }
    try:
        result = await graph.ainvoke(initial)
    except Exception as e:
        logger.error("\n%s\n  RFI REVIEW AGENT  FAILED  |  rfi_id=%s  error=%s\n%s",
                     _sep, rfi_id, e, _sep)
        logger.exception("rfi review graph failed: %s", e)
        # Mark AI review as failed (like submittal review pattern)
        try:
            from backend.rfi_review import api_helpers as rfi_tools
            rfi_tools.update_ai_review_status(
                rfi_id=rfi_id, project_id=project_id, auth=auth,
                status="failed", error_message=str(e)[:500],
            )
        except Exception:
            logger.warning("Failed to update AI review status to 'failed'")
        return {"error": str(e), "rfi_id": rfi_id}
    result["processing_time_ms"] = int((time.time() - start) * 1000)
    note = result.get("ai_review_note") or {}
    note["processing_time_ms"] = result["processing_time_ms"]
    logger.info("\n%s\n  RFI REVIEW AGENT  DONE  |  rfi_id=%s  time=%dms  confidence=%s\n%s",
                _sep, rfi_id, result["processing_time_ms"],
                note.get("confidence_label", "?"), _sep)
    return note


def _cli():
    parser = argparse.ArgumentParser("rfi_review_service")
    parser.add_argument("--rfi-id", required=True)
    parser.add_argument("--project-id", type=int, required=True)
    parser.add_argument("--user-id", type=int, required=True)
    parser.add_argument("--token", required=True, help="Zepth user token")
    parser.add_argument("--client-id", type=int, default=0)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    note = asyncio.run(
        run_rfi_review(
            rfi_id=args.rfi_id,
            project_id=args.project_id,
            user_id=args.user_id,
            token=args.token,
            client_id=args.client_id,
            dry_run=args.dry_run,
        )
    )
    print(json.dumps(note, indent=2, default=str))


if __name__ == "__main__":
    _cli()
