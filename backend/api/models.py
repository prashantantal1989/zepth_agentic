from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator


def _reject_undefined(v: Any) -> Any:
    """Reject JS undefined/null values that the frontend may send as strings."""
    if isinstance(v, str) and v.strip().lower() in ("undefined", "null", "none", ""):
        raise ValueError(f"Invalid value: {v!r} — check that user_id and project_id are set before calling the API")
    return v


class AgentChatRequest(BaseModel):
    """Request from the React app — includes the user's own Zepth JWT."""

    query: str
    project_id: str
    history: list[dict[str, str]] = Field(default_factory=list)
    token: str
    user_id: str
    client_id: str = ""
    agent_type: str = "doc_register"
    analysis_mode: Optional[str] = None
    upload_id: Optional[str] = None
    reference_upload_id: Optional[str] = None

    @field_validator("user_id", "project_id", mode="before")
    @classmethod
    def validate_ids(cls, v: Any) -> Any:
        return _reject_undefined(v)


class ChatResponse(BaseModel):
    agent: str
    mode: str
    project_id: Optional[str]
    query: str
    response: dict[str, Any]


class KPIRequest(BaseModel):
    """Request body for KPI endpoint — carries user auth."""

    token: str
    user_id: str
    client_id: str = ""


class KPIResponse(BaseModel):
    project_id: int
    timestamp: str
    kpis: dict[str, Any]


class DailyReportRequest(BaseModel):
    """Request body for daily report endpoint — carries user auth."""

    token: str
    user_id: str
    client_id: str = ""


class DailyReportResponse(BaseModel):
    project_id: int
    timestamp: str
    kpis: dict[str, Any]


class AgentInfo(BaseModel):
    id: str
    name: str
    description: str
    icon: str


class AgentListResponse(BaseModel):
    agents: list[AgentInfo]


class SupervisorChatRequest(BaseModel):
    """Request for the supervisor endpoint — no agent_type needed."""

    query: str
    project_id: str
    history: list[dict[str, str]] = Field(default_factory=list)
    token: str
    user_id: str
    client_id: str = ""
    analysis_mode: Optional[str] = None
    platform: Optional[str] = None  # "core" → filter catalog to core_ agents only

    @field_validator("user_id", "project_id", mode="before")
    @classmethod
    def validate_ids(cls, v: Any) -> Any:
        return _reject_undefined(v)


class SupervisorChatResponse(BaseModel):
    agent: str = "supervisor"
    mode: str = "supervisor"
    project_id: Optional[str] = None
    query: str
    response: dict[str, Any]
    confidence: Optional[str] = None
    agents_consulted: list[str] = Field(default_factory=list)
    citations: list[dict[str, Any]] = Field(default_factory=list)
    query_plan: Optional[dict[str, Any]] = None
    errors: dict[str, Any] = Field(default_factory=dict)
    execution_time_ms: int = 0


class DrawingUploadResponse(BaseModel):
    upload_id: str
    status: str
    filename: str


class DrawingStatusResponse(BaseModel):
    upload_id: str
    status: str
    filename: Optional[str] = None
    page_count: Optional[int] = None
    processing_time_ms: Optional[int] = None
    error: Optional[str] = None


class HealthResponse(BaseModel):
    status: str


class SubmittalReviewTriggerRequest(BaseModel):
    """Request to trigger an automatic AI submittal review."""

    submittal_item_id: int
    project_id: str
    token: str
    user_id: str
    client_id: str = ""
    selected_rag_agents: list[str] = Field(default_factory=list)
    upload_id: Optional[str] = None  # Pre-processed drawing upload_id from frontend


class SubmittalReviewTriggerResponse(BaseModel):
    """Immediate response after triggering a review."""

    submittal_item_id: int
    status: str  # "pending" | "already_running" | "error"
    message: str = ""


class GeminiAnnotationTriggerRequest(BaseModel):
    """Request to trigger Gemini Vision analysis on a submittal PDF."""

    submittal_item_id: int
    project_id: str
    token: str
    user_id: str
    client_id: str = ""


class GeminiAnnotationTriggerResponse(BaseModel):
    """Immediate response after triggering Gemini Vision analysis."""

    submittal_item_id: int
    status: str  # "pending" | "already_running"
    message: str = ""


class UpdateAnnotationStatusRequest(BaseModel):
    """Update the accept/reject status of a single annotation."""

    submittal_item_id: int
    annotation_id: str
    status: str  # "accepted" | "rejected" | "pending"
    token: str = ""
    user_id: str = ""


class BulkAnnotationStatusRequest(BaseModel):
    """Update the accept/reject status of all annotations for a submittal."""

    submittal_item_id: int
    status: str  # "accepted" | "rejected" | "pending"
    token: str = ""
    user_id: str = ""


class RFIReviewTriggerRequest(BaseModel):
    """Request to trigger an automatic AI RFI pre-review.

    token/user_id default empty: a server-side `review_started` ping carries no
    user context — it authenticates with X-Internal-Secret and the run falls back
    to the AI service account.
    """

    rfi_id: str
    project_id: int
    user_id: int = 0
    token: str = ""
    client_id: int = 0
    event: str = ""
    selected_rag_agents: list[str] = []
    rfi_type: str = ""
    floors_selected: list[str] = []
    discipline: str = ""
    spec_section: str = ""
    drawing_refs: str = ""
    ai_ref_doc_ids: list[int] = []


class RfiMemoryIngestRequest(BaseModel):
    """One closed RFI (question + signed answer) for the Tool-2 memory."""

    project_id: int
    rfi_id: str
    rfi_number: str = ""
    title: str = ""
    question: str = ""
    official_response: str = ""
    rfi_type: str = ""
    discipline: str = ""
    closed_at: str = ""
    commercial_override: bool = False


class RfiMemorySearchRequest(BaseModel):
    project_id: int
    query: str
    limit: int = 5


class RfiMemoryDeleteRequest(BaseModel):
    project_id: int
    rfi_id: str


class RFIReviewTriggerResponse(BaseModel):
    rfi_id: str
    status: str  # "pending" | "already_running" | "error"
    message: str = ""


class AnnotateUploadRequest(BaseModel):
    """Request to annotate an already-uploaded PDF using a natural language prompt."""

    upload_id: str
    user_prompt: str
    annotation_id: str = ""  # optional override key; defaults to upload_id


class AnnotateUploadResponse(BaseModel):
    """Response after prompt-based Gemini annotation of an uploaded PDF."""

    annotation_id: str
    status: str           # "completed" | "failed"
    annotation_count: int
    message: str = ""
    viewer_url: str = ""  # /api/submittal-review/gemini-annotations/{annotation_id}
    annotations: list[dict] = []  # full annotation objects for direct frontend use
    document_url: str = ""        # URL to serve the uploaded PDF in Syncfusion viewer


class DrawingReviewTriggerRequest(BaseModel):
    """Request to trigger an AI drawing-vs-drawing review."""

    primary_upload_id: str
    reference_upload_ids: list[str] = Field(default_factory=list)
    project_id: str
    token: str
    user_id: str
    client_id: str = ""
    selected_rag_agents: list[str] = Field(default_factory=list)
    user_message: str = ""


class DrawingReviewTriggerResponse(BaseModel):
    """Immediate response after triggering a drawing review."""

    job_id: str
    status: str  # "pending" | "already_running"
    message: str = ""


class DrawingReviewJobResponse(BaseModel):
    """Polling response for a drawing review job."""

    job_id: str
    status: str  # "pending" | "processing" | "completed" | "failed"
    review_text: Optional[str] = None
    review_meta: Optional[dict] = None
    error: Optional[str] = None
