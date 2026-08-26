from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings

# Resolve .env from project root (parent of backend/)
_ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    zepth_subdomain: str = "dev3.zepth.io"
    zepth_base_url: str = "https://dev2.zepth.io/api"
    openai_api_key: str
    default_project_id: int = 249
    refresh_buffer: int = 120  # seconds before token expiry to trigger refresh
    qdrant_url: str = ""
    qdrant_api_key: str = ""
    langchain_tracing_v2: str = "false"
    langchain_api_key: str = ""
    langchain_project: str = "Document_AI"

    # S3/CDN settings for document downloads
    zepth_cdn_url: str = "https://devcdn.zepth.io/"

    # Drawing review settings
    upload_dir: str = "uploads/drawings"
    oda_converter_path: str = ""  # path to ODAFileConverter binary; empty = auto-detect
    max_upload_size_mb: int = 100
    vision_dpi: int = 300  # DPI for vision analysis images (300 DPI needed for small text on A0/A1 sheets)
    ocr_dpi: int = 300     # DPI for OCR of scanned PDFs

    # Zepth Core (new platform) API base URL
    core_api_base_url: str = "http://localhost:4000/api"

    # Gemini Vision annotation settings
    gemini_api_key: str = ""
    gemini_vision_model: str = "gemini-2.0-flash-001"  # pinned version for deterministic results
    gemini_max_pages: int = 8  # max PDF pages to analyze per submittal

    # RFI Review agent settings (v1.3)
    zepth_service_token: str = ""
    zepth_webhook_secret: str = ""
    ai_drawing_cap: int = 8
    ai_context_token_cap: int = 3500
    ai_materials_schedule_path: str = "data/materials_schedule"
    ai_service_account_id: int = 0
    rfi_draft_model: str = "gpt-4o-2024-11-20"
    rfi_planner_model: str = "gpt-4o-2024-11-20"
    rfi_vision_model: str = "gpt-4o-mini"
    rfi_ifc_purpose_filter: str = "Issued for Construction"

    # RFI Process Owner — Tool 1 (Drafter)
    # Write-back base for rfi-ai routes; empty → fall back to zepth_base_url
    rfi_ai_callback_base_url: str = ""
    # Drafts scoring below this are saved held_back (no suggested_response, no adopt)
    rfi_confidence_floor: float = 0.55

    # Tool 1 — Document Register scan (no-attachment fallback):
    # whole-catalog metadata match → judge top N → deep-read top K
    rfi_scan_enabled: bool = True
    rfi_scan_sim_threshold: float = 0.30
    rfi_scan_judge_max: int = 8
    rfi_scan_deep_read_max: int = 3

    # RFI Process Owner — Tool 2 (Memory: closed-RFI corpus)
    # Similarity ≥ dup_threshold → duplicate_match; [related, dup) → related RFIs
    rfi_dup_threshold: float = 0.85
    rfi_related_threshold: float = 0.70

    # RFI Process Owner — Tool 5 (Manager: one AI process owner per RFI)
    rfi_step_default_days: int = 5           # steps without deadline_days (flagged in warnings)
    rfi_deadzone_rungs_days: str = "2,4,6"   # nudge/firm/escalate — days after submission with no workflow
    rfi_step_rungs_days: str = "-2,0,1,3"    # reminder/deadline-day/lead/exec — vs each active step's due date
    rfi_manager_tick_minutes: int = 15       # safety-net sweep (events are the real trigger)

    @field_validator("zepth_base_url", "rfi_ai_callback_base_url")
    @classmethod
    def _strip_trailing_slash(cls, v: str) -> str:
        return v.rstrip("/")

    model_config = {"env_file": str(_ENV_FILE), "env_file_encoding": "utf-8"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
