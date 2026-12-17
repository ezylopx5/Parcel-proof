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


class CaseOut(BaseModel):
    case_id: str
    order_id: str
    title: str
    status: CaseStatus
    created_at: str
    items: list[CatalogItem] = Field(default_factory=list)  # what the order should contain
    claim: StoredClaim
    evidence_strength: EvidenceStrength | None = None
    report: dict | None = None
    agent_output: dict | None = None
    decision: CaseDecision | None = None
    notice_draft: str | None = None
    notice_sent_at: str | None = None
    media: dict[str, str] = Field(default_factory=dict)
    waiting_for_model_host: bool = False
