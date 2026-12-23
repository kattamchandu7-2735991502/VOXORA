from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..auth import get_client_ip, get_current_user, hash_password, require_roles
from ..database import get_db
from ..models import Department, Grievance, GrievanceSubtask, User
from ..roster import generate_next_officer_id, normalize_officer_id
from ..schemas import DeptOfficerCreate, OfficerAccountStatusUpdate
from ..services import log_audit, notify_user

router = APIRouter(prefix="/api/departments", tags=["departments"])


def _ensure_dept_access(user: User, dept: Department) -> None:
    if user.role == "super_admin":
        return
    if user.role in {"officer", "dept_admin"} and user.department_id == dept.id:
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Access denied: you are not authorized to access this department.",
    )


def _utc(dt: Optional[datetime]) -> Optional[datetime]:
    if not dt:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _urgency_key(g: Grievance, now: datetime) -> tuple[int, float]:
    base = {"CRITICAL": 60, "HIGH": 40, "MEDIUM": 22, "LOW": 8}.get(g.priority, 20)
    score = base
    if g.is_multi_dept:
        score += 12
    due = _utc(g.sla_due_at)
    if due and g.status != "RESOLVED":
        hours_left = (due - now).total_seconds() / 3600.0
        if hours_left < 0:
            score += 15
        elif hours_left <= 12:
            score += 8
    if g.status == "ESCALATED":
        score += 8
    created = _utc(g.created_at) or now
    return (min(100, score), -created.timestamp())


@router.get("/{dept_slug}/dashboard")
def department_dashboard(
    dept_slug: str,
    include_resolved: bool = False,
    current_user: User = Depends(require_roles("officer", "dept_admin", "super_admin")),
    db: Session = Depends(get_db),
):
    dept = db.query(Department).filter(Department.slug == dept_slug).first()
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found.")
    _ensure_dept_access(current_user, dept)

    now = datetime.now(timezone.utc)
    all_dept_rows = [
        g
        for g in db.query(Grievance).filter(Grievance.status != "SPAM_FLAGGED").all()
        if g.primary_department_id == dept.id or any(s.department_id == dept.id for s in g.subtasks)
    ]

    # Officers see only complaints/subtasks assigned to them; Dept Admin & Super Admin see all in dept
    if current_user.role == "officer":
        scoped_rows = [
            g
            for g in all_dept_rows
            if g.assigned_officer_id == current_user.id
            or any(s.assigned_officer_id == current_user.id for s in g.subtasks)
        ]
    else:
        scoped_rows = all_dept_rows

    open_count = sum(1 for g in scoped_rows if g.status != "RESOLVED")
    urgent_count = sum(1 for g in scoped_rows if g.status != "RESOLVED" and g.priority in {"CRITICAL", "HIGH"})
    resolved_count = sum(1 for g in scoped_rows if g.status == "RESOLVED")

    visible_rows = scoped_rows if include_resolved else [g for g in scoped_rows if g.status != "RESOLVED"]
    visible_rows.sort(key=lambda g: _urgency_key(g, now), reverse=True)

    complaints_out = []
    for idx, g in enumerate(visible_rows, start=1):
        due = _utc(g.sla_due_at)
        complaints_out.append({
            "id": g.id,
            "tracking_id": g.tracking_id,
            "title": g.title,
            "primary_department_name": g.primary_department.name if g.primary_department else dept.name,
            "district": g.district,
            "ward": g.ward,
            "priority": g.priority,
            "status": g.status,
            "is_overdue": bool(due and g.status != "RESOLVED" and due < now),
            "is_multi_dept": g.is_multi_dept,
            "assigned_officer_id": g.assigned_officer_id,
            "assigned_officer_name": g.assigned_officer.full_name if g.assigned_officer else "Unassigned",
            "assigned_officer_code": g.assigned_officer.officer_id if g.assigned_officer else None,
            "subtask_depts": [s.department.name for s in g.subtasks if s.department],
            "urgency_rank": idx if g.status != "RESOLVED" else None,
            "sla_due_at": g.sla_due_at,
            "created_at": g.created_at,
        })

    officers_out = []
    if current_user.role in {"dept_admin", "super_admin"}:
        dept_users = (
            db.query(User)
            .filter(User.department_id == dept.id, User.role.in_(["officer", "dept_admin"]))
            .order_by(User.role.desc(), User.officer_id, User.id)
            .all()
        )
        for u in dept_users:
            active_cases = (
                db.query(func.count(Grievance.id))
                .filter(Grievance.assigned_officer_id == u.id, Grievance.status.notin_(["RESOLVED", "SPAM_FLAGGED"]))
                .scalar()
                or 0
            )
            open_tasks = (
                db.query(func.count(GrievanceSubtask.id))
                .filter(
                    GrievanceSubtask.assigned_officer_id == u.id,
                    GrievanceSubtask.status.in_(["IN_PROGRESS", "PENDING", "ESCALATED"]),
                )
                .scalar()
                or 0
            )
            officers_out.append({
                "id": u.id,
                "officer_id": u.officer_id,
                "full_name": u.full_name,
                "role": u.role,
                "ward": u.ward,
                "district": u.district,
                "is_active": u.is_active,
                "active_load": active_cases + open_tasks,
            })

    return {
        "department": {
            "id": dept.id,
            "name": dept.name,
            "slug": dept.slug,
            "code": dept.code,
            "description": dept.description,
            "default_sla_hours": dept.default_sla_hours,
        },
        "viewer_role": current_user.role,
        "stats": {
            "open": open_count,
            "urgent": urgent_count,
            "resolved": resolved_count,
            "total": len(scoped_rows),
            "officers": len([o for o in officers_out if o["role"] == "officer"]),
        },
        "complaints": complaints_out,
        "officers": officers_out,
    }


@router.post("/{dept_slug}/officers", status_code=status.HTTP_201_CREATED)
def create_dept_officer(
    dept_slug: str,
    payload: DeptOfficerCreate,
    request: Request,
    current_user: User = Depends(require_roles("dept_admin", "super_admin")),
    db: Session = Depends(get_db),
):
    dept = db.query(Department).filter(Department.slug == dept_slug).first()
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found.")
    _ensure_dept_access(current_user, dept)

    off_id = normalize_officer_id(payload.officer_id) if payload.officer_id else generate_next_officer_id(db, dept, "officer")
    if db.query(User).filter(User.officer_id == off_id).first():
        raise HTTPException(status_code=409, detail=f"Officer ID '{off_id}' already exists.")

    email = (payload.email or "").strip().lower() or f"{off_id.lower()}@{dept.slug}.voxora.in"
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="Email already registered.")

    u = User(
        full_name=payload.full_name.strip(),
        officer_id=off_id,
        email=email,
        phone=payload.phone.strip(),
        password_hash=hash_password(payload.password),
        role="officer",
        department_id=dept.id,
        state=payload.state.strip() or "Telangana",
        district=payload.district.strip() or "Hyderabad",
        ward=payload.ward.strip(),
        is_verified=True,
        is_active=True,
        is_demo=False,
    )
    db.add(u)
    db.flush()
    notify_user(db, u.id, f"Welcome to {dept.name}", f"Your Officer ID is {u.officer_id}.")
    log_audit(db, current_user, "DEPT_OFFICER_CREATED", "user", u.id, {"officer_id": u.officer_id, "dept": dept.slug}, get_client_ip(request))
    db.commit()
    return {
        "id": u.id,
        "officer_id": u.officer_id,
        "full_name": u.full_name,
        "role": u.role,
        "department_slug": dept.slug,
        "is_active": u.is_active,
    }


@router.patch("/{dept_slug}/officers/{user_id}/status")
def toggle_dept_officer_status(
    dept_slug: str,
    user_id: int,
    payload: OfficerAccountStatusUpdate,
    request: Request,
    current_user: User = Depends(require_roles("dept_admin", "super_admin")),
    db: Session = Depends(get_db),
):
    dept = db.query(Department).filter(Department.slug == dept_slug).first()
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found.")
    _ensure_dept_access(current_user, dept)

    target = db.query(User).filter(User.id == user_id, User.department_id == dept.id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Officer not found in this department.")
    if target.id == current_user.id:
        raise HTTPException(status_code=400, detail="You cannot disable your own account.")
    if current_user.role == "dept_admin" and target.role != "officer":
        raise HTTPException(status_code=403, detail="Department Admins can only manage officer accounts.")

    target.is_active = payload.is_active
    log_audit(
        db,
        current_user,
        "OFFICER_STATUS_CHANGED",
        "user",
        target.id,
        {"officer_id": target.officer_id, "is_active": payload.is_active},
        get_client_ip(request),
    )
    db.commit()
    return {"id": target.id, "officer_id": target.officer_id, "is_active": target.is_active}
