from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..ai_engine import analyze_multimodal
from ..events import emit_realtime_event
from ..priority_engine import evaluate_and_save_priority
from ..auth import get_client_ip, get_current_user
from ..config import settings
from ..database import get_db
from ..models import (
    AIAnalysis,
    Attachment,
    Department,
    DuplicateMatch,
    Escalation,
    Feedback,
    Grievance,
    GrievanceSubtask,
    Notification,
    Remark,
    StatusHistory,
    User,
)
from ..schemas import (
    FeedbackCreate,
    GrievanceAssignRequest,
    GrievanceCreate,
    GrievanceDetailOut,
    GrievanceEscalateRequest,
    GrievanceMisroutedRequest,
    GrievanceReopenRequest,
    GrievanceStatusUpdate,
    NotificationOut,
    RemarkCreate,
)
from ..services import (
    can_view_grievance,
    generate_task_code,
    generate_tracking_id,
    get_sla_hours,
    log_audit,
    notify_user,
    pick_least_loaded_officer,
    record_external_handoffs,
    save_uploaded_file,
    serialize_grievance_detail,
    serialize_grievance_summary,
)

router = APIRouter(prefix="/api", tags=["grievances"])


@router.get("/notifications", response_model=list[NotificationOut])
def list_notifications(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(50)
        .all()
    )


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    n = db.query(Notification).filter(Notification.id == notification_id, Notification.user_id == current_user.id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found.")
    n.is_read = True
    db.commit()
    return {"ok": True}


@router.post("/notifications/read-all")
def mark_all_notifications_read(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.query(Notification).filter(Notification.user_id == current_user.id, Notification.is_read.is_(False)).update({"is_read": True})
    db.commit()
    return {"ok": True}


@router.get("/grievances/filter-options")
def list_filter_options(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Grievance)
    if current_user.role == "officer":
        sub_gids = [r[0] for r in db.query(GrievanceSubtask.grievance_id).filter(GrievanceSubtask.assigned_officer_id == current_user.id).all()]
        q = q.filter(or_(Grievance.assigned_officer_id == current_user.id, Grievance.id.in_(sub_gids))) if sub_gids else q.filter(Grievance.assigned_officer_id == current_user.id)
    elif current_user.role == "dept_admin":
        sub_gids = [r[0] for r in db.query(GrievanceSubtask.grievance_id).filter(GrievanceSubtask.department_id == current_user.department_id).all()]
        q = q.filter(or_(Grievance.primary_department_id == current_user.department_id, Grievance.id.in_(sub_gids))) if sub_gids else q.filter(Grievance.primary_department_id == current_user.department_id)
    elif current_user.role == "citizen":
        q = q.filter(Grievance.citizen_id == current_user.id)

    rows = q.all()
    return {
        "states": sorted({r.state for r in rows if r.state}),
        "districts": sorted({r.district for r in rows if r.district}),
        "mandals": sorted({r.mandal for r in rows if r.mandal}),
        "wards": sorted({r.ward for r in rows if r.ward}),
        "categories": sorted({r.category for r in rows if r.category}),
    }


@router.get("/grievances")
def list_grievances(
    status_filter: Optional[str] = Query(None, alias="status"),
    bucket: Optional[str] = None,
    priority: Optional[str] = None,
    department_id: Optional[int] = None,
    category: Optional[str] = None,
    state: Optional[str] = None,
    district: Optional[str] = None,
    mandal: Optional[str] = None,
    ward: Optional[str] = None,
    day_filter: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    sort: str = Query("newest"),
    search: Optional[str] = None,
    misrouted_only: bool = False,
    multi_dept_only: bool = False,
    page: int = Query(1, ge=1),
    limit: int = Query(30, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from sqlalchemy import case

    q = db.query(Grievance)

    if current_user.role == "citizen":
        q = q.filter(Grievance.citizen_id == current_user.id)
    elif current_user.role == "officer":
        sub_gids = [
            row[0]
            for row in db.query(GrievanceSubtask.grievance_id)
            .filter(GrievanceSubtask.assigned_officer_id == current_user.id)
            .all()
        ]
        if sub_gids:
            q = q.filter(or_(Grievance.assigned_officer_id == current_user.id, Grievance.id.in_(sub_gids)))
        else:
            q = q.filter(Grievance.assigned_officer_id == current_user.id)
    elif current_user.role == "dept_admin":
        sub_gids = [
            row[0]
            for row in db.query(GrievanceSubtask.grievance_id)
            .filter(GrievanceSubtask.department_id == current_user.department_id)
            .all()
        ]
        if sub_gids:
            q = q.filter(or_(Grievance.primary_department_id == current_user.department_id, Grievance.id.in_(sub_gids)))
        else:
            q = q.filter(Grievance.primary_department_id == current_user.department_id)

    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    yesterday_start = today_start - timedelta(days=1)
    week_start = today_start - timedelta(days=6)
    month_start = today_start - timedelta(days=29)

    def _utc(dt: Optional[datetime]) -> Optional[datetime]:
        if not dt:
            return None
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

    # Smart virtual bucket counts (scoped to user role!)
    scoped_all = q.all()
    bucket_counts = {
        "all": len(scoped_all),
        "new": sum(1 for g in scoped_all if g.status in {"SUBMITTED", "AI_ANALYZED"}),
        "pending_ack": sum(1 for g in scoped_all if g.acknowledged_at is None and g.status not in {"RESOLVED", "SPAM_FLAGGED"}),
        "accepted": sum(1 for g in scoped_all if g.accepted_at is not None and g.status not in {"RESOLVED", "SPAM_FLAGGED"}),
        "unassigned": sum(1 for g in scoped_all if g.assigned_officer_id is None and g.status not in {"RESOLVED", "SPAM_FLAGGED"}),
        "in_progress": sum(1 for g in scoped_all if g.status in {"IN_PROGRESS", "NEEDS_INFO", "REOPENED"}),
        "completed": sum(1 for g in scoped_all if g.status == "RESOLVED"),
        "overdue": sum(1 for g in scoped_all if g.status not in {"RESOLVED", "SPAM_FLAGGED"} and _utc(g.sla_due_at) and _utc(g.sla_due_at) < now),
        "critical_high": sum(1 for g in scoped_all if g.priority in {"CRITICAL", "HIGH"} and g.status != "RESOLVED"),
        "misrouted": sum(1 for g in scoped_all if g.is_misrouted),
        "multi_dept": sum(1 for g in scoped_all if g.is_multi_dept),
        "reopened": sum(1 for g in scoped_all if g.status == "REOPENED" or g.reopened_count > 0),
        "escalated": sum(1 for g in scoped_all if g.status == "ESCALATED"),
    }
    priority_counts = {
        "CRITICAL": sum(1 for g in scoped_all if g.priority == "CRITICAL"),
        "HIGH": sum(1 for g in scoped_all if g.priority == "HIGH"),
        "MEDIUM": sum(1 for g in scoped_all if g.priority == "MEDIUM"),
        "LOW": sum(1 for g in scoped_all if g.priority == "LOW"),
    }
    day_counts = {
        "today": sum(1 for g in scoped_all if _utc(g.created_at) and _utc(g.created_at) >= today_start),
        "yesterday": sum(1 for g in scoped_all if _utc(g.created_at) and yesterday_start <= _utc(g.created_at) < today_start),
        "7d": sum(1 for g in scoped_all if _utc(g.created_at) and _utc(g.created_at) >= week_start),
        "30d": sum(1 for g in scoped_all if _utc(g.created_at) and _utc(g.created_at) >= month_start),
    }

    if status_filter:
        q = q.filter(Grievance.status == status_filter)
    if bucket == "new":
        q = q.filter(Grievance.status.in_(["SUBMITTED", "AI_ANALYZED"]))
    elif bucket == "pending_ack":
        q = q.filter(Grievance.acknowledged_at.is_(None), Grievance.status.notin_(["RESOLVED", "SPAM_FLAGGED"]))
    elif bucket == "accepted":
        q = q.filter(Grievance.accepted_at.isnot(None), Grievance.status.notin_(["RESOLVED", "SPAM_FLAGGED"]))
    elif bucket == "unassigned":
        q = q.filter(Grievance.assigned_officer_id.is_(None), Grievance.status.notin_(["RESOLVED", "SPAM_FLAGGED"]))
    elif bucket == "in_progress":
        q = q.filter(Grievance.status.in_(["IN_PROGRESS", "NEEDS_INFO", "REOPENED"]))
    elif bucket == "completed":
        q = q.filter(Grievance.status == "RESOLVED")
    elif bucket == "overdue":
        q = q.filter(Grievance.status.notin_(["RESOLVED", "SPAM_FLAGGED"]), Grievance.sla_due_at.isnot(None), Grievance.sla_due_at < now)
    elif bucket == "critical_high":
        q = q.filter(Grievance.priority.in_(["CRITICAL", "HIGH"]), Grievance.status != "RESOLVED")
    elif bucket == "misrouted":
        q = q.filter(Grievance.is_misrouted.is_(True))
    elif bucket == "multi_dept":
        q = q.filter(Grievance.is_multi_dept.is_(True))
    elif bucket == "reopened":
        q = q.filter(or_(Grievance.status == "REOPENED", Grievance.reopened_count > 0))
    elif bucket == "escalated":
        q = q.filter(Grievance.status == "ESCALATED")

    if priority:
        plist = [p.strip().upper() for p in priority.split(",") if p.strip()]
        if plist:
            q = q.filter(Grievance.priority.in_(plist))
    if department_id and current_user.role == "super_admin":
        q = q.filter(Grievance.primary_department_id == department_id)
    if category:
        q = q.filter(Grievance.category == category)
    if state:
        q = q.filter(Grievance.state == state)
    if district:
        q = q.filter(Grievance.district == district)
    if mandal:
        q = q.filter(Grievance.mandal == mandal)
    if ward:
        q = q.filter(Grievance.ward == ward)
    if day_filter == "today":
        q = q.filter(Grievance.created_at >= today_start)
    elif day_filter == "yesterday":
        q = q.filter(Grievance.created_at >= yesterday_start, Grievance.created_at < today_start)
    elif day_filter == "7d":
        q = q.filter(Grievance.created_at >= week_start)
    elif day_filter == "30d":
        q = q.filter(Grievance.created_at >= month_start)

    if date_from:
        try:
            q = q.filter(Grievance.created_at >= datetime.fromisoformat(date_from))
        except Exception:
            pass
    if date_to:
        try:
            q = q.filter(Grievance.created_at <= datetime.fromisoformat(date_to) + timedelta(days=1))
        except Exception:
            pass
    if misrouted_only:
        q = q.filter(Grievance.is_misrouted.is_(True))
    if multi_dept_only:
        q = q.filter(Grievance.is_multi_dept.is_(True))
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(or_(
            Grievance.tracking_id.ilike(term),
            Grievance.title.ilike(term),
            Grievance.description.ilike(term),
            Grievance.district.ilike(term),
            Grievance.mandal.ilike(term),
            Grievance.ward.ilike(term),
            Grievance.category.ilike(term),
        ))

    if sort == "oldest":
        q = q.order_by(Grievance.created_at.asc())
    elif sort == "sla_due":
        q = q.order_by(Grievance.sla_due_at.asc().nullslast())
    elif sort == "priority":
        pr_rank = case(
            (Grievance.priority == "CRITICAL", 1),
            (Grievance.priority == "HIGH", 2),
            (Grievance.priority == "MEDIUM", 3),
            (Grievance.priority == "LOW", 4),
            else_=5,
        )
        q = q.order_by(pr_rank.asc(), Grievance.created_at.desc())
    else:
        q = q.order_by(Grievance.created_at.desc())

    total = q.count()
    items = q.offset((page - 1) * limit).limit(limit).all()

    return {
        "total": total,
        "page": page,
        "limit": limit,
        "counts": bucket_counts,
        "priority_counts": priority_counts,
        "day_counts": day_counts,
        "items": [serialize_grievance_summary(g, viewer=current_user) for g in items],
    }


@router.get("/grievances/urgency-queue")
def get_urgency_queue(
    department_id: Optional[int] = None,
    include_resolved: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """AI Urgency Priority Order (strictly NOT FCFS) + All Departments overview for the Government Portal."""
    if current_user.role not in {"officer", "dept_admin", "super_admin"}:
        raise HTTPException(status_code=403, detail="Government portal access required.")

    from ..models import ComplaintGroup

    now = datetime.now(timezone.utc)
    depts = db.query(Department).filter(Department.is_active.is_(True)).order_by(Department.id).all()
    all_rows = db.query(Grievance).filter(Grievance.status != "SPAM_FLAGGED").all()
    grp_counts = {g.id: g.complaint_count for g in db.query(ComplaintGroup).all()}

    hazard_terms = (
        "live wire", "exposed wire", "fallen electric pole", "sparking", "burst",
        "flood", "accident", "injured", "hospital", "school", "sewage overflow",
        "dengue", "no water", "transformer", "collapse", "fire",
    )

    def _utc(dt: Optional[datetime]) -> Optional[datetime]:
        if not dt:
            return None
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

    def compute_urgency(g: Grievance) -> tuple[int, str]:
        reasons: list[str] = []
        base = {"CRITICAL": 60, "HIGH": 40, "MEDIUM": 22, "LOW": 8}.get(g.priority, 20)
        reasons.append(f"{g.priority.title()} severity")
        score = base

        low = f"{g.title} {g.description} {g.voice_transcript}".lower()
        if any(t in low for t in hazard_terms):
            score += 10
            reasons.append("Safety/health hazard")
        if g.is_multi_dept:
            score += 12
            reasons.append("Multi-dept impact")
        due = _utc(g.sla_due_at)
        if due and g.status != "RESOLVED":
            hours_left = (due - now).total_seconds() / 3600.0
            if hours_left < 0:
                score += 15
                reasons.append("SLA overdue")
            elif hours_left <= 12:
                score += 8
                reasons.append("Due within 12h")
            elif hours_left <= 24:
                score += 4
                reasons.append("Due within 24h")
        if g.group_id and grp_counts.get(g.group_id, 0) >= 2:
            c = grp_counts[g.group_id]
            score += min(10, c * 2)
            reasons.append(f"{c} reports in area")
        if g.status == "ESCALATED":
            score += 8
            reasons.append("Escalated")
        return min(100, score), " · ".join(reasons)

    # All 13 departments summary (counts of assigned primary + subtask cases)
    dept_summaries = []
    for d in depts:
        d_rows = [
            g for g in all_rows
            if g.primary_department_id == d.id or any(s.department_id == d.id for s in g.subtasks)
        ]
        open_c = sum(1 for g in d_rows if g.status != "RESOLVED")
        res_c = sum(1 for g in d_rows if g.status == "RESOLVED")
        crit_c = sum(1 for g in d_rows if g.status != "RESOLVED" and g.priority in {"CRITICAL", "HIGH"})
        dept_summaries.append({
            "id": d.id,
            "name": d.name,
            "code": d.code,
            "total": len(d_rows),
            "open": open_c,
            "resolved": res_c,
            "urgent": crit_c,
        })

    # Filter by selected department if requested
    target_rows = all_rows
    if department_id:
        target_rows = [
            g for g in all_rows
            if g.primary_department_id == department_id or any(s.department_id == department_id for s in g.subtasks)
        ]
    if not include_resolved:
        target_rows = [g for g in target_rows if g.status != "RESOLVED"]

    scored = []
    for g in target_rows:
        u_score, u_reason = compute_urgency(g)
        can_update = (
            current_user.role == "super_admin"
            or (current_user.department_id is not None and (
                g.primary_department_id == current_user.department_id
                or any(s.department_id == current_user.department_id for s in g.subtasks)
            ))
        )
        due = _utc(g.sla_due_at)
        is_overdue = bool(due and due < now and g.status != "RESOLVED")
        scored.append({
            "id": g.id,
            "tracking_id": g.tracking_id,
            "title": g.title,
            "category": g.category,
            "primary_department_id": g.primary_department_id,
            "primary_department_name": g.primary_department.name if g.primary_department else g.category,
            "assigned_officer_name": g.assigned_officer.full_name if g.assigned_officer else None,
            "district": g.district,
            "ward": g.ward,
            "priority": g.priority,
            "status": g.status,
            "is_multi_dept": g.is_multi_dept,
            "is_overdue": is_overdue,
            "sla_due_at": g.sla_due_at,
            "created_at": g.created_at,
            "subtask_depts": [s.department.name for s in g.subtasks if s.department],
            "urgency_score": 0 if g.status == "RESOLVED" else u_score,
            "urgency_reason": "Resolved" if g.status == "RESOLVED" else u_reason,
            "can_update": can_update,
        })

    # STRICT AI URGENCY ORDER (NOT FCFS): highest score first, then newest hazard ties broken by severity/overdue
    scored.sort(
        key=lambda x: (
            1 if x["status"] == "RESOLVED" else 0,
            -x["urgency_score"],
            {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}.get(x["priority"], 4),
            -x["id"],
        )
    )
    rank = 1
    for item in scored:
        if item["status"] != "RESOLVED":
            item["urgency_rank"] = rank
            rank += 1
        else:
            item["urgency_rank"] = None

    return {
        "rule": "AI Urgency Priority Order (Not First-Come-First-Served)",
        "my_department_id": current_user.department_id,
        "my_department_name": current_user.department.name if current_user.department else "All Departments",
        "departments": dept_summaries,
        "items": scored,
    }


@router.get("/grievances/officers/list")
def list_department_officers(
    department_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role not in {"dept_admin", "super_admin", "officer"}:
        raise HTTPException(status_code=403, detail="Forbidden.")
    target_dept = department_id if current_user.role == "super_admin" else current_user.department_id
    q = db.query(User).filter(User.role == "officer", User.is_active.is_(True))
    if target_dept:
        q = q.filter(User.department_id == target_dept)
    officers = q.order_by(User.full_name).all()
    out = []
    for o in officers:
        active_load = (
            db.query(Grievance)
            .filter(Grievance.assigned_officer_id == o.id, Grievance.status.notin_(["RESOLVED", "SPAM_FLAGGED"]))
            .count()
        )
        out.append({
            "id": o.id,
            "full_name": o.full_name,
            "email": o.email,
            "department_id": o.department_id,
            "department_name": o.department.name if o.department else "",
            "state": o.state,
            "district": o.district,
            "ward": o.ward,
            "active_load": active_load,
        })
    return out


@router.post("/grievances", response_model=GrievanceDetailOut, status_code=status.HTTP_201_CREATED)
def create_grievance(
    payload: GrievanceCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not payload.description.strip() and not payload.voice_transcript.strip() and not payload.attachment_ids:
        raise HTTPException(
            status_code=400,
            detail="Please provide at least one input: written description, voice transcript, or uploaded image/audio.",
        )

    # Run multimodal analysis if not already attached
    ai_res = analyze_multimodal(
        db=db,
        text=f"{payload.title}. {payload.description}".strip(),
        voice_transcript=payload.voice_transcript,
        language=payload.original_language,
        state=payload.state,
        district=payload.district,
        mandal=payload.mandal,
        ward=payload.ward,
        latitude=payload.latitude,
        longitude=payload.longitude,
        attachment_ids=payload.attachment_ids,
    )

    dept = None
    if payload.primary_department_id:
        dept = db.query(Department).filter(Department.id == payload.primary_department_id, Department.is_active.is_(True)).first()
    if not dept and payload.primary_sector:
        dept = db.query(Department).filter(Department.name == payload.primary_sector, Department.is_active.is_(True)).first()
    if not dept:
        dept = db.query(Department).filter(Department.name == ai_res["primary_sector"]).first()
    if not dept:
        dept = db.query(Department).first()
    if not dept:
        raise HTTPException(status_code=500, detail="No departments configured.")

    priority = payload.priority_override or ai_res["priority"]
    officer = pick_least_loaded_officer(db, dept.id, payload.state, payload.district, payload.ward)
    tracking_id = generate_tracking_id(db, payload.state, dept.code)
    sla_hours = get_sla_hours(db, dept.id, priority)
    now = datetime.now(timezone.utc)

    additional_plan = []
    if payload.enable_multi_dept:
        if payload.additional_sectors:
            additional_plan = [s.model_dump() for s in payload.additional_sectors]
        else:
            additional_plan = ai_res["additional_sectors"]

    is_multi = len(additional_plan) > 0
    initial_status = "SPAM_FLAGGED" if ai_res["spam_risk"] >= 0.78 else ("ASSIGNED" if officer else "AI_ANALYZED")

    g = Grievance(
        tracking_id=tracking_id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        voice_transcript=payload.voice_transcript.strip(),
        original_language=payload.original_language or "en",
        translated_text=ai_res["translated_text"],
        summary=ai_res["summary"],
        category=dept.name,
        primary_department_id=dept.id,
        assigned_officer_id=officer.id if officer else None,
        citizen_id=current_user.id,
        priority=priority,
        status=initial_status,
        state=payload.state.strip() or "Telangana",
        district=payload.district.strip() or "Hyderabad",
        mandal=payload.mandal.strip(),
        ward=payload.ward.strip(),
        address_text=payload.address_text.strip(),
        latitude=payload.latitude,
        longitude=payload.longitude,
        is_multi_dept=is_multi,
        verify_ai_badge=bool(ai_res["verify_ai_badge"]),
        spam_risk=ai_res["spam_risk"],
        sla_due_at=now + timedelta(hours=sla_hours),
        is_synthetic=False,
    )
    db.add(g)
    db.flush()

    # Link staged attachments (verify ownership!)
    if payload.attachment_ids:
        staged = (
            db.query(Attachment)
            .filter(Attachment.id.in_(payload.attachment_ids), Attachment.uploaded_by_id == current_user.id)
            .all()
        )
        for att in staged:
            att.grievance_id = g.id

    # Status history trail
    db.add(StatusHistory(grievance_id=g.id, old_status="", new_status="SUBMITTED", changed_by_id=current_user.id, note="Grievance submitted by citizen."))
    db.add(StatusHistory(grievance_id=g.id, old_status="SUBMITTED", new_status="AI_ANALYZED", changed_by_id=None, note=f"Analyzed ({ai_res['analysis_mode']} / {ai_res['vision_mode']}), confidence {int(ai_res['confidence_score'] * 100)}%."))
    if officer and initial_status != "SPAM_FLAGGED":
        db.add(StatusHistory(grievance_id=g.id, old_status="AI_ANALYZED", new_status="ASSIGNED", changed_by_id=None, note=f"Auto-routed to {officer.full_name} ({dept.name})."))

    # Link or create AIAnalysis record
    if payload.analysis_id:
        ai_row = db.query(AIAnalysis).filter(AIAnalysis.id == payload.analysis_id).first()
        if ai_row:
            ai_row.grievance_id = g.id
            ai_row.final_human_sector = dept.name
    else:
        db.add(
            AIAnalysis(
                grievance_id=g.id,
                analyzed_by_id=current_user.id,
                input_text=payload.description[:2000],
                voice_transcript=payload.voice_transcript[:2000],
                image_count=len(payload.attachment_ids),
                detected_issue=ai_res["detected_issue"][:290],
                primary_sector=ai_res["primary_sector"],
                additional_sectors_json=json.dumps(additional_plan),
                confidence_score=ai_res["confidence_score"],
                evidence_signals_json=json.dumps(ai_res["evidence_signals"]),
                conflict_alert=ai_res["conflict_alert"],
                priority=ai_res["priority"],
                urgency_factors_json=json.dumps(ai_res["urgency_factors"]),
                sentiment=ai_res["sentiment"],
                duplicates_json=json.dumps(ai_res["duplicates"]),
                completeness_json=json.dumps(ai_res["completeness"]),
                translated_text=ai_res["translated_text"][:2000],
                summary=ai_res["summary"][:2000],
                spam_risk=ai_res["spam_risk"],
                analysis_mode=ai_res["analysis_mode"],
                vision_mode=ai_res["vision_mode"],
                final_human_sector=dept.name,
            )
        )

    # Record duplicate match candidates (never auto-discard!)
    for dup in ai_res["duplicates"][:3]:
        if dup["similarity_pct"] >= 50:
            db.add(
                DuplicateMatch(
                    grievance_id=g.id,
                    matched_grievance_id=dup["grievance_id"],
                    similarity_score=round(dup["similarity_pct"] / 100.0, 3),
                    geo_distance_km=dup.get("geo_distance_km"),
                    time_diff_hours=dup.get("time_diff_hours"),
                    reason=dup.get("reason", ""),
                    reviewed_status="PENDING",
                )
            )

    # Create multi-department subtask chain
    if is_multi:
        lead_sub = GrievanceSubtask(
            grievance_id=g.id,
            task_code=generate_task_code(db, dept.code),
            department_id=dept.id,
            assigned_officer_id=officer.id if officer else None,
            step_order=1,
            title=f"Lead Nodal: Resolve {dept.name} issue",
            description=ai_res["detected_issue"],
            is_primary=True,
            is_conditional=False,
            status="IN_PROGRESS",
            sla_due_at=now + timedelta(hours=sla_hours),
        )
        db.add(lead_sub)
        db.flush()

        step_id_map: dict[int, int] = {1: lead_sub.id}
        for idx, sp in enumerate(additional_plan, start=2):
            sec_name = sp.get("sector", "")
            s_dept = db.query(Department).filter(Department.name == sec_name).first()
            if not s_dept:
                continue
            s_officer = pick_least_loaded_officer(db, s_dept.id, payload.state, payload.district, payload.ward)
            dep_step = sp.get("depends_on_step") or 1
            dep_sub_id = step_id_map.get(dep_step, lead_sub.id)
            s_sla = get_sla_hours(db, s_dept.id, priority)
            sub = GrievanceSubtask(
                grievance_id=g.id,
                task_code=generate_task_code(db, s_dept.code),
                department_id=s_dept.id,
                assigned_officer_id=s_officer.id if s_officer else None,
                step_order=idx,
                title=sp.get("task") or f"Coordinate {s_dept.name} support",
                description=sp.get("rule") or "",
                is_primary=False,
                is_conditional=bool(sp.get("is_conditional", False)),
                depends_on_subtask_id=dep_sub_id,
                condition_question=sp.get("condition_question") or "",
                status="BLOCKED_BY_DEPENDENCY",
                sla_due_at=now + timedelta(hours=s_sla + 24 * (idx - 1)),
            )
            db.add(sub)
            db.flush()
            step_id_map[idx] = sub.id
            if s_officer:
                notify_user(
                    db,
                    s_officer.id,
                    f"Upcoming Multi-Dept Task: {tracking_id}",
                    f"Linked as Step {idx} ({sub.title}). Currently waiting on prerequisite Step {dep_step}.",
                    grievance_id=g.id,
                )

    if officer:
        notify_user(
            db,
            officer.id,
            f"New Grievance Assigned: {tracking_id}",
            f"{g.title} ({g.priority}) in {g.ward or g.district}.",
            grievance_id=g.id,
        )
    notify_user(
        db,
        current_user.id,
        f"Complaint Registered: {tracking_id}",
        f"Routed to {dept.name}" + (f" (officer: {officer.full_name})" if officer else "") + ". Track anytime with your ID.",
        grievance_id=g.id,
    )
    notify_user(
        db,
        current_user.id,
        f"[Demo SMS] {tracking_id}",
        "Demo Mode: No real SMS was sent. Receipt recorded in-app.",
        grievance_id=g.id,
        channel="sms_mock",
    )

    # Record honest external portal handoff entries for every involved department
    record_external_handoffs(db, g)
    evaluate_and_save_priority(db, g, change_type="ai_initial")

    log_audit(db, current_user, "GRIEVANCE_CREATED", "grievance", g.id, {"tracking_id": tracking_id, "dept": dept.name, "multi": is_multi}, get_client_ip(request))
    db.commit()
    db.refresh(g)
    emit_realtime_event("grievance_created", {"grievance_id": g.id, "department_id": dept.id})
    return serialize_grievance_detail(g, current_user)


@router.get("/grievances/{grievance_id}", response_model=GrievanceDetailOut)
def get_grievance_detail(
    grievance_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    g = db.query(Grievance).filter(Grievance.id == grievance_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found.")
    if not can_view_grievance(current_user, g):
        raise HTTPException(status_code=403, detail="You do not have permission to view this grievance.")
    return serialize_grievance_detail(g, current_user)


@router.post("/grievances/{grievance_id}/acknowledge")
def acknowledge_grievance(
    grievance_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role not in {"officer", "dept_admin", "super_admin"}:
        raise HTTPException(status_code=403, detail="Only government personnel can acknowledge complaints.")
    g = db.query(Grievance).filter(Grievance.id == grievance_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found.")
    if not can_view_grievance(current_user, g):
        raise HTTPException(status_code=403, detail="Access denied.")
    g.acknowledged_at = datetime.now(timezone.utc)
    if g.status in {"SUBMITTED", "AI_ANALYZED"}:
        g.status = "ASSIGNED"
    db.add(StatusHistory(grievance_id=g.id, old_status=g.status, new_status=g.status, changed_by_id=current_user.id, note=f"Complaint acknowledged by {current_user.full_name}."))
    notify_user(db, g.citizen_id, f"Acknowledged: {g.tracking_id}", f"{current_user.full_name} has acknowledged receipt of your complaint.", grievance_id=g.id)
    log_audit(db, current_user, "GRIEVANCE_ACKNOWLEDGED", "grievance", g.id, {}, get_client_ip(request))
    db.commit()
    db.refresh(g)
    return serialize_grievance_detail(g, current_user)


@router.post("/grievances/{grievance_id}/accept")
def accept_grievance(
    grievance_id: int,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role not in {"officer", "dept_admin", "super_admin"}:
        raise HTTPException(status_code=403, detail="Only government personnel can accept complaints.")
    g = db.query(Grievance).filter(Grievance.id == grievance_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found.")
    if not can_view_grievance(current_user, g):
        raise HTTPException(status_code=403, detail="Access denied.")
    now = datetime.now(timezone.utc)
    if not g.acknowledged_at:
        g.acknowledged_at = now
    g.accepted_at = now
    old = g.status
    if g.status in {"SUBMITTED", "AI_ANALYZED", "ASSIGNED"}:
        g.status = "IN_PROGRESS"
    db.add(StatusHistory(grievance_id=g.id, old_status=old, new_status=g.status, changed_by_id=current_user.id, note=f"Complaint accepted for action by {current_user.full_name}."))
    notify_user(db, g.citizen_id, f"Accepted: {g.tracking_id}", f"Your complaint has been accepted by {current_user.full_name} for resolution.", grievance_id=g.id)
    log_audit(db, current_user, "GRIEVANCE_ACCEPTED", "grievance", g.id, {}, get_client_ip(request))
    db.commit()
    db.refresh(g)
    return serialize_grievance_detail(g, current_user)


@router.post("/grievances/{grievance_id}/escalate")
def manual_escalate_grievance(
    grievance_id: int,
    payload: GrievanceEscalateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role not in {"officer", "dept_admin", "super_admin"}:
        raise HTTPException(status_code=403, detail="Only government personnel can escalate complaints.")
    g = db.query(Grievance).filter(Grievance.id == grievance_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found.")
    if not can_view_grievance(current_user, g):
        raise HTTPException(status_code=403, detail="Access denied.")
    old = g.status
    g.status = "ESCALATED"
    target_role = "super_admin" if current_user.role == "dept_admin" else "dept_admin"
    target_user = (
        db.query(User).filter(User.role == "super_admin", User.is_active.is_(True)).first()
        if target_role == "super_admin"
        else db.query(User).filter(User.role == "dept_admin", User.department_id == g.primary_department_id, User.is_active.is_(True)).first()
    )
    esc = Escalation(
        grievance_id=g.id,
        level=2 if target_role == "super_admin" else 1,
        escalated_to_role=target_role,
        escalated_to_user_id=target_user.id if target_user else None,
        reason=f"Manual escalation by {current_user.full_name}: {payload.reason.strip()}",
        status="OPEN",
    )
    db.add(esc)
    db.add(StatusHistory(grievance_id=g.id, old_status=old, new_status="ESCALATED", changed_by_id=current_user.id, note=f"Escalated to {target_role}: {payload.reason.strip()}"))
    if target_user:
        notify_user(db, target_user.id, f"Manual Escalation: {g.tracking_id}", payload.reason.strip(), grievance_id=g.id)
    notify_user(db, g.citizen_id, f"Escalated: {g.tracking_id}", "Your complaint has been escalated for senior supervisory review.", grievance_id=g.id)
    log_audit(db, current_user, "GRIEVANCE_ESCALATED", "grievance", g.id, {"reason": payload.reason.strip()}, get_client_ip(request))
    db.commit()
    db.refresh(g)
    return serialize_grievance_detail(g, current_user)


@router.post("/grievances/{grievance_id}/status")
def update_grievance_status(
    grievance_id: int,
    payload: GrievanceStatusUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role not in {"officer", "dept_admin", "super_admin"}:
        raise HTTPException(status_code=403, detail="Only government personnel can update complaint status.")
    g = db.query(Grievance).filter(Grievance.id == grievance_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found.")
    if not can_view_grievance(current_user, g):
        raise HTTPException(status_code=403, detail="Access denied.")

    # Supporting department officers may NOT close the parent complaint directly
    if payload.status == "RESOLVED" and current_user.role == "officer" and g.assigned_officer_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Supporting department officials can only complete their assigned departmental task, not close the parent complaint.",
        )

    # SHARED CLOSURE GATE: block RESOLVED if any required subtask is still open
    if payload.status == "RESOLVED":
        open_required = [
            s for s in g.subtasks
            if s.status in {"IN_PROGRESS", "PENDING", "BLOCKED_BY_DEPENDENCY", "ESCALATED"}
        ]
        if open_required:
            names = ", ".join(f"Step {s.step_order} ({s.department.name if s.department else ''}: {s.status})" for s in open_required)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Shared Closure Gate blocked resolution. Required sub-task(s) still open: {names}. Complete them or ask a Department Admin to waive with reason.",
            )

    old_status = g.status
    g.status = payload.status
    if payload.status == "RESOLVED":
        g.resolved_at = datetime.now(timezone.utc)
        g.resolution_notes = payload.note.strip() or g.resolution_notes
        g.verify_ai_badge = False
    db.add(
        StatusHistory(
            grievance_id=g.id,
            old_status=old_status,
            new_status=payload.status,
            changed_by_id=current_user.id,
            note=payload.note.strip() or f"Status updated to {payload.status}.",
        )
    )
    if payload.status == "RESOLVED":
        notif_title = f"Complaint Resolved: {g.tracking_id}"
        notif_msg = f"Your complaint '{g.title}' has been resolved." + (f" Note: {payload.note.strip()}" if payload.note.strip() else "")
    elif payload.status == "IN_PROGRESS":
        notif_title = f"In Progress: {g.tracking_id}"
        notif_msg = f"Your complaint is currently being worked on (not yet resolved)." + (f" Note: {payload.note.strip()}" if payload.note.strip() else "")
    else:
        notif_title = f"Status Updated: {g.tracking_id}"
        notif_msg = f"Your complaint is now {payload.status.replace('_', ' ')}." + (f" Note: {payload.note.strip()}" if payload.note.strip() else "")

    notify_user(
        db,
        g.citizen_id,
        notif_title,
        notif_msg,
        grievance_id=g.id,
    )
    log_audit(db, current_user, "GRIEVANCE_STATUS_UPDATED", "grievance", g.id, {"old": old_status, "new": payload.status}, get_client_ip(request))
    db.commit()
    db.refresh(g)
    emit_realtime_event("grievance_status_updated", {"grievance_id": g.id, "status": payload.status})
    return serialize_grievance_detail(g, current_user)


@router.post("/grievances/{grievance_id}/assign")
def assign_grievance(
    grievance_id: int,
    payload: GrievanceAssignRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role not in {"dept_admin", "super_admin"}:
        raise HTTPException(status_code=403, detail="Only Department Admin or Super Admin can assign/reassign grievances.")
    g = db.query(Grievance).filter(Grievance.id == grievance_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found.")
    if current_user.role == "dept_admin" and g.primary_department_id != current_user.department_id:
        raise HTTPException(status_code=403, detail="You can only reassign cases in your own department.")

    officer = db.query(User).filter(User.id == payload.officer_id, User.role == "officer", User.is_active.is_(True)).first()
    if not officer:
        raise HTTPException(status_code=404, detail="Target officer not found.")
    if current_user.role == "dept_admin" and officer.department_id != current_user.department_id:
        raise HTTPException(status_code=403, detail="Department Admins can only assign officers within their own department.")

    old_dept_id = g.primary_department_id
    if payload.department_id and current_user.role == "super_admin":
        dept = db.query(Department).filter(Department.id == payload.department_id).first()
        if dept:
            g.primary_department_id = dept.id
            g.category = dept.name
    elif officer.department_id and officer.department_id != g.primary_department_id and current_user.role == "super_admin":
        dept = db.query(Department).filter(Department.id == officer.department_id).first()
        if dept:
            g.primary_department_id = dept.id
            g.category = dept.name

    g.assigned_officer_id = officer.id
    g.is_misrouted = False
    g.reassign_requested_reason = ""
    if g.status in {"SUBMITTED", "AI_ANALYZED"}:
        g.status = "ASSIGNED"

    # Update AIAnalysis final human sector for accuracy tracking
    for ai_row in g.ai_analyses:
        ai_row.final_human_sector = g.category

    db.add(
        StatusHistory(
            grievance_id=g.id,
            old_status=g.status,
            new_status=g.status,
            changed_by_id=current_user.id,
            note=f"Assigned to {officer.full_name}." + (f" {payload.note.strip()}" if payload.note.strip() else ""),
        )
    )
    notify_user(db, officer.id, f"Case Assigned: {g.tracking_id}", f"Assigned to you by {current_user.full_name}.", grievance_id=g.id)
    log_audit(db, current_user, "GRIEVANCE_ASSIGNED", "grievance", g.id, {"officer_id": officer.id, "old_dept": old_dept_id, "new_dept": g.primary_department_id}, get_client_ip(request))
    db.commit()
    db.refresh(g)
    emit_realtime_event("grievance_assigned", {"grievance_id": g.id, "department_id": g.primary_department_id})
    return serialize_grievance_detail(g, current_user)


@router.post("/grievances/{grievance_id}/request-reassignment")
def request_reassignment(
    grievance_id: int,
    payload: GrievanceMisroutedRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role not in {"officer", "dept_admin", "super_admin"}:
        raise HTTPException(status_code=403, detail="Forbidden.")
    g = db.query(Grievance).filter(Grievance.id == grievance_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found.")
    if not can_view_grievance(current_user, g):
        raise HTTPException(status_code=403, detail="Access denied.")

    g.is_misrouted = True
    g.misrouted_note = payload.reason.strip()
    g.reassign_requested_reason = payload.reason.strip()
    db.add(
        Remark(
            grievance_id=g.id,
            author_id=current_user.id,
            department_id=current_user.department_id,
            visibility="internal",
            content=f"Reassignment requested (misrouted): {payload.reason.strip()}",
        )
    )
    dept_admin = db.query(User).filter(User.role == "dept_admin", User.department_id == g.primary_department_id).first()
    if dept_admin:
        notify_user(db, dept_admin.id, f"Reassignment Request: {g.tracking_id}", payload.reason.strip(), grievance_id=g.id)
    log_audit(db, current_user, "REASSIGNMENT_REQUESTED", "grievance", g.id, {"reason": payload.reason.strip()})
    db.commit()
    return {"ok": True, "is_misrouted": True}


@router.post("/grievances/{grievance_id}/remarks", status_code=status.HTTP_201_CREATED)
def add_remark(
    grievance_id: int,
    payload: RemarkCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    g = db.query(Grievance).filter(Grievance.id == grievance_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found.")
    if not can_view_grievance(current_user, g):
        raise HTTPException(status_code=403, detail="Access denied.")
    if current_user.role == "citizen" and payload.visibility != "citizen":
        raise HTTPException(status_code=403, detail="Citizens can only post public case thread messages.")

    rem = Remark(
        grievance_id=g.id,
        author_id=current_user.id,
        department_id=current_user.department_id,
        visibility=payload.visibility,
        content=payload.content.strip(),
    )
    db.add(rem)
    # If citizen replies while ticket is NEEDS_INFO, move back to IN_PROGRESS
    if current_user.role == "citizen" and g.status == "NEEDS_INFO":
        g.status = "IN_PROGRESS"
        db.add(StatusHistory(grievance_id=g.id, old_status="NEEDS_INFO", new_status="IN_PROGRESS", changed_by_id=current_user.id, note="Citizen provided requested information."))
        if g.assigned_officer_id:
            notify_user(db, g.assigned_officer_id, f"Citizen Replied: {g.tracking_id}", payload.content.strip()[:140], grievance_id=g.id)
    elif current_user.role != "citizen" and payload.visibility == "citizen":
        notify_user(db, g.citizen_id, f"New Message: {g.tracking_id}", payload.content.strip()[:140], grievance_id=g.id)

    db.commit()
    db.refresh(rem)
    return {
        "id": rem.id,
        "author_name": current_user.full_name,
        "author_role": current_user.role,
        "department_name": current_user.department.name if current_user.department else None,
        "visibility": rem.visibility,
        "content": rem.content,
        "created_at": rem.created_at,
    }


@router.post("/grievances/{grievance_id}/attachments", status_code=status.HTTP_201_CREATED)
async def upload_grievance_attachment(
    grievance_id: int,
    file: UploadFile = File(...),
    is_proof: bool = Form(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    g = db.query(Grievance).filter(Grievance.id == grievance_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found.")
    if not can_view_grievance(current_user, g):
        raise HTTPException(status_code=403, detail="Access denied.")
    if len(g.attachments) >= 12:
        raise HTTPException(status_code=400, detail="Maximum attachment limit reached for this grievance.")
    att = await save_uploaded_file(db, file, current_user, grievance_id=g.id, is_proof=is_proof)
    return {
        "id": att.id,
        "file_type": att.file_type,
        "original_filename": att.original_filename,
        "mime_type": att.mime_type,
        "size_bytes": att.size_bytes,
        "extracted_text": att.extracted_text,
        "is_proof": att.is_proof,
        "download_url": f"/api/grievances/attachments/{att.id}",
        "created_at": att.created_at,
    }


@router.get("/grievances/attachments/{attachment_id}")
def download_attachment(
    attachment_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    att = db.query(Attachment).filter(Attachment.id == attachment_id).first()
    if not att:
        raise HTTPException(status_code=404, detail="Attachment not found.")
    if att.grievance_id:
        g = db.query(Grievance).filter(Grievance.id == att.grievance_id).first()
        if not g or not can_view_grievance(current_user, g):
            raise HTTPException(status_code=403, detail="Access denied.")
    elif att.uploaded_by_id != current_user.id and current_user.role != "super_admin":
        raise HTTPException(status_code=403, detail="Access denied.")

    file_path = settings.UPLOAD_DIR / att.stored_filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File missing from storage.")
    return FileResponse(
        path=str(file_path),
        media_type=att.mime_type,
        filename=att.original_filename,
        headers={"Content-Disposition": f'attachment; filename="{att.original_filename}"'},
    )


@router.post("/grievances/{grievance_id}/reopen")
def reopen_grievance(
    grievance_id: int,
    payload: GrievanceReopenRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    g = db.query(Grievance).filter(Grievance.id == grievance_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found.")
    if not (
        (current_user.role == "citizen" and g.citizen_id == current_user.id)
        or current_user.role in {"super_admin", "dept_admin"}
    ):
        raise HTTPException(status_code=403, detail="Only the submitting citizen or an authorized administrator can reopen this grievance.")
    if current_user.role == "dept_admin" and g.primary_department_id != current_user.department_id:
        raise HTTPException(status_code=403, detail="Cross-department reopen is not permitted.")
    if g.status != "RESOLVED":
        raise HTTPException(status_code=400, detail="Only resolved grievances can be reopened.")

    g.status = "REOPENED"
    g.reopened_count += 1
    db.add(StatusHistory(grievance_id=g.id, old_status="RESOLVED", new_status="REOPENED", changed_by_id=current_user.id, note=f"Reopened by {current_user.full_name}: {payload.reason.strip()}"))
    db.add(Remark(grievance_id=g.id, author_id=current_user.id, department_id=current_user.department_id, visibility="citizen", content=f"Reopened case: {payload.reason.strip()}"))
    if g.assigned_officer_id:
        notify_user(db, g.assigned_officer_id, f"Case Reopened: {g.tracking_id}", payload.reason.strip(), grievance_id=g.id)
    log_audit(db, current_user, "GRIEVANCE_REOPENED", "grievance", g.id, {"reason": payload.reason.strip()})
    db.commit()
    db.refresh(g)
    emit_realtime_event("grievance_reopened", {"grievance_id": g.id})
    return serialize_grievance_detail(g, current_user)


@router.post("/grievances/{grievance_id}/feedback", status_code=status.HTTP_201_CREATED)
def submit_feedback(
    grievance_id: int,
    payload: FeedbackCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    g = db.query(Grievance).filter(Grievance.id == grievance_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found.")
    if current_user.role != "citizen" or g.citizen_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the submitting citizen can leave feedback.")
    if g.status != "RESOLVED":
        raise HTTPException(status_code=400, detail="Feedback can be submitted once the grievance is resolved.")
    if g.feedback:
        g.feedback.rating = payload.rating
        g.feedback.comment = payload.comment.strip()
    else:
        db.add(Feedback(grievance_id=g.id, citizen_id=current_user.id, rating=payload.rating, comment=payload.comment.strip()))
    db.commit()
    return {"ok": True, "rating": payload.rating, "comment": payload.comment.strip()}


@router.get("/grievances/{grievance_id}/inspections")
def list_inspections(
    grievance_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from ..models import FieldInspection

    g = db.query(Grievance).filter(Grievance.id == grievance_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found.")
    if not can_view_grievance(current_user, g):
        raise HTTPException(status_code=403, detail="Access denied.")
    rows = (
        db.query(FieldInspection)
        .filter(FieldInspection.grievance_id == g.id)
        .order_by(FieldInspection.inspection_date.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "grievance_id": r.grievance_id,
            "inspector_name": r.inspector.full_name if r.inspector else "Official",
            "department_name": r.department.name if r.department else "",
            "inspection_date": r.inspection_date,
            "outcome": r.outcome,
            "remarks": r.remarks,
            "action_taken": r.action_taken,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/grievances/{grievance_id}/inspections", status_code=status.HTTP_201_CREATED)
def create_inspection(
    grievance_id: int,
    request: Request,
    payload: dict,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from ..models import FieldInspection
    from ..schemas import FieldInspectionCreate

    if current_user.role not in {"officer", "dept_admin", "super_admin"}:
        raise HTTPException(status_code=403, detail="Only government personnel can log field inspections.")
    g = db.query(Grievance).filter(Grievance.id == grievance_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found.")
    if not can_view_grievance(current_user, g):
        raise HTTPException(status_code=403, detail="Access denied.")

    parsed = FieldInspectionCreate(**payload)
    insp = FieldInspection(
        grievance_id=g.id,
        inspector_id=current_user.id,
        department_id=current_user.department_id or g.primary_department_id,
        inspection_date=parsed.inspection_date or datetime.now(timezone.utc),
        outcome=parsed.outcome,
        remarks=parsed.remarks.strip(),
        action_taken=parsed.action_taken.strip(),
    )
    db.add(insp)
    db.add(
        StatusHistory(
            grievance_id=g.id,
            old_status=g.status,
            new_status=g.status,
            changed_by_id=current_user.id,
            note=f"Field inspection ({parsed.outcome}): {parsed.remarks.strip()[:120] or 'Recorded'}",
        )
    )
    notify_user(
        db,
        g.citizen_id,
        f"Field Inspection Update: {g.tracking_id}",
        f"Inspection recorded by {current_user.full_name} — outcome: {parsed.outcome.replace('_', ' ')}.",
        grievance_id=g.id,
    )
    log_audit(db, current_user, "FIELD_INSPECTION_RECORDED", "grievance", g.id, {"outcome": parsed.outcome}, get_client_ip(request))
    db.commit()
    db.refresh(insp)
    return {
        "id": insp.id,
        "inspector_name": current_user.full_name,
        "department_name": insp.department.name if insp.department else "",
        "inspection_date": insp.inspection_date,
        "outcome": insp.outcome,
        "remarks": insp.remarks,
        "action_taken": insp.action_taken,
        "created_at": insp.created_at,
    }
