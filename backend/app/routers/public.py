from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Department, Feedback, Grievance, GrievanceSubtask, StatusHistory
from ..schemas import DepartmentOut

router = APIRouter(prefix="/api/public", tags=["public"])


@router.get("/departments", response_model=list[DepartmentOut])
def public_departments(db: Session = Depends(get_db)):
    return db.query(Department).filter(Department.is_active.is_(True)).order_by(Department.id).all()


@router.get("/stats")
def public_stats(db: Session = Depends(get_db)):
    total = db.query(func.count(Grievance.id)).scalar() or 0
    resolved = db.query(func.count(Grievance.id)).filter(Grievance.status == "RESOLVED").scalar() or 0
    in_progress = db.query(func.count(Grievance.id)).filter(Grievance.status.in_(["IN_PROGRESS", "ASSIGNED", "NEEDS_INFO", "REOPENED"])).scalar() or 0
    multi_dept = db.query(func.count(Grievance.id)).filter(Grievance.is_multi_dept.is_(True)).scalar() or 0
    dept_count = db.query(func.count(Department.id)).filter(Department.is_active.is_(True)).scalar() or 0
    avg_rating = db.query(func.avg(Feedback.rating)).scalar()

    resolution_rate = round((resolved / total) * 100, 1) if total else 0.0
    return {
        "total_grievances": total,
        "resolved_count": resolved,
        "in_progress_count": in_progress,
        "multi_dept_count": multi_dept,
        "departments_active": dept_count,
        "resolution_rate_pct": resolution_rate,
        "avg_citizen_rating": round(float(avg_rating), 2) if avg_rating else 4.2,
        "data_label": "Synthetic Demo Data",
    }


@router.get("/track/{tracking_id}")
def public_track(tracking_id: str, db: Session = Depends(get_db)):
    """Strictly zero-PII public lookup by tracking ID."""
    g = db.query(Grievance).filter(func.upper(Grievance.tracking_id) == tracking_id.strip().upper()).first()
    if not g:
        raise HTTPException(status_code=404, detail="No grievance found with that tracking ID.")

    # Only high-level, non-PII milestones
    history = (
        db.query(StatusHistory)
        .filter(StatusHistory.grievance_id == g.id)
        .order_by(StatusHistory.created_at)
        .all()
    )
    subtasks = (
        db.query(GrievanceSubtask)
        .filter(GrievanceSubtask.grievance_id == g.id)
        .order_by(GrievanceSubtask.step_order)
        .all()
    )

    return {
        "tracking_id": g.tracking_id,
        "category": g.category,
        "primary_department": g.primary_department.name if g.primary_department else g.category,
        "status": g.status,
        "priority": g.priority,
        "state": g.state,
        "district": g.district,
        "is_multi_dept": g.is_multi_dept,
        "created_at": g.created_at,
        "updated_at": g.updated_at,
        "resolved_at": g.resolved_at,
        "sla_due_at": g.sla_due_at,
        "milestones": [
            {
                "status": h.new_status,
                "timestamp": h.created_at,
            }
            for h in history
        ],
        "subtasks": [
            {
                "step_order": s.step_order,
                "department_name": s.department.name if s.department else "",
                "status": s.status,
                "is_conditional": s.is_conditional,
                "is_primary": s.is_primary,
                "condition_answer": s.condition_answer,
            }
            for s in subtasks
        ],
        "privacy_notice": "Zero PII displayed: names, emails, phones, exact addresses, and free-text descriptions are redacted.",
    }


@router.get("/announcements")
def public_announcements(db: Session = Depends(get_db)):
    from ..models import Announcement

    rows = db.query(Announcement).order_by(Announcement.created_at.desc()).limit(10).all()
    return [
        {
            "id": a.id,
            "title": a.title,
            "message": a.message,
            "announcement_type": a.announcement_type,
            "target_state": a.target_state,
            "target_district": a.target_district,
            "created_at": a.created_at,
        }
        for a in rows
    ]


@router.get("/transparency")
def public_transparency(db: Session = Depends(get_db)):
    """Strictly anonymized aggregate metrics & ward-level coordinates."""
    rows = db.query(Grievance).filter(Grievance.status != "SPAM_FLAGGED").all()
    depts = {d.id: d.name for d in db.query(Department).all()}

    total = len(rows)
    resolved = sum(1 for r in rows if r.status == "RESOLVED")
    escalated = sum(1 for r in rows if r.status == "ESCALATED")
    multi = sum(1 for r in rows if r.is_multi_dept)

    res_hours: list[float] = []
    dept_stats: dict[str, dict[str, int]] = defaultdict(lambda: {"total": 0, "resolved": 0, "pending": 0})
    district_stats: dict[str, int] = defaultdict(int)
    monthly_stats: dict[str, dict[str, int]] = defaultdict(lambda: {"submitted": 0, "resolved": 0})
    ward_clusters: dict[tuple[str, str, str], dict] = {}

    for r in rows:
        dname = depts.get(r.primary_department_id, r.category)
        dept_stats[dname]["total"] += 1
        if r.status == "RESOLVED":
            dept_stats[dname]["resolved"] += 1
            if r.resolved_at and r.created_at:
                ca = r.created_at if r.created_at.tzinfo else r.created_at.replace(tzinfo=timezone.utc)
                ra = r.resolved_at if r.resolved_at.tzinfo else r.resolved_at.replace(tzinfo=timezone.utc)
                res_hours.append(max(1.0, (ra - ca).total_seconds() / 3600.0))
        else:
            dept_stats[dname]["pending"] += 1

        district_stats[r.district] += 1
        mk = (r.created_at or datetime.now(timezone.utc)).strftime("%Y-%m")
        monthly_stats[mk]["submitted"] += 1
        if r.status == "RESOLVED":
            monthly_stats[mk]["resolved"] += 1

        if r.latitude is not None and r.longitude is not None:
            # Round coordinates to ~1km grid for strict privacy aggregation
            rlat = round(r.latitude, 2)
            rlng = round(r.longitude, 2)
            key = (r.state, r.district, f"{rlat},{rlng}")
            if key not in ward_clusters:
                ward_clusters[key] = {
                    "state": r.state,
                    "district": r.district,
                    "lat": rlat,
                    "lng": rlng,
                    "count": 0,
                    "resolved": 0,
                }
            ward_clusters[key]["count"] += 1
            if r.status == "RESOLVED":
                ward_clusters[key]["resolved"] += 1

    dept_list = [
        {
            "department": k,
            "total": v["total"],
            "resolved": v["resolved"],
            "pending": v["pending"],
            "resolution_rate": round((v["resolved"] / v["total"]) * 100, 1) if v["total"] else 0.0,
        }
        for k, v in sorted(dept_stats.items(), key=lambda x: -x[1]["total"])
    ]

    return {
        "data_label": "Synthetic Demo Data (Anonymized)",
        "kpis": {
            "total": total,
            "resolved": resolved,
            "resolution_rate_pct": round((resolved / total) * 100, 1) if total else 0.0,
            "avg_resolution_hours": round(sum(res_hours) / len(res_hours), 1) if res_hours else 0.0,
            "escalated": escalated,
            "multi_dept_cases": multi,
        },
        "by_department": dept_list,
        "by_district": [{"district": k, "count": v} for k, v in sorted(district_stats.items(), key=lambda x: -x[1])],
        "monthly_trend": [{"month": k, **v} for k, v in sorted(monthly_stats.items())],
        "hotspots": list(ward_clusters.values()),
    }
