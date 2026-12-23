from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from .auth import mask_email
from .config import settings
from .models import (
    Attachment,
    AuditLog,
    Department,
    Escalation,
    Grievance,
    GrievanceSubtask,
    Notification,
    SLAPolicy,
    StatusHistory,
    User,
)

STATE_CODES = {
    "Telangana": "TS",
    "Maharashtra": "MH",
    "Karnataka": "KA",
    "Tamil Nadu": "TN",
    "Uttar Pradesh": "UP",
    "Delhi": "DL",
    "Kerala": "KL",
    "West Bengal": "WB",
    "Gujarat": "GJ",
    "Rajasthan": "RJ",
}

ALLOWED_IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_PDF_EXT = {".pdf"}
ALLOWED_AUDIO_EXT = {".mp3", ".wav", ".webm", ".m4a", ".ogg"}
ALLOWED_VIDEO_EXT = {".mp4", ".mov", ".mkv", ".avi", ".webm"}


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def generate_tracking_id(db: Session, state: str, dept_code: str) -> str:
    st_code = STATE_CODES.get(state, (state[:2] or "IN").upper())
    st_code = re.sub(r"[^A-Z]", "", st_code)[:3] or "IN"
    d_code = re.sub(r"[^A-Z]", "", dept_code.upper())[:4] or "GEN"
    count = db.query(func.count(Grievance.id)).scalar() or 0
    seq = count + 1
    while True:
        tid = f"VXR-2026-{st_code}-{d_code}-{seq:04d}"
        if not db.query(Grievance.id).filter(Grievance.tracking_id == tid).first():
            return tid
        seq += 1


def log_audit(
    db: Session,
    actor: Optional[User],
    action: str,
    entity_type: str = "",
    entity_id: Any = "",
    details: Optional[dict[str, Any]] = None,
    ip_address: str = "",
) -> None:
    actor_label = "system"
    actor_role = "system"
    actor_id = None
    if actor:
        actor_id = actor.id
        actor_role = actor.role
        actor_label = f"{actor.full_name} ({mask_email(actor.email)})"
    db.add(
        AuditLog(
            actor_id=actor_id,
            actor_role=actor_role,
            actor_label=actor_label,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id),
            details_json=json.dumps(details or {}, default=str),
            ip_address=ip_address,
        )
    )


def notify_user(
    db: Session,
    user_id: Optional[int],
    title: str,
    message: str,
    grievance_id: Optional[int] = None,
    channel: str = "in_app",
) -> None:
    if not user_id:
        return
    db.add(
        Notification(
            user_id=user_id,
            grievance_id=grievance_id,
            channel=channel,
            title=title,
            message=message,
        )
    )


def get_sla_hours(db: Session, department_id: int, priority: str) -> int:
    pol = (
        db.query(SLAPolicy)
        .filter(SLAPolicy.department_id == department_id, SLAPolicy.priority == priority)
        .first()
    )
    if pol:
        return pol.resolution_hours
    dept = db.query(Department).filter(Department.id == department_id).first()
    base = dept.default_sla_hours if dept else 72
    mult = {"CRITICAL": 0.35, "HIGH": 0.65, "MEDIUM": 1.0, "LOW": 1.5}.get(priority, 1.0)
    return max(6, int(round(base * mult)))


def pick_least_loaded_officer(
    db: Session,
    department_id: int,
    state: str = "",
    district: str = "",
    ward: str = "",
) -> Optional[User]:
    officers = (
        db.query(User)
        .filter(User.role == "officer", User.department_id == department_id, User.is_active.is_(True))
        .all()
    )
    if not officers:
        return None

    def key_fn(o: User):
        open_tickets = (
            db.query(func.count(Grievance.id))
            .filter(
                Grievance.assigned_officer_id == o.id,
                Grievance.status.notin_(["RESOLVED", "SPAM_FLAGGED"]),
            )
            .scalar()
            or 0
        )
        open_tasks = (
            db.query(func.count(GrievanceSubtask.id))
            .filter(
                GrievanceSubtask.assigned_officer_id == o.id,
                GrievanceSubtask.status.in_(["IN_PROGRESS", "PENDING", "ESCALATED"]),
            )
            .scalar()
            or 0
        )
        s_match = 0 if state and o.state.lower() == state.lower() else 1
        d_match = 0 if district and o.district.lower() == district.lower() else 1
        w_match = 0 if ward and o.ward.lower() == ward.lower() else 1
        return (s_match, d_match, w_match, open_tickets + open_tasks, o.id)

    return min(officers, key=key_fn)


def _check_magic_bytes(header: bytes, file_type: str, ext: str) -> bool:
    if file_type == "image":
        if ext in {".jpg", ".jpeg"}:
            return header.startswith(b"\xff\xd8\xff")
        if ext == ".png":
            return header.startswith(b"\x89PNG\r\n\x1a\n")
        if ext == ".webp":
            return header.startswith(b"RIFF") and b"WEBP" in header[:16]
    if file_type == "pdf":
        return header.startswith(b"%PDF-")
    if file_type == "audio":
        return (
            header.startswith(b"ID3")
            or header.startswith(b"\xff\xfb")
            or header.startswith(b"\xff\xf3")
            or header.startswith(b"\xff\xf2")
            or header.startswith(b"RIFF")
            or header.startswith(b"\x1a\x45\xdf\xa3")  # webm/mkv
            or header.startswith(b"OggS")
            or b"ftyp" in header[:16]  # m4a/mp4
        )
    if file_type == "video":
        return (
            b"ftyp" in header[:16]  # mp4/mov
            or header.startswith(b"\x1a\x45\xdf\xa3")  # webm/mkv
            or (header.startswith(b"RIFF") and b"AVI " in header[:16])
        )
    return False


async def save_uploaded_file(
    db: Session,
    upload: UploadFile,
    user: User,
    grievance_id: Optional[int] = None,
    is_proof: bool = False,
) -> Attachment:
    orig_name = Path(upload.filename or "file").name
    ext = Path(orig_name).suffix.lower()
    mime = (upload.content_type or "").lower()

    if ext in ALLOWED_IMAGE_EXT:
        file_type = "image"
        max_bytes = settings.MAX_IMAGE_BYTES
    elif ext in ALLOWED_PDF_EXT:
        file_type = "pdf"
        max_bytes = settings.MAX_IMAGE_BYTES
    elif ext == ".webm" and mime.startswith("video/"):
        file_type = "video"
        max_bytes = settings.MAX_VIDEO_BYTES
    elif ext in ALLOWED_AUDIO_EXT:
        file_type = "audio"
        max_bytes = settings.MAX_AUDIO_BYTES
    elif ext in ALLOWED_VIDEO_EXT:
        file_type = "video"
        max_bytes = settings.MAX_VIDEO_BYTES
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file extension '{ext}'. Allowed: JPG, PNG, WEBP, PDF, MP3, WAV, M4A, OGG, MP4, MOV, WEBM, MKV.",
        )

    content = await upload.read()
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > max_bytes:
        limit_mb = max_bytes // (1024 * 1024)
        raise HTTPException(status_code=400, detail=f"File exceeds {limit_mb} MB limit.")

    if not _check_magic_bytes(content[:32], file_type, ext):
        raise HTTPException(
            status_code=400,
            detail="File content does not match its extension (magic byte validation failed).",
        )

    if file_type == "image" and not mime.startswith("image/") and mime not in {"", "application/octet-stream"}:
        raise HTTPException(status_code=400, detail="Invalid MIME type for image.")
    if file_type == "pdf" and mime not in {"application/pdf", "", "application/octet-stream"}:
        raise HTTPException(status_code=400, detail="Invalid MIME type for PDF.")
    if file_type == "audio" and not (mime.startswith("audio/") or mime in {"video/webm", "", "application/octet-stream"}):
        raise HTTPException(status_code=400, detail="Invalid MIME type for audio.")
    if file_type == "video" and not (mime.startswith("video/") or mime in {"", "application/octet-stream"}):
        raise HTTPException(status_code=400, detail="Invalid MIME type for video.")

    stored_name = f"{uuid.uuid4().hex}{ext}"
    out_path = settings.UPLOAD_DIR / stored_name
    out_path.write_bytes(content)

    extracted_text = ""
    if file_type == "image":
        from .ai_engine import extract_ocr_text

        extracted_text = extract_ocr_text(out_path)

    att = Attachment(
        grievance_id=grievance_id,
        uploaded_by_id=user.id,
        file_type=file_type,
        original_filename=orig_name[:250],
        stored_filename=stored_name,
        mime_type=mime or "application/octet-stream",
        size_bytes=len(content),
        extracted_text=extracted_text,
        is_proof=is_proof,
    )
    db.add(att)
    db.commit()
    db.refresh(att)
    return att


def run_escalation_sweep(db: Session, actor: Optional[User] = None) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    created_count = 0
    grievances_checked = 0
    subtasks_checked = 0
    details: list[dict[str, Any]] = []

    open_grievances = (
        db.query(Grievance)
        .filter(Grievance.status.notin_(["RESOLVED", "SPAM_FLAGGED"]), Grievance.sla_due_at.isnot(None))
        .all()
    )
    for g in open_grievances:
        grievances_checked += 1
        due = _ensure_utc(g.sla_due_at)
        if not due or due >= now:
            continue
        overdue_hours = round((now - due).total_seconds() / 3600.0, 1)
        level = 1 if overdue_hours < 12 else (2 if overdue_hours < 36 else (3 if overdue_hours < 72 else (4 if overdue_hours < 120 else 5)))
        existing = (
            db.query(Escalation)
            .filter(
                Escalation.grievance_id == g.id,
                Escalation.subtask_id.is_(None),
                Escalation.status == "OPEN",
                Escalation.level >= level,
            )
            .first()
        )
        if existing:
            continue

        dept_admin = (
            db.query(User)
            .filter(User.role == "dept_admin", User.department_id == g.primary_department_id, User.is_active.is_(True))
            .first()
        )
        super_admin = db.query(User).filter(User.role == "super_admin", User.is_active.is_(True)).first()
        target_role = "super_admin" if level >= 4 else "dept_admin"
        target_user = super_admin if target_role == "super_admin" else (dept_admin or super_admin)

        esc = Escalation(
            grievance_id=g.id,
            level=level,
            escalated_to_role=target_role,
            escalated_to_user_id=target_user.id if target_user else None,
            reason=f"Primary SLA breached by {overdue_hours}h (Level {level} escalation).",
            status="OPEN",
        )
        db.add(esc)
        if g.status != "ESCALATED":
            old_status = g.status
            g.status = "ESCALATED"
            db.add(
                StatusHistory(
                    grievance_id=g.id,
                    old_status=old_status,
                    new_status="ESCALATED",
                    changed_by_id=actor.id if actor else None,
                    note=f"Automated SLA escalation sweep (Level {level}, {overdue_hours}h overdue).",
                )
            )
        if target_user:
            notify_user(
                db,
                target_user.id,
                f"SLA Escalation L{level}: {g.tracking_id}",
                f"{g.title} is {overdue_hours}h past its SLA target and requires intervention.",
                grievance_id=g.id,
            )
        notify_user(
            db,
            g.citizen_id,
            f"Escalated: {g.tracking_id}",
            f"Your complaint has been escalated to Level {level} priority review for faster resolution.",
            grievance_id=g.id,
        )
        created_count += 1
        details.append({"tracking_id": g.tracking_id, "type": "grievance", "level": level, "overdue_hours": overdue_hours})

    open_subtasks = (
        db.query(GrievanceSubtask)
        .filter(
            GrievanceSubtask.status.in_(["IN_PROGRESS", "PENDING"]),
            GrievanceSubtask.sla_due_at.isnot(None),
        )
        .all()
    )
    for st in open_subtasks:
        subtasks_checked += 1
        due = _ensure_utc(st.sla_due_at)
        if not due or due >= now:
            continue
        overdue_hours = round((now - due).total_seconds() / 3600.0, 1)
        level = 1 if overdue_hours < 12 else (2 if overdue_hours < 36 else 3)
        existing = (
            db.query(Escalation)
            .filter(
                Escalation.grievance_id == st.grievance_id,
                Escalation.subtask_id == st.id,
                Escalation.status == "OPEN",
            )
            .first()
        )
        if existing:
            continue
        parent = st.grievance
        dept_admin = (
            db.query(User)
            .filter(User.role == "dept_admin", User.department_id == st.department_id, User.is_active.is_(True))
            .first()
        )
        st.status = "ESCALATED"
        db.add(
            Escalation(
                grievance_id=st.grievance_id,
                subtask_id=st.id,
                level=level,
                escalated_to_role="dept_admin",
                escalated_to_user_id=dept_admin.id if dept_admin else None,
                reason=f"Sub-task #{st.step_order} ({st.title}) SLA breached by {overdue_hours}h.",
                status="OPEN",
            )
        )
        if dept_admin:
            notify_user(
                db,
                dept_admin.id,
                f"Sub-task Overdue: {parent.tracking_id}",
                f"Step {st.step_order} '{st.title}' is {overdue_hours}h overdue.",
                grievance_id=parent.id,
            )
        if parent.assigned_officer_id and parent.assigned_officer_id != st.assigned_officer_id:
            notify_user(
                db,
                parent.assigned_officer_id,
                f"Supporting Dept Stalled: {parent.tracking_id}",
                f"Step {st.step_order} '{st.title}' is {overdue_hours}h overdue and escalated to its Dept Admin.",
                grievance_id=parent.id,
            )
        created_count += 1
        details.append({"tracking_id": parent.tracking_id, "type": f"subtask#{st.step_order}", "level": level, "overdue_hours": overdue_hours})

    log_audit(
        db,
        actor,
        "ESCALATION_SWEEP_RUN",
        "system",
        "sweep",
        {"grievances_checked": grievances_checked, "subtasks_checked": subtasks_checked, "created": created_count},
    )
    db.commit()
    return {
        "grievances_checked": grievances_checked,
        "subtasks_checked": subtasks_checked,
        "escalations_created": created_count,
        "details": details,
        "ran_at": now.isoformat(),
    }


def generate_task_code(db: Session, dept_code: str) -> str:
    d_code = re.sub(r"[^A-Z]", "", (dept_code or "GEN").upper())[:3] or "GEN"
    count = db.query(func.count(GrievanceSubtask.id)).scalar() or 0
    seq = count + 1
    while True:
        code = f"VOX-{d_code}-{seq:03d}"
        if not db.query(GrievanceSubtask.id).filter(GrievanceSubtask.task_code == code).first():
            return code
        seq += 1


def mask_phone(phone: str) -> str:
    cleaned = re.sub(r"\D", "", phone or "")
    if len(cleaned) < 4:
        return "—"
    return f"******{cleaned[-4:]}"


def ensure_schema_columns(engine, db: Session) -> None:
    """Safely add new columns to an existing SQLite DB and backfill task codes."""
    from sqlalchemy import inspect, text

    insp = inspect(engine)
    tables = set(insp.get_table_names())
    if "users" in tables:
        u_cols = {c["name"] for c in insp.get_columns("users")}
        with engine.begin() as conn:
            if "officer_id" not in u_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN officer_id VARCHAR(40)"))
            if "email_verified" not in u_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN email_verified BOOLEAN DEFAULT 0"))
            if "phone_verified" not in u_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN phone_verified BOOLEAN DEFAULT 0"))
            conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_officer_id ON users (officer_id)"))

    if "grievances" in tables:
        g_cols = {c["name"] for c in insp.get_columns("grievances")}
        with engine.begin() as conn:
            if "acknowledged_at" not in g_cols:
                conn.execute(text("ALTER TABLE grievances ADD COLUMN acknowledged_at DATETIME"))
            if "accepted_at" not in g_cols:
                conn.execute(text("ALTER TABLE grievances ADD COLUMN accepted_at DATETIME"))
            if "external_portal_ref" not in g_cols:
                conn.execute(text("ALTER TABLE grievances ADD COLUMN external_portal_ref VARCHAR(120) DEFAULT ''"))
            if "external_integration_status" not in g_cols:
                conn.execute(text("ALTER TABLE grievances ADD COLUMN external_integration_status VARCHAR(80) DEFAULT 'Not Connected (Prototype)'"))
            if "group_id" not in g_cols:
                conn.execute(text("ALTER TABLE grievances ADD COLUMN group_id INTEGER"))
            if "priority_level" not in g_cols:
                conn.execute(text("ALTER TABLE grievances ADD COLUMN priority_level VARCHAR(4) DEFAULT 'P2'"))
            if "priority_score" not in g_cols:
                conn.execute(text("ALTER TABLE grievances ADD COLUMN priority_score FLOAT DEFAULT 0"))
            if "priority_factors_json" not in g_cols:
                conn.execute(text("ALTER TABLE grievances ADD COLUMN priority_factors_json TEXT DEFAULT '{}'"))
            if "priority_explanation" not in g_cols:
                conn.execute(text("ALTER TABLE grievances ADD COLUMN priority_explanation TEXT DEFAULT ''"))
            if "recommended_action" not in g_cols:
                conn.execute(text("ALTER TABLE grievances ADD COLUMN recommended_action TEXT DEFAULT ''"))
            if "estimated_people_affected" not in g_cols:
                conn.execute(text("ALTER TABLE grievances ADD COLUMN estimated_people_affected INTEGER DEFAULT 10"))
            if "emergency_flag" not in g_cols:
                conn.execute(text("ALTER TABLE grievances ADD COLUMN emergency_flag BOOLEAN DEFAULT 0"))
            if "priority_needs_review" not in g_cols:
                conn.execute(text("ALTER TABLE grievances ADD COLUMN priority_needs_review BOOLEAN DEFAULT 0"))
            if "priority_overridden" not in g_cols:
                conn.execute(text("ALTER TABLE grievances ADD COLUMN priority_overridden BOOLEAN DEFAULT 0"))
            if "priority_evaluated_at" not in g_cols:
                conn.execute(text("ALTER TABLE grievances ADD COLUMN priority_evaluated_at DATETIME"))
    if "grievance_subtasks" in tables:
        s_cols = {c["name"] for c in insp.get_columns("grievance_subtasks")}
        with engine.begin() as conn:
            if "task_code" not in s_cols:
                conn.execute(text("ALTER TABLE grievance_subtasks ADD COLUMN task_code VARCHAR(48) DEFAULT ''"))
            if "acknowledged_at" not in s_cols:
                conn.execute(text("ALTER TABLE grievance_subtasks ADD COLUMN acknowledged_at DATETIME"))
            if "accepted_at" not in s_cols:
                conn.execute(text("ALTER TABLE grievance_subtasks ADD COLUMN accepted_at DATETIME"))

    # Backfill missing task_codes on existing subtasks
    missing = db.query(GrievanceSubtask).filter((GrievanceSubtask.task_code == "") | (GrievanceSubtask.task_code.is_(None))).all()
    if missing:
        for st in missing:
            code = st.department.code if st.department else "GEN"
            st.task_code = generate_task_code(db, code)
            db.flush()
        db.commit()


def record_external_handoffs(db: Session, g: Grievance) -> list[dict[str, Any]]:
    """Create honest handoff/integration log entries for every department involved in a complaint."""
    from .models import ExternalIntegration, IntegrationLog

    dept_ids = {g.primary_department_id}
    sub_by_dept: dict[int, GrievanceSubtask] = {}
    for st in g.subtasks:
        dept_ids.add(st.department_id)
        sub_by_dept[st.department_id] = st

    created: list[dict[str, Any]] = []
    integrations = (
        db.query(ExternalIntegration)
        .filter(ExternalIntegration.department_id.in_(list(dept_ids)), ExternalIntegration.is_active.is_(True))
        .all()
    )
    for integ in integrations:
        st = sub_by_dept.get(integ.department_id)
        exists = (
            db.query(IntegrationLog)
            .filter(
                IntegrationLog.integration_id == integ.id,
                IntegrationLog.grievance_id == g.id,
                IntegrationLog.subtask_id == (st.id if st else None),
            )
            .first()
        )
        if exists:
            continue
        if integ.integration_type == "handoff" or not integ.auth_configured or not integ.endpoint_url:
            st_flag = "HANDOFF_CREATED"
            msg = (
                f"Official handoff record created for {integ.name} ({integ.domain}). "
                "No live external API is configured — officials can process using VOXORA reference."
            )
        else:
            st_flag = "SIMULATED"
            msg = (
                f"Queued external sync for {integ.name} ({integ.domain}) — sandbox mode "
                "(no live government API call executed)."
            )
        log = IntegrationLog(
            integration_id=integ.id,
            grievance_id=g.id,
            subtask_id=st.id if st else None,
            task_code=st.task_code if st else "",
            status=st_flag,
            attempt_count=1,
            message=msg,
        )
        db.add(log)
        created.append({"integration": integ.name, "status": st_flag})
    if created:
        g.external_portal_ref = f"HANDOFF-{len(created)}-PORTAL(S)"
        g.external_integration_status = "Manual Handoff Ready (No Live Gov API)"
    return created


def detect_complaint_groups(db: Session) -> dict[str, Any]:
    """Group related open complaints in the same ward + category without merging/deleting any ID."""
    from collections import defaultdict
    from .models import ComplaintGroup

    open_rows = (
        db.query(Grievance)
        .filter(Grievance.status.notin_(["RESOLVED", "SPAM_FLAGGED"]))
        .all()
    )
    buckets: dict[tuple[str, str, str], list[Grievance]] = defaultdict(list)
    for g in open_rows:
        loc_key = (g.ward or g.mandal or g.district or "unknown").strip().lower()
        buckets[(g.category, g.district.strip().lower(), loc_key)].append(g)

    groups_created = 0
    groups_updated = 0
    for (cat, _dist_low, _loc_low), members in buckets.items():
        if len(members) < 2:
            continue
        rep = members[0]
        existing = (
            db.query(ComplaintGroup)
            .filter(
                ComplaintGroup.category == cat,
                ComplaintGroup.district == rep.district,
                ComplaintGroup.ward == (rep.ward or ""),
            )
            .first()
        )
        if existing:
            existing.complaint_count = len(members)
            for m in members:
                m.group_id = existing.id
            groups_updated += 1
        else:
            count = db.query(func.count(ComplaintGroup.id)).scalar() or 0
            grp = ComplaintGroup(
                group_code=f"GRP-2026-{count + 1:03d}",
                title=f"Recurring {cat} issue in {rep.ward or rep.district}",
                category=cat,
                state=rep.state,
                district=rep.district,
                ward=rep.ward or "",
                primary_department_id=rep.primary_department_id,
                status="ACTIVE",
                complaint_count=len(members),
            )
            db.add(grp)
            db.flush()
            for m in members:
                m.group_id = grp.id
            groups_created += 1
    db.commit()
    return {"groups_created": groups_created, "groups_updated": groups_updated}


def serialize_subtask(st: GrievanceSubtask) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    due = _ensure_utc(st.sla_due_at)
    is_overdue = bool(due and due < now and st.status in {"IN_PROGRESS", "PENDING", "ESCALATED"})
    return {
        "id": st.id,
        "grievance_id": st.grievance_id,
        "task_code": st.task_code or f"VOX-{(st.department.code if st.department else 'GEN')[:3]}-{st.id:03d}",
        "department_id": st.department_id,
        "department_name": st.department.name if st.department else "",
        "assigned_officer_id": st.assigned_officer_id,
        "assigned_officer_name": st.assigned_officer.full_name if st.assigned_officer else None,
        "step_order": st.step_order,
        "title": st.title,
        "description": st.description,
        "is_primary": st.is_primary,
        "is_conditional": st.is_conditional,
        "depends_on_subtask_id": st.depends_on_subtask_id,
        "condition_question": st.condition_question,
        "condition_answer": st.condition_answer,
        "status": st.status,
        "acknowledged_at": st.acknowledged_at,
        "accepted_at": st.accepted_at,
        "sla_due_at": st.sla_due_at,
        "is_overdue": is_overdue,
        "completion_notes": st.completion_notes,
        "completed_at": st.completed_at,
        "waive_reason": st.waive_reason,
        "updated_at": st.updated_at,
    }


def _next_action_hint(g: Grievance) -> str:
    if g.status == "RESOLVED":
        return "Completed"
    if g.status == "SPAM_FLAGGED":
        return "Review spam flag"
    if g.status == "NEEDS_INFO":
        return "Awaiting citizen reply"
    if g.verify_ai_badge:
        return "Verify AI detection"
    if g.is_misrouted:
        return "Reassign department"
    if g.status == "ESCALATED":
        return "Immediate SLA action"
    open_sub = [s for s in g.subtasks if s.status in {"IN_PROGRESS", "PENDING", "ESCALATED"}]
    if open_sub:
        return f"Step {open_sub[0].step_order}: {open_sub[0].status.replace('_', ' ').title()}"
    if g.status == "ASSIGNED":
        return "Start inspection"
    return "Continue resolution"


def serialize_grievance_summary(g: Grievance, viewer: Optional[User] = None) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    due = _ensure_utc(g.sla_due_at)
    is_overdue = bool(due and due < now and g.status not in {"RESOLVED", "SPAM_FLAGGED"})
    open_subs = sum(1 for s in g.subtasks if s.status in {"IN_PROGRESS", "PENDING", "BLOCKED_BY_DEPENDENCY", "ESCALATED"})
    img_c = sum(1 for a in g.attachments if a.file_type == "image")
    aud_c = sum(1 for a in g.attachments if a.file_type == "audio")
    vid_c = sum(1 for a in g.attachments if a.file_type == "video")
    pdf_c = sum(1 for a in g.attachments if a.file_type == "pdf")

    is_admin = viewer is not None and viewer.role in {"dept_admin", "super_admin"}
    is_gov = viewer is not None and viewer.role in {"officer", "dept_admin", "super_admin"}
    citizen_name = g.citizen.full_name if (g.citizen and (is_gov or (viewer and viewer.id == g.citizen_id))) else ""
    if is_admin and g.citizen:
        citizen_contact = f"{mask_email(g.citizen.email)} · {mask_phone(g.citizen.phone)}"
    elif is_gov and g.citizen:
        citizen_contact = mask_email(g.citizen.email)
    else:
        citizen_contact = ""

    return {
        "id": g.id,
        "tracking_id": g.tracking_id,
        "title": g.title,
        "description": (g.description or "")[:240],
        "voice_transcript": (g.voice_transcript or "")[:200],
        "category": g.category,
        "primary_department_id": g.primary_department_id,
        "primary_department_name": g.primary_department.name if g.primary_department else g.category,
        "assigned_officer_id": g.assigned_officer_id,
        "assigned_officer_name": g.assigned_officer.full_name if g.assigned_officer else None,
        "citizen_name": citizen_name,
        "citizen_contact": citizen_contact,
        "priority": g.priority,
        "status": g.status,
        "state": g.state,
        "district": g.district,
        "mandal": g.mandal or "",
        "ward": g.ward,
        "latitude": g.latitude,
        "longitude": g.longitude,
        "is_multi_dept": g.is_multi_dept,
        "is_misrouted": g.is_misrouted,
        "verify_ai_badge": g.verify_ai_badge,
        "spam_risk": g.spam_risk,
        "is_overdue": is_overdue,
        "acknowledged_at": g.acknowledged_at,
        "accepted_at": g.accepted_at,
        "external_portal_ref": g.external_portal_ref or "",
        "external_integration_status": g.external_integration_status or "Not Connected (Prototype)",
        "sla_due_at": g.sla_due_at,
        "created_at": g.created_at,
        "updated_at": g.updated_at,
        "subtask_count": len(g.subtasks),
        "open_subtask_count": open_subs,
        "attachment_counts": {"image": img_c, "audio": aud_c, "video": vid_c, "pdf": pdf_c, "total": len(g.attachments)},
        "next_action_hint": _next_action_hint(g),
        "subtasks_preview": [
            {
                "id": s.id,
                "task_code": s.task_code or f"VOX-{(s.department.code if s.department else 'GEN')[:3]}-{s.id:03d}",
                "step_order": s.step_order,
                "department_name": s.department.name if s.department else "",
                "status": s.status,
                "assigned_officer_name": s.assigned_officer.full_name if s.assigned_officer else None,
                "is_overdue": bool(_ensure_utc(s.sla_due_at) and _ensure_utc(s.sla_due_at) < now and s.status in {"IN_PROGRESS", "PENDING", "ESCALATED"}),
            }
            for s in g.subtasks
        ],
    }


def serialize_grievance_detail(g: Grievance, viewer: User) -> dict[str, Any]:
    base = serialize_grievance_summary(g, viewer=viewer)
    is_gov = viewer.role in {"officer", "dept_admin", "super_admin"}
    visible_remarks = [
        r for r in g.remarks if is_gov or r.visibility == "citizen"
    ]
    latest_ai_row = g.ai_analyses[-1] if g.ai_analyses else None
    latest_ai = None
    if latest_ai_row:
        latest_ai = {
            "id": latest_ai_row.id,
            "detected_issue": latest_ai_row.detected_issue,
            "primary_sector": latest_ai_row.primary_sector,
            "additional_sectors": json.loads(latest_ai_row.additional_sectors_json or "[]"),
            "confidence_score": latest_ai_row.confidence_score,
            "evidence_signals": json.loads(latest_ai_row.evidence_signals_json or "[]"),
            "conflict_alert": latest_ai_row.conflict_alert,
            "priority": latest_ai_row.priority,
            "urgency_factors": json.loads(latest_ai_row.urgency_factors_json or "[]"),
            "sentiment": latest_ai_row.sentiment,
            "sentiment_note": "Sentiment alone does not decide priority.",
            "duplicates": json.loads(latest_ai_row.duplicates_json or "[]"),
            "completeness": json.loads(latest_ai_row.completeness_json or "{}"),
            "translated_text": latest_ai_row.translated_text,
            "summary": latest_ai_row.summary,
            "spam_risk": latest_ai_row.spam_risk,
            "analysis_mode": latest_ai_row.analysis_mode,
            "vision_mode": latest_ai_row.vision_mode,
        }

    base.update({
        "description": g.description,
        "voice_transcript": g.voice_transcript,
        "original_language": g.original_language,
        "translated_text": g.translated_text,
        "summary": g.summary,
        "mandal": g.mandal,
        "address_text": g.address_text,
        "citizen_name": g.citizen.full_name if g.citizen else "Citizen",
        "citizen_email_masked": mask_email(g.citizen.email) if g.citizen else "***",
        "citizen_phone_masked": mask_phone(g.citizen.phone) if g.citizen else "—",
        "misrouted_note": g.misrouted_note,
        "reassign_requested_reason": g.reassign_requested_reason,
        "resolution_notes": g.resolution_notes,
        "resolved_at": g.resolved_at,
        "reopened_count": g.reopened_count,
        "is_synthetic": g.is_synthetic,
        "subtasks": [serialize_subtask(s) for s in g.subtasks],
        "history": [
            {
                "id": h.id,
                "subtask_id": h.subtask_id,
                "old_status": h.old_status,
                "new_status": h.new_status,
                "changed_by_name": h.changed_by.full_name if h.changed_by else "System",
                "changed_by_role": h.changed_by.role if h.changed_by else "system",
                "note": h.note,
                "created_at": h.created_at,
            }
            for h in g.history
        ],
        "remarks": [
            {
                "id": r.id,
                "author_name": r.author.full_name if r.author else "System",
                "author_role": r.author.role if r.author else "system",
                "department_name": r.department.name if r.department else None,
                "visibility": r.visibility,
                "content": r.content,
                "created_at": r.created_at,
            }
            for r in visible_remarks
        ],
        "attachments": [
            {
                "id": a.id,
                "file_type": a.file_type,
                "original_filename": a.original_filename,
                "mime_type": a.mime_type,
                "size_bytes": a.size_bytes,
                "extracted_text": a.extracted_text,
                "is_proof": a.is_proof,
                "download_url": f"/api/grievances/attachments/{a.id}",
                "created_at": a.created_at,
            }
            for a in g.attachments
        ],
        "feedback": (
            {
                "rating": g.feedback.rating,
                "comment": g.feedback.comment,
                "created_at": g.feedback.created_at,
            }
            if g.feedback
            else None
        ),
        "latest_ai": latest_ai,
        "escalations": [
            {
                "id": e.id,
                "subtask_id": e.subtask_id,
                "level": e.level,
                "escalated_to_role": e.escalated_to_role,
                "reason": e.reason,
                "status": e.status,
                "created_at": e.created_at,
            }
            for e in g.escalations
        ],
    })
    return base


def can_view_grievance(user: User, g: Grievance) -> bool:
    if user.role == "super_admin":
        return True
    if user.role == "citizen":
        return g.citizen_id == user.id
    if user.role == "dept_admin":
        if g.primary_department_id == user.department_id:
            return True
        return any(s.department_id == user.department_id for s in g.subtasks)
    if user.role == "officer":
        if g.assigned_officer_id == user.id:
            return True
        return any(s.assigned_officer_id == user.id for s in g.subtasks)
    return False


def can_manage_subtask_dept(user: User, st: GrievanceSubtask) -> bool:
    if user.role == "super_admin":
        return True
    if user.role == "dept_admin" and user.department_id == st.department_id:
        return True
    if user.role == "officer" and st.assigned_officer_id == user.id:
        return True
    return False
