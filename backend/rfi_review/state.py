from typing import TypedDict, Any


class RFIReviewState(TypedDict, total=False):
    rfi_id: str
    project_id: int
    user_id: int
    auth: Any  # UserTokenAuth

    rfi_data: dict
    form_fields: dict

    is_revision: bool
    prior_rfi_id: str | None

    duplicate_match: dict | None
    related_rfis: list        # memory hits below dup threshold (Tool 2)
    precedent_rfis: list      # top closed-RFI precedents injected into context (Tool 2)

    retrieval_plan: dict
    floor_required: bool
    _early_stop: bool
    _dry_run: bool

    register_scan: dict       # no-attachment Document Register scan (Tool 1)
    ifc_docs: dict
    drawing_analyses: list
    drawings_skipped: list
    spec_chunks: list
    code_chunks: list
    materials_data: dict
    doc_register_result: dict
    prior_rfi_data: dict
    gap_analysis: dict
    gap_context: str

    assembled_context: str
    context_token_count: int
    draft_response: str | None

    drawings_reviewed: list
    evidence_citations: list
    confidence_score: float
    flags: list
    escalation_triggers: list
    ai_review_note: dict
    processing_time_ms: int

    selected_rag_agents: list
    trigger_form_fields: dict

    attachment_texts: list       # [{name, extracted_text, is_drawing?}]
    ai_ref_doc_texts: list       # [{name, extracted_text}]
    attachment_drawing_analyses: list  # vision analyses of uploaded drawing attachments (Node 1)
    _start_time: float           # time.time() set in Node 1 for elapsed tracking
