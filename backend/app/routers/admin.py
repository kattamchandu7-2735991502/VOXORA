from __future__ import annotations

import json
import re

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..auth import get_client_ip, get_current_user, hash_password, require_roles
from ..database import get_db
from ..models import (
    AIAnalysis,
    AuditLog,
    ComplaintGroup,
    Department,
    DuplicateMatch,
    Escalation,
    ExternalIntegration,
    Grievance,
    IntegrationLog,
    SLAPolicy,
    User,
)
from ..roster import generate_next_officer_id, normalize_officer_id
from ..schemas import (
    AdminUserCreate,
    ApproveRoutingRequest,
    DepartmentCreate,
    DepartmentOut,
    DuplicateReviewRequest,
    OfficerAccountStatusUpdate,
    SLAPolicyUpdate,
)
from ..services import (
    detect_complaint_groups,
    log_audit,
    notify_user,
    pick_least_loaded_officer,
    run_escalation_sweep,
    serialize_grievance_detail,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/departments", response_model=list[DepartmentOut])
def list_departments(
    current_user: User = Depends(require_roles("super_admin", "dept_admin", "officer")),
    db: Session = Depends(get_db),
):
    return db.query(Department).order_by(Department.id).all()


@router.post("/departments", response_model=DepartmentOut, status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentCreate,
    request: Request,
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    slug = re.sub(r"[^a-z0-9]+", "-", payload.name.lower()).strip("-")
    if db.query(Department).filter((Department.name == payload.name) | (Department.slug == slug) | (Department.code == payload.code.upper())).first():
        raise HTTPException(status_code=409, detail="Department name, slug, or code already exists.")
    d = Department(
        name=payload.name.strip(),
        slug=slug,
        code=payload.code.upper().strip(),
        description=payload.description.strip(),
        default_sla_hours=payload.default_sla_hours,
        is_active=True,
    )
    db.add(d)
    db.flush()
    for pr, mult in [("CRITICAL", 0.35), ("HIGH", 0.65), ("MEDIUM", 1.0), ("LOW", 1.5)]:
        db.add(SLAPolicy(department_id=d.id, priority=pr, response_hours=max(2, int(payload.default_sla_hours * 0.2 * mult)), resolution_hours=max(6, int(payload.default_sla_hours * mult))))
    log_audit(db, current_user, "DEPARTMENT_CREATED", "department", d.id, {"name": d.name}, get_client_ip(request))
    db.commit()
    db.refresh(d)
    return d


@router.get("/users")
def list_users(
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    users = db.query(User).order_by(User.role, User.department_id, User.officer_id, User.id).all()
    return [
        {
            "id": u.id,
            "officer_id": u.officer_id,
            "full_name": u.full_name,
            "email": u.email,
            "role": u.role,
            "department_id": u.department_id,
            "department_name": u.department.name if u.department else None,
            "department_slug": u.department.slug if u.department else None,
            "state": u.state,
            "district": u.district,
            "ward": u.ward,
            "is_active": u.is_active,
            "is_demo": u.is_demo,
        }
        for u in users
    ]


@router.get("/departments-overview")
def departments_overview(
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    depts = db.query(Department).order_by(Department.id).all()
    grievances = db.query(Grievance).filter(Grievance.status != "SPAM_FLAGGED").all()
    out = []
    for d in depts:
        d_users = db.query(User).filter(User.department_id == d.id).all()
        d_rows = [
            g for g in grievances
            if g.primary_department_id == d.id or any(s.department_id == d.id for s in g.subtasks)
        ]
        out.append({
            "id": d.id,
            "name": d.name,
            "slug": d.slug,
            "code": d.code,
            "officers": sum(1 for u in d_users if u.role == "officer"),
            "admins": sum(1 for u in d_users if u.role == "dept_admin"),
            "disabled": sum(1 for u in d_users if not u.is_active),
            "open": sum(1 for g in d_rows if g.status != "RESOLVED"),
            "urgent": sum(1 for g in d_rows if g.status != "RESOLVED" and g.priority in {"CRITICAL", "HIGH"}),
            "resolved": sum(1 for g in d_rows if g.status == "RESOLVED"),
        })
    return {
        "totals": {
            "departments": len(depts),
            "officers": db.query(User).filter(User.role == "officer").count(),
            "dept_admins": db.query(User).filter(User.role == "dept_admin").count(),
            "super_admins": db.query(User).filter(User.role == "super_admin").count(),
            "disabled_accounts": db.query(User).filter(User.is_active.is_(False)).count(),
            "open_complaints": sum(1 for g in grievances if g.status != "RESOLVED"),
            "resolved_complaints": sum(1 for g in grievances if g.status == "RESOLVED"),
        },
        "departments": out,
    }


@router.patch("/users/{user_id}/status")
def toggle_user_status(
    user_id: int,
    payload: OfficerAccountStatusUpdate,
    request: Request,
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")
    if target.id == current_user.id:
        raise HTTPException(status_code=400, detail="You cannot disable your own account.")
    target.is_active = payload.is_active
    log_audit(db, current_user, "USER_STATUS_CHANGED", "user", target.id, {"officer_id": target.officer_id, "is_active": payload.is_active}, get_client_ip(request))
    db.commit()
    return {"id": target.id, "officer_id": target.officer_id, "is_active": target.is_active}


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_staff_user(
    payload: AdminUserCreate,
    request: Request,
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status_code=409, detail="Email already registered.")
    dept = None
    if payload.role in {"officer", "dept_admin"}:
        if not payload.department_id:
            raise HTTPException(status_code=400, detail="Department is required for officer and dept_admin accounts.")
        dept = db.query(Department).filter(Department.id == payload.department_id).first()
        if not dept:
            raise HTTPException(status_code=404, detail="Department not found.")
    off_id = (
        normalize_officer_id(payload.officer_id)
        if payload.officer_id
        else generate_next_officer_id(db, dept, payload.role)
    )
    if db.query(User).filter(User.officer_id == off_id).first():
        raise HTTPException(status_code=409, detail=f"Officer ID '{off_id}' already exists.")
    u = User(
        full_name=payload.full_name.strip(),
        officer_id=off_id,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        department_id=payload.department_id,
        state=payload.state,
        district=payload.district,
        ward=payload.ward,
        is_verified=True,
        is_active=True,
        is_demo=False,
    )
    db.add(u)
    db.flush()
    log_audit(db, current_user, "STAFF_USER_CREATED", "user", u.id, {"officer_id": u.officer_id, "role": u.role, "dept_id": u.department_id}, get_client_ip(request))
    db.commit()
    return {"id": u.id, "officer_id": u.officer_id, "full_name": u.full_name, "email": u.email, "role": u.role}


@router.get("/sla-policies")
def list_sla_policies(
    current_user: User = Depends(require_roles("super_admin", "dept_admin")),
    db: Session = Depends(get_db),
):
    q = db.query(SLAPolicy)
    if current_user.role == "dept_admin":
        q = q.filter(SLAPolicy.department_id == current_user.department_id)
    rows = q.order_by(SLAPolicy.department_id, SLAPolicy.priority).all()
    return [
        {
            "id": s.id,
            "department_id": s.department_id,
            "department_name": s.department.name if s.department else "",
            "priority": s.priority,
            "response_hours": s.response_hours,
            "resolution_hours": s.resolution_hours,
            "escalation_l1_pct": s.escalation_l1_pct,
            "escalation_l2_pct": s.escalation_l2_pct,
            "escalation_l3_pct": s.escalation_l3_pct,
            "escalation_l4_pct": s.escalation_l4_pct,
            "escalation_l5_pct": s.escalation_l5_pct,
        }
        for s in rows
    ]


@router.put("/sla-policies/{policy_id}")
def update_sla_policy(
    policy_id: int,
    payload: SLAPolicyUpdate,
    request: Request,
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    s = db.query(SLAPolicy).filter(SLAPolicy.id == policy_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="SLA policy not found.")
    for field in ["response_hours", "resolution_hours", "escalation_l1_pct", "escalation_l2_pct", "escalation_l3_pct", "escalation_l4_pct", "escalation_l5_pct"]:
        setattr(s, field, getattr(payload, field))
    log_audit(db, current_user, "SLA_POLICY_UPDATED", "sla_policy", s.id, {"resolution_hours": s.resolution_hours}, get_client_ip(request))
    db.commit()
    return {"ok": True, "id": s.id, "resolution_hours": s.resolution_hours}


@router.get("/escalations")
def list_escalations(
    current_user: User = Depends(require_roles("super_admin", "dept_admin")),
    db: Session = Depends(get_db),
):
    rows = db.query(Escalation).order_by(Escalation.created_at.desc()).limit(100).all()
    out = []
    for e in rows:
        g = e.grievance
        if current_user.role == "dept_admin" and g.primary_department_id != current_user.department_id:
            continue
        out.append({
            "id": e.id,
            "grievance_id": e.grievance_id,
            "tracking_id": g.tracking_id if g else "",
            "title": g.title if g else "",
            "department_name": g.primary_department.name if g and g.primary_department else "",
            "subtask_id": e.subtask_id,
            "level": e.level,
            "escalated_to_role": e.escalated_to_role,
            "reason": e.reason,
            "status": e.status,
            "created_at": e.created_at,
        })
    return out


@router.post("/escalations/sweep")
def trigger_escalation_sweep(
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    return run_escalation_sweep(db, actor=current_user)


@router.get("/ai-accuracy")
def ai_accuracy_stats(
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    rows = db.query(AIAnalysis).filter(AIAnalysis.final_human_sector.isnot(None)).all()
    total = len(rows)
    matches = sum(1 for r in rows if r.primary_sector == r.final_human_sector)
    mode_counts: dict[str, int] = {}
    for r in rows:
        mode_counts[r.analysis_mode] = mode_counts.get(r.analysis_mode, 0) + 1
    mismatches = [
        {
            "id": r.id,
            "grievance_id": r.grievance_id,
            "ai_sector": r.primary_sector,
            "human_sector": r.final_human_sector,
            "confidence": r.confidence_score,
            "mode": r.analysis_mode,
        }
        for r in rows
        if r.primary_sector != r.final_human_sector
    ][:20]
    return {
        "total_reviewed": total,
        "matches": matches,
        "accuracy_pct": round((matches / total) * 100, 1) if total else 0.0,
        "mode_breakdown": mode_counts,
        "recent_overrides": mismatches,
    }


@router.get("/duplicates")
def list_duplicates(
    current_user: User = Depends(require_roles("super_admin", "dept_admin")),
    db: Session = Depends(get_db),
):
    rows = db.query(DuplicateMatch).order_by(DuplicateMatch.created_at.desc()).limit(50).all()
    out = []
    for d in rows:
        g1 = db.query(Grievance).filter(Grievance.id == d.grievance_id).first()
        g2 = db.query(Grievance).filter(Grievance.id == d.matched_grievance_id).first()
        if not g1 or not g2:
            continue
        if current_user.role == "dept_admin" and g1.primary_department_id != current_user.department_id:
            continue
        out.append({
            "id": d.id,
            "grievance_id": g1.id,
            "tracking_id": g1.tracking_id,
            "title": g1.title,
            "matched_grievance_id": g2.id,
            "matched_tracking_id": g2.tracking_id,
            "matched_title": g2.title,
            "similarity_pct": round(d.similarity_score * 100, 1),
            "geo_distance_km": d.geo_distance_km,
            "reason": d.reason,
            "reviewed_status": d.reviewed_status,
        })
    return out


@router.post("/duplicates/{match_id}/review")
def review_duplicate(
    match_id: int,
    payload: DuplicateReviewRequest,
    current_user: User = Depends(require_roles("super_admin", "dept_admin")),
    db: Session = Depends(get_db),
):
    d = db.query(DuplicateMatch).filter(DuplicateMatch.id == match_id).first()
    if not d:
        raise HTTPException(status_code=404, detail="Duplicate match not found.")
    d.reviewed_status = payload.status
    d.reviewed_by_id = current_user.id
    log_audit(db, current_user, "DUPLICATE_REVIEWED", "duplicate_match", d.id, {"status": payload.status})
    db.commit()
    return {"ok": True, "reviewed_status": d.reviewed_status}


@router.get("/spam")
def list_spam_flagged(
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    rows = db.query(Grievance).filter((Grievance.status == "SPAM_FLAGGED") | (Grievance.spam_risk >= 0.45)).order_by(Grievance.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "tracking_id": r.tracking_id,
            "title": r.title,
            "spam_risk": r.spam_risk,
            "status": r.status,
            "department_name": r.primary_department.name if r.primary_department else r.category,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.post("/complaints/{grievance_id}/approve-routing")
def approve_or_correct_routing(
    grievance_id: int,
    payload: ApproveRoutingRequest,
    request: Request,
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    g = db.query(Grievance).filter(Grievance.id == grievance_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Grievance not found.")

    old_dept_name = g.primary_department.name if g.primary_department else g.category
    changed = False
    if payload.department_id and payload.department_id != g.primary_department_id:
        dept = db.query(Department).filter(Department.id == payload.department_id, Department.is_active.is_(True)).first()
        if not dept:
            raise HTTPException(status_code=404, detail="Target department not found.")
        g.primary_department_id = dept.id
        g.category = dept.name
        changed = True
        if not payload.officer_id:
            off = pick_least_loaded_officer(db, dept.id, g.state, g.district, g.ward)
            g.assigned_officer_id = off.id if off else None
    if payload.officer_id:
        off = db.query(User).filter(User.id == payload.officer_id, User.role == "officer", User.is_active.is_(True)).first()
        if not off:
            raise HTTPException(status_code=404, detail="Target officer not found.")
        g.assigned_officer_id = off.id
        changed = True

    g.verify_ai_badge = False
    g.is_misrouted = False
    for ai_row in g.ai_analyses:
        ai_row.final_human_sector = g.category
    if g.assigned_officer_id:
        notify_user(db, g.assigned_officer_id, f"Routing Confirmed: {g.tracking_id}", payload.note.strip() or f"Assigned under {g.category}.", grievance_id=g.id)
    log_audit(
        db,
        current_user,
        "ROUTING_CORRECTED" if changed else "ROUTING_APPROVED",
        "grievance",
        g.id,
        {"old_dept": old_dept_name, "new_dept": g.category, "note": payload.note.strip()},
        get_client_ip(request),
    )
    db.commit()
    db.refresh(g)
    return serialize_grievance_detail(g, current_user)


@router.get("/integrations")
def list_integrations(
    current_user: User = Depends(require_roles("super_admin", "dept_admin")),
    db: Session = Depends(get_db),
):
    rows = db.query(ExternalIntegration).order_by(ExternalIntegration.id).all()
    out = []
    for r in rows:
        log_count = db.query(IntegrationLog).filter(IntegrationLog.integration_id == r.id).count()
        fail_count = db.query(IntegrationLog).filter(IntegrationLog.integration_id == r.id, IntegrationLog.status == "FAILED").count()
        out.append({
            "id": r.id,
            "name": r.name,
            "domain": r.domain,
            "department_id": r.department_id,
            "department_name": r.department.name if r.department else "General",
            "integration_type": r.integration_type,
            "endpoint_url": r.endpoint_url,
            "auth_configured": r.auth_configured,
            "status": r.status,
            "notes": r.notes,
            "log_count": log_count,
            "fail_count": fail_count,
            "is_active": r.is_active,
        })
    return out


@router.post("/integrations", status_code=status.HTTP_201_CREATED)
def create_integration(
    payload: dict,
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    name = str(payload.get("name", "")).strip()
    domain = str(payload.get("domain", "")).strip()
    if len(name) < 2 or len(domain) < 3:
        raise HTTPException(status_code=400, detail="Integration name and domain are required.")
    integ = ExternalIntegration(
        name=name,
        domain=domain,
        department_id=payload.get("department_id") or None,
        integration_type=str(payload.get("integration_type", "handoff")),
        endpoint_url=str(payload.get("endpoint_url", "")).strip(),
        auth_configured=bool(payload.get("auth_configured", False)),
        status="HANDOFF_ONLY",
        notes=str(payload.get("notes", "")).strip(),
        is_active=True,
    )
    db.add(integ)
    log_audit(db, current_user, "INTEGRATION_CREATED", "external_integration", domain, {"name": name})
    db.commit()
    db.refresh(integ)
    return {"id": integ.id, "name": integ.name, "domain": integ.domain, "status": integ.status}


@router.get("/integrations/logs")
def list_integration_logs(
    current_user: User = Depends(require_roles("super_admin", "dept_admin")),
    db: Session = Depends(get_db),
):
    rows = db.query(IntegrationLog).order_by(IntegrationLog.created_at.desc()).limit(100).all()
    return [
        {
            "id": l.id,
            "integration_name": l.integration.name if l.integration else "",
            "domain": l.integration.domain if l.integration else "",
            "tracking_id": l.grievance.tracking_id if l.grievance else "",
            "task_code": l.task_code,
            "status": l.status,
            "attempt_count": l.attempt_count,
            "message": l.message,
            "created_at": l.created_at,
        }
        for l in rows
    ]


@router.post("/integrations/logs/{log_id}/retry")
def retry_integration_log(
    log_id: int,
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    log = db.query(IntegrationLog).filter(IntegrationLog.id == log_id).first()
    if not log:
        raise HTTPException(status_code=404, detail="Integration log not found.")
    log.attempt_count += 1
    log.message = (
        f"Retry #{log.attempt_count}: Checked configuration — no live external API connected yet; "
        "retained safe manual handoff."
    )
    log.status = "HANDOFF_CREATED"
    log_audit(db, current_user, "INTEGRATION_RETRY", "integration_log", log.id, {"attempt": log.attempt_count})
    db.commit()
    return {"ok": True, "attempt_count": log.attempt_count, "status": log.status}


@router.get("/groups")
def list_complaint_groups(
    current_user: User = Depends(require_roles("super_admin", "dept_admin", "officer")),
    db: Session = Depends(get_db),
):
    rows = db.query(ComplaintGroup).order_by(ComplaintGroup.complaint_count.desc()).all()
    return [
        {
            "id": g.id,
            "group_code": g.group_code,
            "title": g.title,
            "category": g.category,
            "state": g.state,
            "district": g.district,
            "ward": g.ward,
            "department_name": g.primary_department.name if g.primary_department else g.category,
            "status": g.status,
            "complaint_count": g.complaint_count,
        }
        for g in rows
    ]


@router.post("/groups/detect")
def run_group_detection(
    current_user: User = Depends(require_roles("super_admin", "dept_admin")),
    db: Session = Depends(get_db),
):
    res = detect_complaint_groups(db)
    log_audit(db, current_user, "COMPLAINT_GROUPS_DETECTED", "system", "groups", res)
    db.commit()
    return res


@router.get("/announcements")
def list_announcements_admin(
    current_user: User = Depends(require_roles("super_admin", "dept_admin")),
    db: Session = Depends(get_db),
):
    from ..models import Announcement

    rows = db.query(Announcement).order_by(Announcement.created_at.desc()).limit(50).all()
    return [
        {
            "id": a.id,
            "title": a.title,
            "message": a.message,
            "announcement_type": a.announcement_type,
            "target_state": a.target_state,
            "target_district": a.target_district,
            "target_category": a.target_category,
            "recipients_notified": a.recipients_notified,
            "created_by_name": a.created_by.full_name if a.created_by else "Admin",
            "created_at": a.created_at,
        }
        for a in rows
    ]


@router.post("/announcements", status_code=status.HTTP_201_CREATED)
def create_announcement(
    payload: dict,
    current_user: User = Depends(require_roles("super_admin", "dept_admin")),
    db: Session = Depends(get_db),
):
    from ..models import Announcement
    from ..schemas import AnnouncementCreate

    parsed = AnnouncementCreate(**payload)
    # Deliver in-app notifications to matching citizens
    cq = db.query(User).filter(User.role == "citizen", User.is_active.is_(True))
    if parsed.target_state:
        cq = cq.filter(User.state == parsed.target_state)
    if parsed.target_district:
        cq = cq.filter(User.district == parsed.target_district)
    citizens = cq.all()

    ann = Announcement(
        title=parsed.title.strip(),
        message=parsed.message.strip(),
        announcement_type=parsed.announcement_type,
        target_state=parsed.target_state.strip(),
        target_district=parsed.target_district.strip(),
        target_category=parsed.target_category.strip(),
        created_by_id=current_user.id,
        recipients_notified=len(citizens),
    )
    db.add(ann)
    for c in citizens:
        notify_user(db, c.id, f"[{parsed.announcement_type}] {ann.title}", ann.message)
    log_audit(db, current_user, "ANNOUNCEMENT_SENT", "announcement", ann.title[:40], {"recipients": len(citizens)})
    db.commit()
    db.refresh(ann)
    return {
        "id": ann.id,
        "title": ann.title,
        "recipients_notified": ann.recipients_notified,
        "delivery_note": "Delivered in-app. External SMS/email require configured provider credentials in .env.",
    }


@router.get("/audit-logs")
def list_audit_logs(
    current_user: User = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    rows = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(150).all()
    return [
        {
            "id": a.id,
            "actor_role": a.actor_role,
            "actor_label": a.actor_label,
            "action": a.action,
            "entity_type": a.entity_type,
            "entity_id": a.entity_id,
            "details": json.loads(a.details_json or "{}"),
            "created_at": a.created_at,
        }
        for a in rows
    ]
