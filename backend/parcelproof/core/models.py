"""Pydantic models: the single source of truth for API bodies and report.json.
TypeScript types in apps/web are generated from the OpenAPI schema built from these."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Role = Literal["customer", "reviewer"]
SessionMode = Literal["unboxing", "packing", "followup"]
Step = Literal["label", "sealed", "open", "unpack", "flatlay", "empty_box"]
STEPS: tuple[Step, ...] = ("label", "sealed", "open", "unpack", "flatlay", "empty_box")
PACKING_STEPS: tuple[Step, ...] = ("flatlay", "sealed")
EventType = Literal["step", "skip", "segment_start", "interrupted", "stop"]
ItemStatus = Literal["observed", "partial", "not_observed", "inconclusive"]
ClaimType = Literal["missing", "wrong", "damaged"]
ClaimOutcome = Literal["supported", "contradicted", "unverified"]
EvidenceStrength = Literal["strong", "moderate", "weak"]
Binding = Literal["bound", "mismatch", "unverified"]
VerifierAnswer = Literal["yes", "no", "unsure"]
DecisionAction = Literal["replace", "refund", "more_info", "decline"]
CaseStatus = Literal["queued", "analyzing", "ready", "failed"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# ---------------------------------------------------------------- errors


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody


# ---------------------------------------------------------------- auth


class LoginRequest(Strict):
    email: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=1, max_length=200)


class UserOut(BaseModel):
    user_id: str
    email: str
    display_name: str
    role: Role
    seller_id: str | None = None


class LoginResponse(BaseModel):
    token: str
    user: UserOut


# ---------------------------------------------------------------- catalog and orders


class CatalogItem(BaseModel):
    item_id: str
    name: str
    phrases: list[str]
    quantity: int = Field(ge=1)
    size_class: Literal["small", "medium", "large"]
    critical: bool = False
    description: str | None = None
    reference_image: str | None = None


class Product(BaseModel):
    product_id: str
    seller_id: str
    title: str
    model_number: str | None = None
    reference_image: str | None = None
    items: list[CatalogItem]


class OrderSummary(BaseModel):
    order_id: str
    product_id: str
    title: str
    seller_id: str
    status: str
    created_at: str
    case_id: str | None = None
    case_status: CaseStatus | None = None


class SellerOrder(OrderSummary):
    customer_name: str


class OrderDetail(OrderSummary):
    model_number: str | None = None
    customer_id: str
    items: list[CatalogItem]


# ---------------------------------------------------------------- capture sessions


class StartSessionRequest(Strict):
    order_id: str = Field(min_length=1, max_length=64)
    mode: SessionMode = "unboxing"


class CaptureConfig(BaseModel):
    """Live-hint thresholds and time limits for the capture screen (config/pipeline.yaml: capture)."""

    soft_warning_s: int
    hard_stop_s: int
    hint_interval_ms: int
    dark_brightness: float
    blur_laplacian: float
    motion_diff: float
    still_diff: float
    still_hold_s: float
    flatlay_stills: int


class StartSessionResponse(BaseModel):
    session_id: str
    nonce: str
    started_at: str
    mode: SessionMode
    steps: list[Step]
    chunk_seconds: int
    max_chunk_bytes: int
    capture: CaptureConfig


class ChunkReceipt(BaseModel):
    seq: int
    received_at: str
    sha256_b64: str
    duplicate: bool = False


class SessionEventRequest(Strict):
    type: EventType
    step: Step | None = None
    offset_ms: int | None = Field(default=None, ge=0, le=60 * 60 * 1000)
    segment: int = Field(default=0, ge=0, le=1000)
    mime_type: str | None = Field(default=None, max_length=100)


class SessionEventReceipt(BaseModel):
    event_id: int
    received_at: str


class ClaimItem(Strict):
    item_id: str = Field(min_length=1, max_length=64)
    type: ClaimType


class Claim(Strict):
    all_good: bool
    items: list[ClaimItem] = Field(default_factory=list, max_length=50)
    note: str | None = Field(default=None, max_length=2000)


class FinalizeRequest(Strict):
    claim: Claim


class FinalizeResponse(BaseModel):
    case_id: str
    claim_stated_at: str
    chunks_received: int


# ---------------------------------------------------------------- cases (report fields grow in M3)


class StoredClaim(Claim):
    stated_at: str


class CaseDecision(BaseModel):
    action: DecisionAction
    reason: str
    by: str
    at: str


class EvidenceCheck(BaseModel):
    """One detector box and the verifier's answer about its crop."""

    frame_id: str
    step: Step | None = None
    t: float | None = Field(default=None, description="seconds into playback.mp4; None for stills")
    box: list[float] = Field(description="x0, y0, x1, y1 as fractions of the frame")
    det_score: float
    verifier: VerifierAnswer
    object_seen: str = ""
    reason: str = ""


class ItemResult(BaseModel):
    item_id: str
    name: str
    expected_qty: int
    status: ItemStatus
    qty_seen: int
    reason: str = Field(description="rule code from decide.py")
    explanation: str = Field(description="the rule code in plain words")
    critical: bool = False
    evidence: list[EvidenceCheck] = Field(default_factory=list)
    flatlay_verifier: VerifierAnswer | None = None
    annotated: str | None = Field(default=None, description="frame_id of the annotated still that shows it best")


class StepResult(BaseModel):
    step: Step
    recorded: bool
    skipped: bool
    passed: bool
    reason: str | None = None
    usable_frames: int = 0
    stills: int = 0


class CoverageResult(BaseModel):
    full: bool
    steps: list[StepResult]


class BindingOut(BaseModel):
    status: Binding
    method: Literal["qr", "label_text", "none"]
    detail: str = ""


class IntegritySummary(BaseModel):
    chunks: int
    missing_seq: list[int]
    checksums_ok: bool
    realtime_ok: bool
    wall_s: float
    media_s: float
    discontinuities: int = Field(description="interruptions plus long gaps between chunks")
    chain_heads: dict[str, str] = Field(description="session_id -> hash-chain head")


class ClaimOutcomeOut(BaseModel):
    item_id: str
    type: ClaimType
    outcome: ClaimOutcome
    reason: str
    explanation: str


class ReportNote(BaseModel):
    item_id: str
    code: str
    text: str


class EvidenceQuality(BaseModel):
    """What the customer sees: good or limited, why, and one tip."""

    level: Literal["good", "limited"]
    reasons: list[str] = Field(default_factory=list)
    tip: str | None = None


class RiskSignal(BaseModel):
    code: str
    detail: str


class MainProductOut(BaseModel):
    """The main-product check (P1): is the product in the box the one the listing names?"""

    item_id: str | None = Field(default=None, description="the catalog item treated as the main product")
    status: Literal["match", "mismatch", "inconclusive"]
    reason: str = Field(description="rule code from decide.py")
    explanation: str
    verifier: VerifierAnswer | None = None
    product_seen: str = ""
    text_seen: str = Field(default="", description="brand or model text the verifier and OCR read")
    frame_id: str | None = None


class ReportModels(BaseModel):
    detector: str
    verifier: str
    prompt_version: str


class Report(BaseModel):
    """report.json. Its SHA-256 is in the signed manifest; risk_signals are shown to reviewers only."""

    report_version: Literal[1] = 1
    case_id: str
    order_id: str
    session_ids: list[str]
    created_at: str
    pipeline_version: str
    config_sha256: str
    evidence_strength: EvidenceStrength
    weaknesses: list[str] = Field(default_factory=list)
    quality: EvidenceQuality
    coverage: CoverageResult
    binding: BindingOut
    integrity: IntegritySummary
    items: list[ItemResult]
    claim: StoredClaim
    claim_outcomes: list[ClaimOutcomeOut] = Field(default_factory=list)
    notes: list[ReportNote] = Field(default_factory=list)
    risk_signals: list[RiskSignal] = Field(default_factory=list)
    main_product: MainProductOut | None = None
    models: ReportModels
    signing_key_fingerprint: str


class VerifyFileCheck(BaseModel):
    path: str
    ok: bool
    problem: str | None = None


class ArchiveOut(BaseModel):
    """The locked copy of the signed manifest in Amazon S3, checked against the local one on every request."""

    store: Literal["Amazon S3"] = "Amazon S3"
    status: Literal["match", "mismatch", "unreachable"]
    region: str
    archived_at: str
    lock_mode: str | None = None
    retain_until: str | None = None


class VerifyResponse(BaseModel):
    """Everything the public Verify page needs. Raw bytes are base64 so the browser hashes exactly what
    was signed."""

    case_id: str
    manifest_b64: str
    signature_b64: str
    report_b64: str
    public_key_pem: str
    fingerprint: str
    server_ok: bool
    files_checked: int
    failures: list[VerifyFileCheck] = Field(default_factory=list)
    archive: ArchiveOut | None = None


class CaseOut(BaseModel):
    case_id: str
    order_id: str
    title: str
    status: CaseStatus
    created_at: str
    items: list[CatalogItem] = Field(default_factory=list)  # what the order should contain
    claim: StoredClaim
    evidence_strength: EvidenceStrength | None = None
    report: Report | None = None
    agent_output: dict | None = None
    decision: CaseDecision | None = None
    notice_draft: str | None = None
    notice_sent_at: str | None = None
    media: dict[str, str] = Field(default_factory=dict, description="playback and frame:{frame_id} -> 5-minute URL")
    waiting_for_model_host: bool = False
    viewer_role: Literal["customer", "reviewer"] = "customer"
    step_marks: list[StepMark] = Field(default_factory=list, description="reviewers: where each step starts")
    claims_30d: int | None = Field(default=None, description="reviewers: this customer's cases in the last 30 days")


# ---------------------------------------------------------------- M4: reviewer, notices, notifications, trace


class StepMark(BaseModel):
    step: Step
    t: float = Field(description="seconds into playback.mp4")


class SendNoticeRequest(Strict):
    text: str | None = Field(default=None, min_length=10, max_length=1500,
                             description="the customer's edited notice; omit to send the draft as is")


class SendNoticeResponse(BaseModel):
    notice_sent_at: str


class DecisionRequest(Strict):
    action: DecisionAction
    reason: str = Field(min_length=5, max_length=1000)


class ReviewCaseSummary(BaseModel):
    case_id: str
    order_id: str
    title: str
    customer_name: str
    status: CaseStatus
    created_at: str
    claim_all_good: bool
    claim_types: list[ClaimType]
    evidence_strength: EvidenceStrength | None = None
    notice_sent_at: str | None = None
    decision: DecisionAction | None = None
    claims_30d: int


class NotificationOut(BaseModel):
    notification_id: str
    case_id: str | None
    kind: str
    body: str
    created_at: str
    read_at: str | None = None


class NotificationList(BaseModel):
    unread: int
    items: list[NotificationOut]


class MarkReadRequest(Strict):
    ids: list[str] = Field(default_factory=list, max_length=200, description="empty marks all as read")


class AuditEntry(BaseModel):
    ts: str
    actor: str
    actor_label: str | None = None  # a person's display name; None for the worker, agent and system
    event: str
    details: dict


class AgentToolCall(BaseModel):
    kind: str
    tool: str
    action: str
    decision: Literal["allow", "deny"]
    policy_ids: list[str]
    outcome: str
    ms: int = 0


class AgentRunOut(BaseModel):
    run_id: str
    kind: str
    model_id: str | None
    accepted: bool
    fallback_reason: str | None
    duration_ms: int | None
    created_at: str
    tool_calls: list[AgentToolCall]


class TraceOut(BaseModel):
    audit_chain_ok: bool  # the whole log is one unbroken chain
    case_chain_ok: bool  # every audit row of this case is on the chain from the newest row back to genesis
    off_chain: int  # rows elsewhere in the log that are not on that chain
    audit: list[AuditEntry]
    agent_runs: list[AgentRunOut]


class AskRequest(Strict):
    question: str = Field(min_length=3, max_length=500)


class AskResponse(BaseModel):
    answer: str
    source: Literal["agent", "template"]
    run_id: str


CaseOut.model_rebuild()
