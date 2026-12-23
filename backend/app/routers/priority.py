from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..auth import get_client_ip, get_current_user, require_roles
from ..database import get_db
from ..events import emit_realtime_event
from ..models import Grievance, GrievanceSubtask, PriorityHistory, User
from ..priority_engine import (
    LEVEL_LABELS,
    LEVEL_ORDER,
    LEVEL_TO_LEGACY,
    compute_priority_intelligence,
    evaluate_and_save_priority,
)
from ..services import can_view_grievance, log_audit, notify_user

router = APIRouter(prefix="/api/priority", tags=["priority-intelligence"])


class PriorityAnalyzeRequest(BaseModel):
    title: str = ""
    description: str = ""
    category: str = ""
    voice_transcript: str = ""
    image_count: int = 0
    is_multi_dept: bool = False


class PriorityUpdateRequest(BaseModel):
    action: str = Field(..., pattern="^(approve|override)$")
    priority_level: Optional[str] = Field(None, pattern="^(P0|P1|P2|P3)$")
    priority_score: Optional[float] = Field(None, ge=0, le=100)
    reason: str = ""


def _scoped_query(db: Session, user: User):
    q = db.query(Grievance).filter(Grievance.status != "SPAM_FLAGGED")
    if user.role == "citizen":
        return q.filter(Grievance.citizen_id == user.id)
    if user.role == "officer":
        sub_gids = [
            r[0]
            for r in db.query(GrievanceSubtask.grievance_id)
            .filter(GrievanceSubtask.assigned_officer_id == user.id)
            .all()
        ]
        return q.filter(or_(Grievance.assigned_officer_id == user.id, Grievance.id.in_(sub_gids))) if sub_gids else q.filter(Grievance.assigned_officer_id == user.id)
    if user.role == "dept_admin":
        sub_gids = [
            r[0]
            for r in db.query(GrievanceSubtask.grievance_id)
            .filter(GrievanceSubtask.department_id == user.department_id)
            .all()
        ]
        return q.filter(or_(Grievance.primary_department_id == user.department_id, Grievance.id.in_(sub_gids))) if sub_gids else q.filter(Grievance.primary_department_id == user.department_id)
    return q


def _serialize_item(g: Grievance, user: User) -> dict:
    try:
        factors = json.loads(g.priority_factors_json or "{}")
    except Exception:
        factors = {}
    return {
        "id": g.id,
        "tracking_id": g.tracking_id,
        "title": g.title,
        "summary": g.summary or (g.description[:180] if g.description else ""),
        "category": g.category,
        "primary_department_id": g.primary_department_id,
        "primary_department_name": g.primary_department.name if g.primary_department else "",
        "state": g.state,
        "district": g.district,
        "ward": g.ward,
        "status": g.status,
        "priority": g.priority,
        "priority_level": g.priority_level or "P2",
        "priority_label": LEVEL_LABELS.get(g.priority_level or "P2", "P2 – Medium"),
        "priority_score": round(float(g.priority_score or 0.0), 1),
        "factors": factors,
        "explanation": g.priority_explanation or "",
        "recommended_action": g.recommended_action or "",
        "estimated_people_affected": int(g.estimated_people_affected or 10),
        "emergency_flag": bool(g.emergency_flag),
        "needs_human_review": bool(g.priority_needs_review),
        "priority_overridden": bool(g.priority_overridden),
        "is_multi_dept": bool(g.is_multi_dept),
        "subtask_depts": [s.department.name for s in g.subtasks if s.department],
        "sla_due_at": g.sla_due_at,
        "priority_evaluated_at": g.priority_evaluated_at,
        "created_at": g.created_at,
        "can_modify": user.role in {"officer", "dept_admin", "super_admin"},
    }


@router.post("/analyze")
def analyze_priority(payload: PriorityAnalyzeRequest, current_user: User = Depends(get_current_user)):
    """Calculate transparent Voxora Priority Intelligence score & explanation (preview)."""
    return compute_priority_intelligence(
        title=payload.title,
        description=payload.description,
        category=payload.category,
        voice_transcript=payload.voice_transcript,
        image_count=payload.image_count,
        is_multi_dept=payload.is_multi_dept,
    )


@router.post("/grievances/{grievance_id}/evaluate")
def reevaluate_grievance_priority(
    grievance_id: int,
    request: Request,
    current_user: User = Depends(require_roles("officer", "dept_admin", "super_admin")),
    db: Session = Depends(get_db),
):
    g = db.query(Grievance).filter(Grievance.id == grievance_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    if not can_view_grievance(current_user, g):
        raise HTTPException(status_code=403, detail="Access denied.")
    res = evaluate_and_save_priority(db, g, change_type="ai_recalc", actor=current_user, reason="Manual AI re-evaluation requested")
    log_audit(db, current_user, "PRIORITY_REEVALUATED", "grievance", g.id, {"level": res["priority_level"], "score": res["priority_score"]}, get_client_ip(request))
    db.commit()
    db.refresh(g)
    emit_realtime_event("priority_updated", {"grievance_id": g.id, "priority_level": g.priority_level})
    return _serialize_item(g, current_user)


@router.get("/queue")
def priority_queue(
    priority_level: Optional[str] = Query(None, pattern="^(P0|P1|P2|P3)$"),
    department_id: Optional[int] = None,
    location: Optional[str] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    search: Optional[str] = None,
    include_resolved: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = _scoped_query(db, current_user)
    if priority_level:
        q = q.filter(Grievance.priority_level == priority_level)
    if department_id:
        sub_gids = [
            r[0]
            for r in db.query(GrievanceSubtask.grievance_id)
            .filter(GrievanceSubtask.department_id == department_id)
            .all()
        ]
        q = q.filter(or_(Grievance.primary_department_id == department_id, Grievance.id.in_(sub_gids))) if sub_gids else q.filter(Grievance.primary_department_id == department_id)
    if status_filter:
        q = q.filter(Grievance.status == status_filter)
    elif not include_resolved:
        q = q.filter(Grievance.status != "RESOLVED")
    if location:
        like_loc = f"%{location.strip()}%"
        q = q.filter(or_(Grievance.state.ilike(like_loc), Grievance.district.ilike(like_loc), Grievance.ward.ilike(like_loc)))
    if search:
        like_s = f"%{search.strip()}%"
        q = q.filter(or_(Grievance.tracking_id.ilike(like_s), Grievance.title.ilike(like_s), Grievance.category.ilike(like_s)))
    if date_from:
        try:
            dt_f = datetime.fromisoformat(date_from)
            q = q.filter(Grievance.created_at >= dt_f)
        except ValueError:
            pass
    if date_to:
        try:
            dt_t = datetime.fromisoformat(date_to).replace(hour=23, minute=59, second=59)
            q = q.filter(Grievance.created_at <= dt_t)
        except ValueError:
            pass

    rows = q.all()
    now = datetime.now(timezone.utc)

    def _sort_key(g: Grievance):
        lvl_rank = LEVEL_ORDER.get(g.priority_level or "P2", 2)
        score = float(g.priority_score or 0.0)
        created = g.created_at if g.created_at and g.created_at.tzinfo else (g.created_at.replace(tzinfo=timezone.utc) if g.created_at else now)
        due = g.sla_due_at if g.sla_due_at and g.sla_due_at.tzinfo else (g.sla_due_at.replace(tzinfo=timezone.utc) if g.sla_due_at else now)
        return (lvl_rank, -score, due.timestamp(), created.timestamp())

    rows.sort(key=_sort_key)
    items = []
    for idx, g in enumerate(rows, start=1):
        d = _serialize_item(g, current_user)
        d["queue_rank"] = idx
        items.append(d)

    return {
        "total": len(items),
        "items": items,
        "fairness_note": "Ordered strictly P0 → P1 → P2 → P3, then Priority Score, SLA deadline, and age. Never uses citizen identity or economic status.",
    }


@router.patch("/grievances/{grievance_id}")
def update_grievance_priority(
    grievance_id: int,
    payload: PriorityUpdateRequest,
    request: Request,
    current_user: User = Depends(require_roles("officer", "dept_admin", "super_admin")),
    db: Session = Depends(get_db),
):
    g = db.query(Grievance).filter(Grievance.id == grievance_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    if not can_view_grievance(current_user, g):
        raise HTTPException(status_code=403, detail="Access denied.")

    old_level = g.priority_level or "P2"
    old_score = float(g.priority_score or 0.0)

    if payload.action == "approve":
        g.priority_needs_review = False
        g.priority_evaluated_at = datetime.now(timezone.utc)
        db.add(
            PriorityHistory(
                grievance_id=g.id,
                old_level=old_level,
                new_level=old_level,
                old_score=old_score,
                new_score=old_score,
                change_type="officer_approved",
                reason=payload.reason.strip() or f"AI priority {old_level} approved by {current_user.full_name}.",
                changed_by_id=current_user.id,
            )
        )
        log_audit(db, current_user, "PRIORITY_APPROVED", "grievance", g.id, {"level": old_level, "score": old_score}, get_client_ip(request))
    else:
        if not payload.priority_level:
            raise HTTPException(status_code=400, detail="New priority level (P0–P3) is required for an override.")
        if len(payload.reason.strip()) < 5:
            raise HTTPException(status_code=400, detail="A mandatory reason (at least 5 characters) is required to override AI priority.")
        default_scores = {"P0": 92.0, "P1": 72.0, "P2": 48.0, "P3": 22.0}
        new_score = round(float(payload.priority_score if payload.priority_score is not None else default_scores[payload.priority_level]), 1)
        g.priority_level = payload.priority_level
        g.priority = LEVEL_TO_LEGACY[payload.priority_level]
        g.priority_score = new_score
        g.priority_overridden = True
        g.priority_needs_review = False
        g.priority_evaluated_at = datetime.now(timezone.utc)
        db.add(
            PriorityHistory(
                grievance_id=g.id,
                old_level=old_level,
                new_level=payload.priority_level,
                old_score=old_score,
                new_score=new_score,
                change_type="officer_override",
                reason=payload.reason.strip(),
                changed_by_id=current_user.id,
            )
        )
        log_audit(
            db,
            current_user,
            "PRIORITY_OVERRIDDEN",
            "grievance",
            g.id,
            {"old_level": old_level, "new_level": payload.priority_level, "reason": payload.reason.strip()},
            get_client_ip(request),
        )
        if g.citizen_id:
            notify_user(
                db,
                g.citizen_id,
                "Priority Updated",
                f"Officer updated review priority for '{g.title}' to {LEVEL_LABELS[payload.priority_level]}.",
                g.id,
            )

    db.commit()
    db.refresh(g)
    emit_realtime_event("priority_updated", {"grievance_id": g.id, "priority_level": g.priority_level})
    return _serialize_item(g, current_user)


@router.get("/analytics")
def priority_analytics(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = _scoped_query(db, current_user).all()
    counts = {"P0": 0, "P1": 0, "P2": 0, "P3": 0}
    awaiting = 0
    needs_review = 0
    emergencies = 0
    by_dept: dict[str, dict] = {}
    by_location: dict[str, int] = {}

    for g in rows:
        lvl = g.priority_level if g.priority_level in counts else "P2"
        counts[lvl] += 1
        if g.status != "RESOLVED":
            awaiting += 1
        if g.priority_needs_review:
            needs_review += 1
        if g.emergency_flag:
            emergencies += 1

        dname = g.primary_department.name if g.primary_department else "Other"
        bucket = by_dept.setdefault(dname, {"department": dname, "P0": 0, "P1": 0, "P2": 0, "P3": 0, "total": 0})
        bucket[lvl] += 1
        bucket["total"] += 1

        if lvl in {"P0", "P1"} and g.status != "RESOLVED":
            loc = g.district or g.state or "Unknown"
            by_location[loc] = by_location.get(loc, 0) + 1

    top_locations = [
        {"location": k, "critical_high": v}
        for k, v in sorted(by_location.items(), key=lambda x: -x[1])[:8]
    ]
    dept_list = sorted(by_dept.values(), key=lambda x: (-x["P0"], -x["P1"], -x["total"]))

    return {
        "kpis": {
            "total_analysed": len(rows),
            "P0": counts["P0"],
            "P1": counts["P1"],
            "P2": counts["P2"],
            "P3": counts["P3"],
            "awaiting_action": awaiting,
            "needs_human_review": needs_review,
            "emergencies": emergencies,
        },
        "distribution": [
            {"level": "P0 – Critical", "code": "P0", "count": counts["P0"]},
            {"level": "P1 – High", "code": "P1", "count": counts["P1"]},
            {"level": "P2 – Medium", "code": "P2", "count": counts["P2"]},
            {"level": "P3 – Low", "code": "P3", "count": counts["P3"]},
        ],
        "by_department": dept_list,
        "by_location_critical": top_locations,
        "scope_role": current_user.role,
    }


@router.get("/grievances/{grievance_id}/history")
def priority_history(
    grievance_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    g = db.query(Grievance).filter(Grievance.id == grievance_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    if not can_view_grievance(current_user, g):
        raise HTTPException(status_code=403, detail="Access denied.")
    rows = (
        db.query(PriorityHistory)
        .filter(PriorityHistory.grievance_id == g.id)
        .order_by(PriorityHistory.created_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "old_level": r.old_level,
            "new_level": r.new_level,
            "old_score": round(float(r.old_score or 0.0), 1),
            "new_score": round(float(r.new_score or 0.0), 1),
            "change_type": r.change_type,
            "reason": r.reason,
            "changed_by_name": r.changed_by.full_name if r.changed_by else "Voxora AI",
            "created_at": r.created_at,
        }
        for r in rows
    ]
