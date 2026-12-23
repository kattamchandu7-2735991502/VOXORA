from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Department(Base):
    __tablename__ = "departments"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), unique=True, nullable=False)
    slug = Column(String(80), unique=True, nullable=False, index=True)
    code = Column(String(10), unique=True, nullable=False)
    description = Column(Text, default="")
    default_sla_hours = Column(Integer, default=72, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    users = relationship("User", back_populates="department")
    sla_policies = relationship("SLAPolicy", back_populates="department", cascade="all, delete-orphan")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(120), nullable=False)
    officer_id = Column(String(40), unique=True, nullable=True, index=True)
    email = Column(String(180), unique=True, nullable=False, index=True)
    phone = Column(String(24), default="")
    password_hash = Column(String(255), nullable=False)
    role = Column(String(30), nullable=False, index=True)  # citizen | officer | dept_admin | super_admin
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True, index=True)
    state = Column(String(80), default="Telangana")
    district = Column(String(80), default="Hyderabad")
    mandal = Column(String(80), default="Serilingampally")
    ward = Column(String(80), default="Ward 104")
    preferred_lang = Column(String(10), default="en")
    is_verified = Column(Boolean, default=True, nullable=False)
    email_verified = Column(Boolean, default=False, nullable=False)
    phone_verified = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    is_demo = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    department = relationship("Department", back_populates="users")


class OtpCode(Base):
    __tablename__ = "otp_codes"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(180), nullable=False, index=True)
    purpose = Column(String(20), nullable=False)  # verify | reset
    code = Column(String(10), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class Grievance(Base):
    __tablename__ = "grievances"
    __table_args__ = (
        Index("ix_grievances_state_district", "state", "district"),
        Index("ix_grievances_status_priority", "status", "priority"),
    )

    id = Column(Integer, primary_key=True, index=True)
    tracking_id = Column(String(48), unique=True, nullable=False, index=True)
    title = Column(String(220), nullable=False)
    description = Column(Text, nullable=False)
    voice_transcript = Column(Text, default="")
    original_language = Column(String(10), default="en", nullable=False)
    translated_text = Column(Text, default="")
    summary = Column(Text, default="")
    category = Column(String(120), nullable=False, index=True)

    primary_department_id = Column(Integer, ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False, index=True)
    assigned_officer_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    citizen_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    priority = Column(String(20), default="MEDIUM", nullable=False)  # LOW | MEDIUM | HIGH | CRITICAL
    priority_level = Column(String(4), default="P2", nullable=False, index=True)  # P0 | P1 | P2 | P3
    priority_score = Column(Float, default=0.0, nullable=False)
    priority_factors_json = Column(Text, default="{}")
    priority_explanation = Column(Text, default="")
    recommended_action = Column(Text, default="")
    estimated_people_affected = Column(Integer, default=10, nullable=False)
    emergency_flag = Column(Boolean, default=False, nullable=False)
    priority_needs_review = Column(Boolean, default=False, nullable=False)
    priority_overridden = Column(Boolean, default=False, nullable=False)
    priority_evaluated_at = Column(DateTime(timezone=True), nullable=True)
    status = Column(String(30), default="SUBMITTED", nullable=False)

    state = Column(String(80), nullable=False)
    district = Column(String(80), nullable=False)
    mandal = Column(String(80), default="")
    ward = Column(String(80), default="")
    address_text = Column(String(300), default="")
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)

    is_multi_dept = Column(Boolean, default=False, nullable=False)
    is_misrouted = Column(Boolean, default=False, nullable=False)
    misrouted_note = Column(Text, default="")
    reassign_requested_reason = Column(Text, default="")
    verify_ai_badge = Column(Boolean, default=False, nullable=False)
    spam_risk = Column(Float, default=0.0, nullable=False)
    duplicate_of_id = Column(Integer, ForeignKey("grievances.id", ondelete="SET NULL"), nullable=True)
    resolution_notes = Column(Text, default="")

    acknowledged_at = Column(DateTime(timezone=True), nullable=True)
    accepted_at = Column(DateTime(timezone=True), nullable=True)
    external_portal_ref = Column(String(120), default="")
    external_integration_status = Column(String(80), default="Not Connected (Prototype)")

    sla_due_at = Column(DateTime(timezone=True), nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    reopened_count = Column(Integer, default=0, nullable=False)
    group_id = Column(Integer, ForeignKey("complaint_groups.id", ondelete="SET NULL"), nullable=True, index=True)
    is_synthetic = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    primary_department = relationship("Department", foreign_keys=[primary_department_id])
    assigned_officer = relationship("User", foreign_keys=[assigned_officer_id])
    citizen = relationship("User", foreign_keys=[citizen_id])
    subtasks = relationship("GrievanceSubtask", back_populates="grievance", order_by="GrievanceSubtask.step_order", cascade="all, delete-orphan")
    history = relationship("StatusHistory", back_populates="grievance", order_by="StatusHistory.created_at", cascade="all, delete-orphan")
    remarks = relationship("Remark", back_populates="grievance", order_by="Remark.created_at", cascade="all, delete-orphan")
    attachments = relationship("Attachment", back_populates="grievance", cascade="all, delete-orphan")
    ai_analyses = relationship("AIAnalysis", back_populates="grievance", cascade="all, delete-orphan")
    feedback = relationship("Feedback", back_populates="grievance", uselist=False, cascade="all, delete-orphan")
    escalations = relationship("Escalation", back_populates="grievance", cascade="all, delete-orphan")
    priority_history = relationship("PriorityHistory", back_populates="grievance", order_by="PriorityHistory.created_at.desc()", cascade="all, delete-orphan")


class PriorityHistory(Base):
    __tablename__ = "priority_history"

    id = Column(Integer, primary_key=True, index=True)
    grievance_id = Column(Integer, ForeignKey("grievances.id", ondelete="CASCADE"), nullable=False, index=True)
    old_level = Column(String(4), default="")
    new_level = Column(String(4), nullable=False)
    old_score = Column(Float, default=0.0, nullable=False)
    new_score = Column(Float, default=0.0, nullable=False)
    change_type = Column(String(30), default="ai_initial", nullable=False)  # ai_initial | ai_recalc | officer_approved | officer_override
    reason = Column(Text, default="")
    changed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    grievance = relationship("Grievance", back_populates="priority_history")
    changed_by = relationship("User")


class GrievanceSubtask(Base):
    __tablename__ = "grievance_subtasks"

    id = Column(Integer, primary_key=True, index=True)
    grievance_id = Column(Integer, ForeignKey("grievances.id", ondelete="CASCADE"), nullable=False, index=True)
    task_code = Column(String(48), default="", index=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False, index=True)
    assigned_officer_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    step_order = Column(Integer, default=1, nullable=False)
    title = Column(String(220), nullable=False)
    description = Column(Text, default="")
    is_primary = Column(Boolean, default=False, nullable=False)
    is_conditional = Column(Boolean, default=False, nullable=False)
    depends_on_subtask_id = Column(Integer, ForeignKey("grievance_subtasks.id", ondelete="SET NULL"), nullable=True)
    condition_question = Column(String(280), default="")
    condition_answer = Column(String(10), nullable=True)  # YES | NO | None
    status = Column(String(30), default="PENDING", nullable=False)
    # IN_PROGRESS | PENDING | BLOCKED_BY_DEPENDENCY | NOT_REQUIRED | COMPLETED | WAIVED | ESCALATED

    acknowledged_at = Column(DateTime(timezone=True), nullable=True)
    accepted_at = Column(DateTime(timezone=True), nullable=True)
    sla_due_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    completion_notes = Column(Text, default="")
    waived_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    waive_reason = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    grievance = relationship("Grievance", back_populates="subtasks")
    department = relationship("Department")
    assigned_officer = relationship("User", foreign_keys=[assigned_officer_id])
    waived_by = relationship("User", foreign_keys=[waived_by_id])


class StatusHistory(Base):
    __tablename__ = "status_history"

    id = Column(Integer, primary_key=True, index=True)
    grievance_id = Column(Integer, ForeignKey("grievances.id", ondelete="CASCADE"), nullable=False, index=True)
    subtask_id = Column(Integer, ForeignKey("grievance_subtasks.id", ondelete="SET NULL"), nullable=True)
    old_status = Column(String(30), default="")
    new_status = Column(String(30), nullable=False)
    changed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    note = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    grievance = relationship("Grievance", back_populates="history")
    changed_by = relationship("User")


class Remark(Base):
    __tablename__ = "remarks"

    id = Column(Integer, primary_key=True, index=True)
    grievance_id = Column(Integer, ForeignKey("grievances.id", ondelete="CASCADE"), nullable=False, index=True)
    author_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    visibility = Column(String(20), default="citizen", nullable=False)  # citizen | internal | inter_dept
    content = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    grievance = relationship("Grievance", back_populates="remarks")
    author = relationship("User")
    department = relationship("Department")


class Attachment(Base):
    __tablename__ = "attachments"

    id = Column(Integer, primary_key=True, index=True)
    grievance_id = Column(Integer, ForeignKey("grievances.id", ondelete="CASCADE"), nullable=True, index=True)
    uploaded_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    file_type = Column(String(20), nullable=False)  # image | audio | pdf
    original_filename = Column(String(255), nullable=False)
    stored_filename = Column(String(255), unique=True, nullable=False)
    mime_type = Column(String(120), nullable=False)
    size_bytes = Column(Integer, nullable=False)
    extracted_text = Column(Text, default="")
    is_proof = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    grievance = relationship("Grievance", back_populates="attachments")


class AIAnalysis(Base):
    __tablename__ = "ai_analyses"

    id = Column(Integer, primary_key=True, index=True)
    grievance_id = Column(Integer, ForeignKey("grievances.id", ondelete="CASCADE"), nullable=True, index=True)
    analyzed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    input_text = Column(Text, default="")
    voice_transcript = Column(Text, default="")
    image_count = Column(Integer, default=0, nullable=False)
    detected_issue = Column(String(300), default="")
    primary_sector = Column(String(120), nullable=False)
    additional_sectors_json = Column(Text, default="[]")
    confidence_score = Column(Float, default=0.0, nullable=False)
    evidence_signals_json = Column(Text, default="[]")
    conflict_alert = Column(Text, default="")
    priority = Column(String(20), default="MEDIUM", nullable=False)
    urgency_factors_json = Column(Text, default="[]")
    sentiment = Column(String(30), default="Neutral")
    duplicates_json = Column(Text, default="[]")
    completeness_json = Column(Text, default="{}")
    translated_text = Column(Text, default="")
    summary = Column(Text, default="")
    spam_risk = Column(Float, default=0.0, nullable=False)
    analysis_mode = Column(String(30), default="local_ml", nullable=False)
    vision_mode = Column(String(30), default="fallback", nullable=False)
    final_human_sector = Column(String(120), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    grievance = relationship("Grievance", back_populates="ai_analyses")


class DuplicateMatch(Base):
    __tablename__ = "duplicate_matches"

    id = Column(Integer, primary_key=True, index=True)
    grievance_id = Column(Integer, ForeignKey("grievances.id", ondelete="CASCADE"), nullable=False, index=True)
    matched_grievance_id = Column(Integer, ForeignKey("grievances.id", ondelete="CASCADE"), nullable=False, index=True)
    similarity_score = Column(Float, nullable=False)
    geo_distance_km = Column(Float, nullable=True)
    time_diff_hours = Column(Float, nullable=True)
    reason = Column(Text, default="")
    reviewed_status = Column(String(20), default="PENDING", nullable=False)  # PENDING | CONFIRMED | DISMISSED
    reviewed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class SLAPolicy(Base):
    __tablename__ = "sla_policies"
    __table_args__ = (UniqueConstraint("department_id", "priority", name="uq_sla_dept_priority"),)

    id = Column(Integer, primary_key=True, index=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="CASCADE"), nullable=False)
    priority = Column(String(20), nullable=False)  # LOW | MEDIUM | HIGH | CRITICAL
    response_hours = Column(Integer, default=12, nullable=False)
    resolution_hours = Column(Integer, default=72, nullable=False)
    escalation_l1_pct = Column(Integer, default=75, nullable=False)
    escalation_l2_pct = Column(Integer, default=100, nullable=False)
    escalation_l3_pct = Column(Integer, default=125, nullable=False)
    escalation_l4_pct = Column(Integer, default=150, nullable=False)
    escalation_l5_pct = Column(Integer, default=200, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    department = relationship("Department", back_populates="sla_policies")


class Escalation(Base):
    __tablename__ = "escalations"

    id = Column(Integer, primary_key=True, index=True)
    grievance_id = Column(Integer, ForeignKey("grievances.id", ondelete="CASCADE"), nullable=False, index=True)
    subtask_id = Column(Integer, ForeignKey("grievance_subtasks.id", ondelete="SET NULL"), nullable=True)
    level = Column(Integer, default=1, nullable=False)
    escalated_to_role = Column(String(30), default="dept_admin", nullable=False)
    escalated_to_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reason = Column(Text, default="")
    status = Column(String(20), default="OPEN", nullable=False)  # OPEN | ACKNOWLEDGED | RESOLVED
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    grievance = relationship("Grievance", back_populates="escalations")


class Feedback(Base):
    __tablename__ = "feedback"

    id = Column(Integer, primary_key=True, index=True)
    grievance_id = Column(Integer, ForeignKey("grievances.id", ondelete="CASCADE"), unique=True, nullable=False)
    citizen_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    rating = Column(Integer, nullable=False)
    comment = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    grievance = relationship("Grievance", back_populates="feedback")


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    grievance_id = Column(Integer, ForeignKey("grievances.id", ondelete="SET NULL"), nullable=True)
    channel = Column(String(20), default="in_app", nullable=False)  # in_app | sms_mock | email_mock
    title = Column(String(180), nullable=False)
    message = Column(Text, nullable=False)
    is_read = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    actor_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_role = Column(String(30), default="system", nullable=False)
    actor_label = Column(String(120), default="system", nullable=False)
    action = Column(String(100), nullable=False, index=True)
    entity_type = Column(String(60), default="")
    entity_id = Column(String(60), default="")
    details_json = Column(Text, default="{}")
    ip_address = Column(String(60), default="")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class ComplaintGroup(Base):
    __tablename__ = "complaint_groups"

    id = Column(Integer, primary_key=True, index=True)
    group_code = Column(String(48), unique=True, nullable=False, index=True)
    title = Column(String(220), nullable=False)
    category = Column(String(120), nullable=False)
    state = Column(String(80), nullable=False)
    district = Column(String(80), nullable=False)
    ward = Column(String(80), default="")
    primary_department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(30), default="ACTIVE", nullable=False)
    complaint_count = Column(Integer, default=1, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    primary_department = relationship("Department")


class ExternalIntegration(Base):
    __tablename__ = "external_integrations"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(140), nullable=False)
    domain = Column(String(180), nullable=False)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True, index=True)
    integration_type = Column(String(30), default="handoff", nullable=False)  # api | webhook | handoff
    endpoint_url = Column(String(280), default="")
    auth_configured = Column(Boolean, default=False, nullable=False)
    status = Column(String(40), default="HANDOFF_ONLY", nullable=False)  # ACTIVE | HANDOFF_ONLY | DEGRADED | DISABLED
    notes = Column(Text, default="")
    last_synced_at = Column(DateTime(timezone=True), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    department = relationship("Department")


class IntegrationLog(Base):
    __tablename__ = "integration_logs"

    id = Column(Integer, primary_key=True, index=True)
    integration_id = Column(Integer, ForeignKey("external_integrations.id", ondelete="CASCADE"), nullable=False, index=True)
    grievance_id = Column(Integer, ForeignKey("grievances.id", ondelete="CASCADE"), nullable=False, index=True)
    subtask_id = Column(Integer, ForeignKey("grievance_subtasks.id", ondelete="SET NULL"), nullable=True)
    task_code = Column(String(48), default="")
    status = Column(String(30), default="HANDOFF_CREATED", nullable=False)  # HANDOFF_CREATED | SIMULATED | SUCCESS | FAILED
    attempt_count = Column(Integer, default=1, nullable=False)
    message = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    integration = relationship("ExternalIntegration")
    grievance = relationship("Grievance")


class FieldInspection(Base):
    __tablename__ = "field_inspections"

    id = Column(Integer, primary_key=True, index=True)
    grievance_id = Column(Integer, ForeignKey("grievances.id", ondelete="CASCADE"), nullable=False, index=True)
    inspector_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    inspection_date = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    outcome = Column(String(40), default="SCHEDULED", nullable=False)  # SCHEDULED | REQUIRES_ACTION | FOLLOW_UP_NEEDED | RESOLVED
    remarks = Column(Text, default="")
    action_taken = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    grievance = relationship("Grievance")
    inspector = relationship("User")
    department = relationship("Department")


class Announcement(Base):
    __tablename__ = "announcements"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    announcement_type = Column(String(40), default="UPDATE", nullable=False)  # UPDATE | MAINTENANCE | ALERT | PUBLIC_ISSUE
    target_state = Column(String(80), default="")
    target_district = Column(String(80), default="")
    target_category = Column(String(120), default="")
    created_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    recipients_notified = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    created_by = relationship("User")
