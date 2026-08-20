"""Backfill the closed-RFI memory (Tool 2) from Zepth Core.

Fetches every closed RFI for a project via Core's internal listClosed endpoint
and upserts each into the Qdrant `closed_rfis` collection. Idempotent — re-runs
overwrite the same points.

Usage:
    python -m scripts.ingest_closed_rfis --project-id 108
    python -m scripts.ingest_closed_rfis --project-id 108 --dry-run
"""
from __future__ import annotations

import argparse
import logging

import httpx

from backend.config import get_settings
from backend.rfi_memory import store


def main() -> None:
    parser = argparse.ArgumentParser("ingest_closed_rfis")
    parser.add_argument("--project-id", type=int, required=True)
    parser.add_argument("--dry-run", action="store_true", help="list what would be ingested")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)

    settings = get_settings()
    base = settings.rfi_ai_callback_base_url or settings.zepth_base_url
    resp = httpx.post(
        f"{base}/request-for-information/listClosed",
        json={"project_id": args.project_id},
        headers={"X-Internal-Secret": settings.zepth_webhook_secret},
        timeout=60,
    )
    resp.raise_for_status()
    rows = (resp.json().get("data") or {}).get("rfis") or []
    print(f"{len(rows)} closed RFI(s) fetched for project {args.project_id}")

    ingested = skipped = 0
    for row in rows:
        answer = (
            row.get("official_response_comment")
            or row.get("closing_comment")
            or row.get("official_response")
            or ""
        )
        if args.dry_run:
            print(f"  would ingest: id={row.get('id')} {str(row.get('title', ''))[:60]!r} "
                  f"answer_chars={len(answer)}")
            continue
        ok = store.ingest_closed_rfi(
            project_id=args.project_id,
            rfi_id=str(row.get("id")),
            rfi_number=row.get("reference_id") or "",
            title=row.get("title") or "",
            question=row.get("description") or "",
            official_response=answer,
            rfi_type=row.get("rfi_type") or "",
            discipline=row.get("discipline") or "",
            closed_at=row.get("closed_at") or "",
            commercial_override=False,
        )
        ingested += int(ok)
        skipped += int(not ok)

    if not args.dry_run:
        print(f"ingested {ingested}, skipped {skipped} (no signed answer or Qdrant unavailable)")


if __name__ == "__main__":
    main()
