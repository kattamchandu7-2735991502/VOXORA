from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _validate_email(v: str) -> str:
    cleaned = v.strip().lower()
    if not EMAIL_RE.match(cleaned):
        raise ValueError("Please enter a valid email address.")
    return cleaned


def _validate_strong_password(v: str) -> str:
    if len(v) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if not re.search(r"[A-Z]", v):
        raise ValueError("Password must include at least one uppercase letter.")
    if not re.search(r"[a-z]", v):
        raise ValueError("Password must include at least one lowercase letter.")
    if not re.search(r"\d", v):
        raise ValueError("Password must include at least one number.")
    if not re.search(r"[^A-Za-z0-9]", v):
        raise ValueError("Password must include at least one special character.")
    return v


class DepartmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    slug: str
    code: str
    description: str
    default_sla_hours: int
    is_active: bool


class DepartmentCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    code: str = Field(..., min_length=2, max_length=10)
    description: str = ""
    default_sla_hours: int = Field(72, ge=4, le=720)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    full_name: str
    officer_id: Optional[str] = None
    email: str
    phone: str = ""
    role: str
    department_id: Optional[int] = None
    department_name: Optional[str] = None
    department_slug: Optional[str] = None
    state: str = ""
    district: str = ""
    mandal: str = ""
    ward: str = ""
    preferred_lang: str = "en"
    is_verified: bool = True
    email_verified: bool = False
    phone_verified: bool = False
    is_active: bool = True
    is_demo: bool = False
    created_at: Optional[datetime] = None


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str
    phone: str = ""
    password: str = Field(..., min_length=8, max_length=128)
    state: str = "Telangana"
    district: str = "Hyderabad"
    mandal: str = ""
    ward: str = ""
    preferred_lang: str = "en"

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return _validate_email(v)

    @field_validator("password")
    @classmethod
    def check_password(cls, v: str) -> str:
        return _validate_strong_password(v)


class LoginRequest(BaseModel):
    email: Optional[str] = None
    identifier: Optional[str] = None
    password: str


class OfficerLoginRequest(BaseModel):
    officer_id: str = Field(..., min_length=3, max_length=40)
    password: str = Field(..., min_length=1, max_length=128)


class OfficerAccountStatusUpdate(BaseModel):
    is_active: bool


class DeptOfficerCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    officer_id: Optional[str] = Field(None, max_length=40)
    email: Optional[str] = None
    password: str = Field(..., min_length=8, max_length=128)
    phone: str = ""
    state: str = "Telangana"
    district: str = "Hyderabad"
    ward: str = ""


class OTPVerifyRequest(BaseModel):
    email: str
    code: str = Field(..., min_length=4, max_length=10)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return _validate_email(v)


class PhoneOTPVerifyRequest(BaseModel):
    phone: str = Field(..., min_length=10, max_length=20)
    code: str = Field(..., min_length=4, max_length=10)


class ForgotPasswordRequest(BaseModel):
    email: str

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return _validate_email(v)


class ResetPasswordRequest(BaseModel):
    email: str
    code: str
    new_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return _validate_email(v)

    @field_validator("new_password")
    @classmethod
    def check_new_password(cls, v: str) -> str:
        return _validate_strong_password(v)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
    redirect_path: Optional[str] = None
    demo_otp: Optional[str] = None
    otp_delivery_mode: Optional[str] = None


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=120)
    phone: Optional[str] = None
    state: Optional[str] = None
    district: Optional[str] = None
    mandal: Optional[str] = None
    ward: Optional[str] = None
    preferred_lang: Optional[str] = None


class DemoAccountOut(BaseModel):
    full_name: str
    email: str
    password_hint: str
    role: str
    department_name: Optional[str] = None
    department_slug: Optional[str] = None
    ward: Optional[str] = None


class MatchedOfficerOut(BaseModel):
    officer_id: int
    full_name: str
    department_id: int
    department_name: str
    jurisdiction: str
    active_load: int
    reason: str


class EvidenceSignalOut(BaseModel):
    source: Literal["text", "voice", "audio", "image", "video", "location"]
    clue: str
    matched_sector: str


class AdditionalSectorPlan(BaseModel):
    sector: str
    department_id: Optional[int] = None
    role: str = "Supporting"
    task: str
    is_conditional: bool = False
    condition_question: str = ""
    depends_on_step: Optional[int] = 1
    step_order: int = 2
    rule: str = ""


class DuplicateCandidateOut(BaseModel):
    grievance_id: int
    tracking_id: str
    title: str
    status: str
    category: str
    similarity_pct: float
    geo_distance_km: Optional[float] = None
    time_diff_hours: Optional[float] = None
    reason: str


class MultimodalAnalyzeRequest(BaseModel):
    text: str = ""
    voice_transcript: str = ""
    language: str = "en"
    state: str = "Telangana"
    district: str = "Hyderabad"
    mandal: str = ""
    ward: str = ""
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    attachment_ids: list[int] = Field(default_factory=list)
    image_labels: list[str] = Field(default_factory=list)


class MultimodalAnalyzeResponse(BaseModel):
    detected_issue: str
    primary_sector: str
    primary_department_id: Optional[int] = None
    additional_sectors: list[AdditionalSectorPlan] = Field(default_factory=list)
    is_multi_dept: bool = False
    confidence_score: float
    verify_ai_badge: bool = False
    evidence_signals: list[EvidenceSignalOut] = Field(default_factory=list)
    conflict_alert: str = ""
    matched_officers: list[MatchedOfficerOut] = Field(default_factory=list)
    priority: str
    urgency_factors: list[str] = Field(default_factory=list)
    sentiment: str
    sentiment_note: str = "Sentiment alone does not decide priority."
    duplicates: list[DuplicateCandidateOut] = Field(default_factory=list)
    completeness: dict[str, Any] = Field(default_factory=dict)
    translated_text: str = ""
    summary: str = ""
    spam_risk: float = 0.0
    analysis_mode: Literal["live_llm", "local_ml", "demo_rules"] = "local_ml"
    vision_mode: Literal["live_vision", "ocr_only", "fallback"] = "fallback"
    analysis_id: Optional[int] = None


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1500)
    language: str = "en"


class ChatResponse(BaseModel):
    reply: str
    suggested_sector: Optional[str] = None
    referenced_tickets: list[dict[str, Any]] = Field(default_factory=list)
    analysis_mode: str = "local_ml"


class SubtaskOut(BaseModel):
    id: int
    grievance_id: int
    task_code: str = ""
    department_id: int
    department_name: str = ""
    assigned_officer_id: Optional[int] = None
    assigned_officer_name: Optional[str] = None
    step_order: int
    title: str
    description: str = ""
    is_primary: bool
    is_conditional: bool
    depends_on_subtask_id: Optional[int] = None
    condition_question: str = ""
    condition_answer: Optional[str] = None
    status: str
    acknowledged_at: Optional[datetime] = None
    accepted_at: Optional[datetime] = None
    sla_due_at: Optional[datetime] = None
    is_overdue: bool = False
    completion_notes: str = ""
    completed_at: Optional[datetime] = None
    waive_reason: str = ""
    updated_at: Optional[datetime] = None


class SubtaskCompleteRequest(BaseModel):
    completion_notes: str = Field("", max_length=1000)
    condition_answer: Optional[Literal["YES", "NO"]] = None


class SubtaskAddRequest(BaseModel):
    department_id: int
    title: str = Field(..., min_length=3, max_length=220)
    description: str = ""
    is_conditional: bool = False
    condition_question: str = ""
    depends_on_subtask_id: Optional[int] = None


class SubtaskWaiveRequest(BaseModel):
    reason: str = Field(..., min_length=5, max_length=500)


class SubtaskAssignRequest(BaseModel):
    officer_id: int


class SubtaskDeadlineRequest(BaseModel):
    sla_due_at: datetime
    reason: str = Field(..., min_length=5, max_length=500)


class SubtaskRemoveRequest(BaseModel):
    reason: str = Field(..., min_length=5, max_length=500)


class GrievanceEscalateRequest(BaseModel):
    reason: str = Field(..., min_length=5, max_length=500)


class ApproveRoutingRequest(BaseModel):
    department_id: Optional[int] = None
    officer_id: Optional[int] = None
    note: str = ""


class AttachmentOut(BaseModel):
    id: int
    file_type: str
    original_filename: str
    mime_type: str
    size_bytes: int
    extracted_text: str = ""
    is_proof: bool = False
    download_url: str
    created_at: Optional[datetime] = None


class StatusHistoryOut(BaseModel):
    id: int
    subtask_id: Optional[int] = None
    old_status: str = ""
    new_status: str
    changed_by_name: str = "System"
    changed_by_role: str = "system"
    note: str = ""
    created_at: datetime


class RemarkOut(BaseModel):
    id: int
    author_name: str = "Unknown"
    author_role: str = ""
    department_name: Optional[str] = None
    visibility: str
    content: str
    created_at: datetime


class RemarkCreate(BaseModel):
    visibility: Literal["citizen", "internal", "inter_dept"] = "citizen"
    content: str = Field(..., min_length=2, max_length=2000)


class FeedbackCreate(BaseModel):
    rating: int = Field(..., ge=1, le=5)
    comment: str = Field("", max_length=1000)


class FeedbackOut(BaseModel):
    rating: int
    comment: str
    created_at: datetime


class GrievanceCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=220)
    description: str = ""
    voice_transcript: str = ""
    original_language: str = "en"
    primary_department_id: Optional[int] = None
    primary_sector: Optional[str] = None
    priority_override: Optional[Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]] = None
    state: str = "Telangana"
    district: str = "Hyderabad"
    mandal: str = ""
    ward: str = ""
    address_text: str = ""
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    attachment_ids: list[int] = Field(default_factory=list)
    analysis_id: Optional[int] = None
    enable_multi_dept: bool = True
    override_reason: str = ""
    additional_sectors: list[AdditionalSectorPlan] = Field(default_factory=list)


class GrievanceStatusUpdate(BaseModel):
    status: Literal["IN_PROGRESS", "NEEDS_INFO", "RESOLVED", "ESCALATED", "SPAM_FLAGGED"]
    note: str = ""


class GrievanceAssignRequest(BaseModel):
    officer_id: int
    department_id: Optional[int] = None
    note: str = ""


class GrievanceMisroutedRequest(BaseModel):
    reason: str = Field(..., min_length=5, max_length=500)


class GrievanceReopenRequest(BaseModel):
    reason: str = Field(..., min_length=5, max_length=500)


class GrievanceSummaryOut(BaseModel):
    id: int
    tracking_id: str
    title: str
    description: str = ""
    voice_transcript: str = ""
    category: str
    primary_department_id: int
    primary_department_name: str
    assigned_officer_id: Optional[int] = None
    assigned_officer_name: Optional[str] = None
    citizen_name: str = ""
    citizen_contact: str = ""
    priority: str
    status: str
    state: str
    district: str
    mandal: str = ""
    ward: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    is_multi_dept: bool
    is_misrouted: bool
    verify_ai_badge: bool
    spam_risk: float
    is_overdue: bool = False
    acknowledged_at: Optional[datetime] = None
    accepted_at: Optional[datetime] = None
    external_portal_ref: str = ""
    external_integration_status: str = "Not Connected (Prototype)"
    sla_due_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    subtask_count: int = 0
    open_subtask_count: int = 0
    attachment_counts: dict[str, int] = Field(default_factory=dict)
    next_action_hint: str = ""
    subtasks_preview: list[dict[str, Any]] = Field(default_factory=list)


class GrievanceDetailOut(GrievanceSummaryOut):
    original_language: str
    translated_text: str = ""
    summary: str = ""
    address_text: str = ""
    citizen_email_masked: str = ""
    citizen_phone_masked: str = ""
    misrouted_note: str = ""
    reassign_requested_reason: str = ""
    resolution_notes: str = ""
    resolved_at: Optional[datetime] = None
    reopened_count: int = 0
    is_synthetic: bool = False
    subtasks: list[SubtaskOut] = Field(default_factory=list)
    history: list[StatusHistoryOut] = Field(default_factory=list)
    remarks: list[RemarkOut] = Field(default_factory=list)
    attachments: list[AttachmentOut] = Field(default_factory=list)
    feedback: Optional[FeedbackOut] = None
    latest_ai: Optional[dict[str, Any]] = None
    escalations: list[dict[str, Any]] = Field(default_factory=list)


class NotificationOut(BaseModel):
    id: int
    grievance_id: Optional[int] = None
    channel: str
    title: str
    message: str
    is_read: bool
    created_at: datetime


class SLAPolicyUpdate(BaseModel):
    response_hours: int = Field(..., ge=1, le=240)
    resolution_hours: int = Field(..., ge=4, le=1440)
    escalation_l1_pct: int = Field(75, ge=10, le=200)
    escalation_l2_pct: int = Field(100, ge=20, le=300)
    escalation_l3_pct: int = Field(125, ge=30, le=400)
    escalation_l4_pct: int = Field(150, ge=40, le=500)
    escalation_l5_pct: int = Field(200, ge=50, le=600)


class AdminUserCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    officer_id: Optional[str] = Field(None, max_length=40)
    email: str
    password: str = Field(..., min_length=8, max_length=128)
    role: Literal["officer", "dept_admin", "super_admin"]
    department_id: Optional[int] = None
    state: str = "Telangana"
    district: str = "Hyderabad"
    ward: str = ""

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return _validate_email(v)


class DuplicateReviewRequest(BaseModel):
    status: Literal["CONFIRMED", "DISMISSED"]


class FieldInspectionCreate(BaseModel):
    inspection_date: Optional[datetime] = None
    outcome: Literal["SCHEDULED", "REQUIRES_ACTION", "FOLLOW_UP_NEEDED", "RESOLVED"] = "SCHEDULED"
    remarks: str = Field("", max_length=1500)
    action_taken: str = Field("", max_length=1500)


class AnnouncementCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    message: str = Field(..., min_length=5, max_length=2000)
    announcement_type: Literal["UPDATE", "MAINTENANCE", "ALERT", "PUBLIC_ISSUE"] = "UPDATE"
    target_state: str = ""
    target_district: str = ""
    target_category: str = ""
