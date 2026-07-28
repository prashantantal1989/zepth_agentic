"""Read/write Gemini Vision annotation JSON files.

Annotations are stored as:
  {upload_dir}/annotations/{submittal_item_id}.json
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

from backend.config import get_settings

logger = logging.getLogger(__name__)


def _ann_path(submittal_item_id: int) -> Path:
    settings = get_settings()
    d = Path(settings.upload_dir) / "annotations"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{submittal_item_id}.json"


def save_annotations(submittal_item_id: int, annotations: list[dict]) -> None:
    """Save (overwrite) all annotations for a submittal."""
    path = _ann_path(submittal_item_id)
    data = {
        "submittal_item_id": submittal_item_id,
        "annotations": annotations,
        "status": "completed",
        "total": len(annotations),
    }
    path.write_text(json.dumps(data, indent=2))
    logger.info("[GEMINI-STORE] Saved %d annotations for submittal %d → %s",
                len(annotations), submittal_item_id, path)


def load_annotations(submittal_item_id: int) -> dict | None:
    """Return the full annotations dict, or None if not found."""
    path = _ann_path(submittal_item_id)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except Exception as e:
        logger.error("[GEMINI-STORE] Failed to read annotations for submittal %d: %s",
                     submittal_item_id, e)
        return None


def update_one_status(submittal_item_id: int, annotation_id: str, status: str) -> bool:
    """Update status for a single annotation. Returns True on success."""
    data = load_annotations(submittal_item_id)
    if not data:
        return False
    updated = False
    for ann in data.get("annotations", []):
        if ann.get("id") == annotation_id:
            ann["status"] = status
            updated = True
            break
    if updated:
        _ann_path(submittal_item_id).write_text(json.dumps(data, indent=2))
    return updated


def update_all_status(submittal_item_id: int, status: str) -> bool:
    """Update status for all annotations. Returns True on success."""
    data = load_annotations(submittal_item_id)
    if not data:
        return False
    for ann in data.get("annotations", []):
        ann["status"] = status
    _ann_path(submittal_item_id).write_text(json.dumps(data, indent=2))
    return True
