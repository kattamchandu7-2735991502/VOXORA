from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..models import Department, Feedback, Grievance, SLAPolicy, User

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def _scoped_grievances(db: Session, user: User, state: Optional[str] = None, dept_id: Optional[int] = None) -> list[Grievance]:
    q = db.query(Grievance)
    if user.role == "dept_admin":
        q = q.filter(Grievance.primary_department_id == user.department_id)
    elif user.role == "officer":
        q = q.filter(Grievance.assigned_officer_id == user.id)
    elif user.role == "citizen":
        raise HTTPException(status_code=403, detail="Government portal access required.")
    if state:
        q = q.filter(Grievance.state == state)
    if dept_id and user.role == "super_admin":
        q = q.filter(Grievance.primary_department_id == dept_id)
    return q.all()


@router.get("/overview")
def analytics_overview(
    state: Optional[str] = None,
    department_id: Optional[int] = Query(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = _scoped_grievances(db, current_user, state, department_id)
    depts = {d.id: d.name for d in db.query(Department).all()}
    officers = {u.id: u.full_name for u in db.query(User).filter(User.role == "officer").all()}
    sla_map = {(s.department_id, s.priority): s.resolution_hours for s in db.query(SLAPolicy).all()}
    now = datetime.now(timezone.utc)

    total = len(rows)
    resolved = sum(1 for r in rows if r.status == "RESOLVED")
    pending = sum(1 for r in rows if r.status not in {"RESOLVED", "SPAM_FLAGGED"})
    escalated = sum(1 for r in rows if r.status == "ESCALATED")
    overdue = sum(
        1 for r in rows
        if r.status not in {"RESOLVED", "SPAM_FLAGGED"}
        and r.sla_due_at
        and ((r.sla_due_at if r.sla_due_at.tzinfo else r.sla_due_at.replace(tzinfo=timezone.utc)) < now)
    )

    by_dept: dict[str, dict] = defaultdict(lambda: {"total": 0, "resolved": 0, "pending": 0, "res_hours": [], "sla_hours": []})
    by_district: dict[str, int] = defaultdict(int)
    by_priority: dict[str, int] = defaultdict(int)
    by_month: dict[str, dict] = defaultdict(lambda: {"submitted": 0, "resolved": 0, "pending": 0})
    officer_perf: dict[str, dict] = defaultdict(lambda: {"assigned": 0, "resolved": 0, "active": 0})
    ratings: list[int] = []
    map_points: list[dict] = []

    for r in rows:
        dname = depts.get(r.primary_department_id, r.category)
        by_dept[dname]["total"] += 1
        by_dept[dname]["sla_hours"].append(sla_map.get((r.primary_department_id, r.priority), 72))
        by_district[r.district] += 1
        by_priority[r.priority] += 1

        mk = (r.created_at or now).strftime("%Y-%m")
        by_month[mk]["submitted"] += 1
        if r.status == "RESOLVED":
            by_dept[dname]["resolved"] += 1
            by_month[mk]["resolved"] += 1
            if r.resolved_at and r.created_at:
                ca = r.created_at if r.created_at.tzinfo else r.created_at.replace(tzinfo=timezone.utc)
                ra = r.resolved_at if r.resolved_at.tzinfo else r.resolved_at.replace(tzinfo=timezone.utc)
                by_dept[dname]["res_hours"].append(max(1.0, (ra - ca).total_seconds() / 3600.0))
        else:
            by_dept[dname]["pending"] += 1
            by_month[mk]["pending"] += 1

        if r.assigned_officer_id:
            oname = officers.get(r.assigned_officer_id, f"Officer #{r.assigned_officer_id}")
            officer_perf[oname]["assigned"] += 1
            if r.status == "RESOLVED":
                officer_perf[oname]["resolved"] += 1
            elif r.status != "SPAM_FLAGGED":
                officer_perf[oname]["active"] += 1

        if r.feedback:
            ratings.append(r.feedback.rating)

        if r.latitude is not None and r.longitude is not None:
            map_points.append({
                "id": r.id,
                "tracking_id": r.tracking_id,
                "title": r.title,
                "department": dname,
                "priority": r.priority,
                "status": r.status,
                "district": r.district,
                "lat": r.latitude,
                "lng": r.longitude,
                "is_multi_dept": r.is_multi_dept,
            })

    dept_series = [
        {
            "department": k,
            "total": v["total"],
            "resolved": v["resolved"],
            "pending": v["pending"],
            "avg_resolution_hours": round(sum(v["res_hours"]) / len(v["res_hours"]), 1) if v["res_hours"] else 0.0,
            "target_sla_hours": round(sum(v["sla_hours"]) / len(v["sla_hours"]), 1) if v["sla_hours"] else 72.0,
        }
        for k, v in sorted(by_dept.items(), key=lambda x: -x[1]["total"])
    ]

    # SQL-computed Governance Insights
    insights: list[dict] = []
    if dept_series:
        top_backlog = max(dept_series, key=lambda d: d["pending"])
        insights.append({
            "type": "backlog",
            "title": f"Highest open volume: {top_backlog['department']}",
            "detail": f"{top_backlog['pending']} open complaint(s) out of {top_backlog['total']} total.",
        })
        sla_breach_depts = [d for d in dept_series if d["avg_resolution_hours"] > d["target_sla_hours"]]
        if sla_breach_depts:
            worst = max(sla_breach_depts, key=lambda d: d["avg_resolution_hours"] - d["target_sla_hours"])
            insights.append({
                "type": "sla",
                "title": f"SLA turnaround gap in {worst['department']}",
                "detail": f"Avg resolution {worst['avg_resolution_hours']}h vs {worst['target_sla_hours']}h SLA target.",
            })
    if overdue > 0:
        insights.append({
            "type": "overdue",
            "title": f"{overdue} overdue case(s) past SLA",
            "detail": "Run the Escalation Sweep in Admin & Escalations to trigger Level 1–5 alerts.",
        })

    # Clearly badged simple moving-average Predictive Backlog Forecast
    monthly_sorted = [{"month": k, **v} for k, v in sorted(by_month.items())]
    recent_pending = [m["pending"] for m in monthly_sorted[-3:]] or [pending]
    avg_monthly_pending = sum(recent_pending) / max(1, len(recent_pending))
    forecasts = [
        {"horizon": "Next 30 Days", "projected_open": int(round(avg_monthly_pending * 1.06)), "method": "3-month moving average (heuristic)"},
        {"horizon": "Next 60 Days", "projected_open": int(round(avg_monthly_pending * 1.12)), "method": "Seasonal civic trend estimate (heuristic)"},
    ]

    return {
        "kpis": {
            "total": total,
            "resolved": resolved,
            "pending": pending,
            "escalated": escalated,
            "overdue": overdue,
            "resolution_rate_pct": round((resolved / total) * 100, 1) if total else 0.0,
            "avg_rating": round(sum(ratings) / len(ratings), 2) if ratings else 0.0,
        },
        "by_department": dept_series,
        "by_district": [{"district": k, "count": v} for k, v in sorted(by_district.items(), key=lambda x: -x[1])],
        "by_priority": [{"priority": k, "count": v} for k, v in by_priority.items()],
        "monthly_trend": monthly_sorted,
        "officer_performance": [
            {"officer": k, **v} for k, v in sorted(officer_perf.items(), key=lambda x: -x[1]["assigned"])
        ][:15],
        "map_points": map_points,
        "governance_insights": insights,
        "backlog_forecast": forecasts,
        "forecast_badge": "Heuristic Forecast (Synthetic Demo Data)",
    }


@router.get("/feedback-insights")
def feedback_insights(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Citizen feedback, satisfaction trends, reopened cases & repeated hotspot analysis."""
    rows = _scoped_grievances(db, current_user)
    rating_dist = {str(i): 0 for i in range(1, 6)}
    ratings: list[int] = []
    comments: list[dict] = []
    reopened_cases: list[dict] = []
    locality_repeats: dict[tuple[str, str], int] = defaultdict(int)
    cat_counts: dict[str, int] = defaultdict(int)

    for r in rows:
        cat_counts[r.category] += 1
        loc_key = (r.district, r.ward or "Unspecified")
        locality_repeats[loc_key] += 1
        if r.reopened_count > 0 or r.status == "REOPENED":
            reopened_cases.append({
                "id": r.id,
                "tracking_id": r.tracking_id,
                "title": r.title,
                "department": r.category,
                "reopened_count": r.reopened_count,
                "status": r.status,
            })
        if r.feedback:
            ratings.append(r.feedback.rating)
            rating_dist[str(r.feedback.rating)] += 1
            if r.feedback.comment:
                comments.append({
                    "tracking_id": r.tracking_id,
                    "category": r.category,
                    "rating": r.feedback.rating,
                    "comment": r.feedback.comment,
                })

    top_localities = [
        {"district": d, "ward": w, "count": c}
        for (d, w), c in sorted(locality_repeats.items(), key=lambda x: -x[1])[:8]
    ]
    top_categories = [
        {"category": k, "count": v}
        for k, v in sorted(cat_counts.items(), key=lambda x: -x[1])[:8]
    ]

    return {
        "total_feedback": len(ratings),
        "avg_rating": round(sum(ratings) / len(ratings), 2) if ratings else 0.0,
        "rating_distribution": [{"stars": f"{k}★", "count": v} for k, v in rating_dist.items()],
        "reopened_count": len(reopened_cases),
        "reopened_cases": reopened_cases[:15],
        "recent_comments": comments[:12],
        "top_repeated_localities": top_localities,
        "top_categories": top_categories,
        "analysis_badge": "DB-Computed Metrics · Synthetic Demo Data",
    }


@router.get("/demographics")
def demographic_insights(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Strictly aggregated non-PII citizen participation & language insights."""
    if current_user.role not in {"super_admin", "dept_admin", "officer"}:
        raise HTTPException(status_code=403, detail="Government portal access required.")

    citizens = db.query(User).filter(User.role == "citizen").all()
    grievances = _scoped_grievances(db, current_user)
    lang_counts: dict[str, int] = defaultdict(int)
    method_counts = {"text_only": 0, "voice_used": 0, "media_attached": 0}
    state_counts: dict[str, int] = defaultdict(int)

    for g in grievances:
        lang_counts[g.original_language or "en"] += 1
        state_counts[g.state or "Unknown"] += 1
        if g.voice_transcript:
            method_counts["voice_used"] += 1
        elif g.attachments:
            method_counts["media_attached"] += 1
        else:
            method_counts["text_only"] += 1

    return {
        "registered_citizens": len(citizens),
        "active_citizens": sum(1 for c in citizens if c.is_active),
        "inactive_citizens": sum(1 for c in citizens if not c.is_active),
        "language_breakdown": [{"language": k.upper(), "count": v} for k, v in sorted(lang_counts.items(), key=lambda x: -x[1])],
        "submission_methods": [
            {"method": "Text", "count": method_counts["text_only"]},
            {"method": "Voice", "count": method_counts["voice_used"]},
            {"method": "Photos/PDF", "count": method_counts["media_attached"]},
        ],
        "state_distribution": [{"state": k, "count": v} for k, v in sorted(state_counts.items(), key=lambda x: -x[1])],
        "privacy_notice": "Strictly aggregated statistics — zero names, emails, phones, or passwords included.",
    }


@router.get("/export-csv")
def export_csv(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from ..services import log_audit

    rows = _scoped_grievances(db, current_user)
    log_audit(db, current_user, "REPORT_EXPORTED", "analytics", "csv", {"rows": len(rows)})
    db.commit()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Tracking ID", "Title", "Category", "Priority", "Status", "State", "District", "Ward", "Multi-Dept", "Created At", "SLA Due At"])
    for r in rows:
        writer.writerow([
            r.tracking_id,
            r.title,
            r.category,
            r.priority,
            r.status,
            r.state,
            r.district,
            r.ward,
            "Yes" if r.is_multi_dept else "No",
            r.created_at.isoformat() if r.created_at else "",
            r.sla_due_at.isoformat() if r.sla_due_at else "",
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="voxora_grievances_report.csv"'},
    )
