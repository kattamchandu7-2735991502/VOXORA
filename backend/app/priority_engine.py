"""Voxora AI Priority Intelligence — transparent 6-factor weighted scoring engine.

Weights:
  - Severity:                  25%
  - Public Safety Risk:        25%
  - People Affected:           20%
  - Health / Environmental:    15%
  - Unresolved Duration / SLA: 10%
  - Emergency Conditions:       5%  (+ override rule so real emergencies are NEVER downgraded)

Ethics & Fairness Guardrails:
  - NEVER inspects citizen name, email, phone, gender, caste, religion, political affiliation, or economic status.
  - NEVER lowers priority based on locality/ward.
  - Flags incomplete/uncertain complaints for human review (`needs_human_review = True`).
  - Never auto-resolves complaints.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from .models import Grievance, PriorityHistory, User

LEVEL_TO_LEGACY = {"P0": "CRITICAL", "P1": "HIGH", "P2": "MEDIUM", "P3": "LOW"}
LEGACY_TO_LEVEL = {"CRITICAL": "P0", "HIGH": "P1", "MEDIUM": "P2", "LOW": "P3"}
LEVEL_ORDER = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}

LEVEL_LABELS = {
    "P0": "P0 – Critical",
    "P1": "P1 – High",
    "P2": "P2 – Medium",
    "P3": "P3 – Low",
}

EMERGENCY_TERMS = (
    "live wire", "exposed wire", "electrocution", "electrocuted", "fallen electric pole",
    "fallen pole", "transformer blast", "sparking", "short circuit", "fire", "gas leak",
    "building collapse", "wall collapse", "bridge collapse", "road caved", "sinkhole",
    "major accident", "fatal", "injured", "ambulance", "unconscious", "poison",
    "severe flood", "flash flood", "epidemic", "cholera", "burst main", "chemical spill",
    "తక్షణ", "ప్రమాదం", "కరెంట్ షాక్", "ఆపద", "आग", "बिजली का तार", "दुर्घटना",
)

SAFETY_TERMS = (
    "accident", "danger", "hazard", "unsafe", "open manhole", "open drain", "deep pothole",
    "broken slab", "dark street", "no streetlight", "crime", "theft", "assault", "traffic signal",
    "school gate", "school bus", "hospital road", "slip", "skid", "fall", "leakage", "flooding",
)

HIGH_SEVERITY_TERMS = (
    "burst", "broken", "collapsed", "blocked", "stopped", "outage", "blackout", "no water",
    "no electricity", "power cut", "power failure", "complete", "severe", "major", "urgent",
    "critical", "massive", "overflow", "choked", "bribe", "corruption", "extortion",
)

MEDIUM_SEVERITY_TERMS = (
    "delay", "pending", "irregular", "low pressure", "damaged", "crack", "flickering",
    "missing", "pothole", "garbage", "uncollected", "not working", "faulty", "issue",
)

HEALTH_ENV_TERMS = (
    "contaminated", "dirty water", "muddy water", "foul smell", "sewage", "stagnant",
    "mosquito", "dengue", "malaria", "fever", "medicine", "clinic", "hospital", "phc",
    "waste", "garbage", "trash", "plastic", "smoke", "pollution", "toxin", "drainage",
    "toilet", "sanitation", "hygiene", "sludge", "breeding",
)

WIDE_IMPACT_TERMS = (
    "entire", "whole colony", "all houses", "all residents", "hundreds", "thousands",
    "village", "ward", "locality", "community", "colony", "apartments", "main road",
    "highway", "junction", "bus stop", "market", "school", "college", "hospital",
    "multiple", "several families", "everyone", "public", "50", "100", "200", "500",
)

LOW_ONLY_TERMS = (
    "certificate", "typo", "spelling", "name correction", "schedule", "timing",
    "notice board", "signage", "bench", "park", "suggestion", "inquiry", "receipt",
    "status update", "information",
)


def _utc(dt: Optional[datetime]) -> Optional[datetime]:
    if not dt:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _estimate_people_affected(low: str, category: str, is_multi_dept: bool) -> tuple[int, float]:
    """Return (estimated_count, 0..100 factor score) strictly from issue description & scope."""
    explicit_nums = [int(n) for n in re.findall(r"\b(\d{2,4})\s*(?:people|citizens|families|houses|residents|students|commuters)\b", low)]
    if explicit_nums:
        count = max(explicit_nums)
    elif any(k in low for k in ("thousands", "entire village", "whole town", "highway")):
        count = 1000
    elif any(k in low for k in ("hundreds", "whole colony", "entire colony", "main road", "junction", "market", "school", "hospital")):
        count = 250
    elif any(k in low for k in WIDE_IMPACT_TERMS):
        count = 120
    elif category in {"Water Supply", "Electricity", "Sanitation", "Roads and Infrastructure", "Transportation", "Public Safety"}:
        count = 60 if is_multi_dept else 35
    else:
        count = 10

    if is_multi_dept:
        count = max(count, 100)

    if count >= 500:
        score = 100.0
    elif count >= 200:
        score = 84.0
    elif count >= 100:
        score = 68.0
    elif count >= 40:
        score = 50.0
    elif count >= 15:
        score = 32.0
    else:
        score = 18.0
    return count, score


def compute_priority_intelligence(
    title: str,
    description: str,
    category: str = "",
    voice_transcript: str = "",
    image_count: int = 0,
    is_multi_dept: bool = False,
    created_at: Optional[datetime] = None,
    sla_due_at: Optional[datetime] = None,
    status: str = "SUBMITTED",
    existing_reports_in_area: int = 1,
) -> dict[str, Any]:
    """Calculate transparent 0..100 priority score, P0-P3 level, factors & explanation."""
    now = datetime.now(timezone.utc)
    raw_text = " ".join(p for p in [title, description, voice_transcript] if p).strip()
    low = raw_text.lower()
    word_count = len(raw_text.split())

    # 1. Severity (25%)
    sev_hits_high = sum(1 for t in HIGH_SEVERITY_TERMS if t in low)
    sev_hits_med = sum(1 for t in MEDIUM_SEVERITY_TERMS if t in low)
    if sev_hits_high >= 2 or (sev_hits_high >= 1 and is_multi_dept):
        severity = 90.0
    elif sev_hits_high == 1:
        severity = 72.0
    elif sev_hits_med >= 2:
        severity = 55.0
    elif sev_hits_med == 1:
        severity = 40.0
    elif any(t in low for t in LOW_ONLY_TERMS):
        severity = 16.0
    else:
        severity = 32.0
    if image_count > 0:
        severity = min(100.0, severity + 5.0)

    # 2. Public Safety Risk (25%)
    safety_risks: list[str] = [t for t in SAFETY_TERMS if t in low]
    emergency_hits: list[str] = [t for t in EMERGENCY_TERMS if t in low]
    if emergency_hits:
        safety = 96.0
    elif len(safety_risks) >= 2:
        safety = 82.0
    elif len(safety_risks) == 1:
        safety = 62.0
    elif category in {"Public Safety", "Electricity"} and sev_hits_high:
        safety = 68.0
    else:
        safety = 18.0

    # 3. People Affected (20%)
    est_people, people_score = _estimate_people_affected(low, category, is_multi_dept)
    if existing_reports_in_area >= 3:
        est_people = max(est_people, existing_reports_in_area * 25)
        people_score = min(100.0, people_score + 16.0)

    # 4. Health & Environmental Impact (15%)
    health_hits = [t for t in HEALTH_ENV_TERMS if t in low]
    if len(health_hits) >= 2 or category == "Healthcare":
        health_env = 88.0
    elif len(health_hits) == 1:
        health_env = 64.0
    elif category in {"Sanitation", "Water Supply"}:
        health_env = 46.0
    else:
        health_env = 15.0

    # 5. Unresolved Duration / SLA pressure (10%)
    created_utc = _utc(created_at) or now
    age_hours = max(0.0, (now - created_utc).total_seconds() / 3600.0)
    due_utc = _utc(sla_due_at)
    if status == "RESOLVED":
        duration = 10.0
    elif due_utc and due_utc < now:
        duration = 95.0
    elif age_hours >= 72:
        duration = 82.0
    elif age_hours >= 48:
        duration = 66.0
    elif age_hours >= 24:
        duration = 48.0
    elif age_hours >= 6:
        duration = 30.0
    else:
        duration = 18.0

    # Check duration clues written by citizen (e.g. "for 5 days", "since last week")
    day_matches = [int(d) for d in re.findall(r"\b(\d{1,2})\s*days?\b", low)]
    if day_matches and status != "RESOLVED":
        max_days = max(day_matches)
        if max_days >= 5:
            duration = max(duration, 85.0)
        elif max_days >= 3:
            duration = max(duration, 65.0)
        elif max_days >= 2:
            duration = max(duration, 45.0)
    if ("since last week" in low or "one week" in low) and status != "RESOLVED":
        duration = max(duration, 82.0)

    # 6. Emergency Conditions (5%) + Override Rule
    emergency_flag = bool(emergency_hits)
    emergency_score = 100.0 if emergency_flag else (55.0 if len(safety_risks) >= 2 and sev_hits_high >= 1 else 0.0)

    weighted = (
        severity * 0.25
        + safety * 0.25
        + people_score * 0.20
        + health_env * 0.15
        + duration * 0.10
        + emergency_score * 0.05
    )

    # Emergency Override: NEVER downgrade a real life-safety emergency by averaging
    if emergency_flag:
        score = round(max(86.0, weighted), 1)
        level = "P0"
    else:
        score = round(min(100.0, max(0.0, weighted)), 1)
        if score >= 80.0:
            level = "P0"
        elif score >= 60.0:
            level = "P1"
        elif score >= 35.0:
            level = "P2"
        else:
            level = "P3"

    # Flag uncertain / sparse complaints for human review
    needs_review = word_count < 5 and image_count == 0 and not emergency_flag

    # Build plain-language explanation
    reasons: list[str] = []
    if emergency_flag:
        reasons.append(f"Emergency override triggered ({', '.join(emergency_hits[:2])})")
    if safety >= 60:
        reasons.append("Significant public safety risk detected")
    if health_env >= 60:
        reasons.append("Health or environmental hazard present")
    if is_multi_dept:
        reasons.append("Compound issue affecting multiple departments")
    if est_people >= 100:
        reasons.append(f"Estimated {est_people}+ people impacted")
    if duration >= 65 and status != "RESOLVED":
        reasons.append("Extended unresolved duration / SLA pressure")
    if not reasons:
        reasons.append("Standard civic service request with no immediate safety hazard")

    recommended_action = {
        "P0": "Dispatch emergency response team immediately and verify scene safety before restoration.",
        "P1": "Assign field officer today, acknowledge citizen, and begin repair within 6–12 hours.",
        "P2": "Schedule inspection and departmental action within standard SLA window.",
        "P3": "Queue for routine resolution and send expected completion timeline to citizen.",
    }[level]

    if is_multi_dept and level in {"P0", "P1"}:
        recommended_action = "Coordinate all linked departments immediately under the same Complaint ID. " + recommended_action

    estimated_impact = (
        f"High community disruption (~{est_people}+ residents affected)"
        if est_people >= 100
        else f"Localized impact (~{est_people} residents in area)"
    )

    factors = {
        "severity": {"score": round(severity, 1), "weight": 25},
        "public_safety": {"score": round(safety, 1), "weight": 25},
        "people_affected": {"score": round(people_score, 1), "weight": 20},
        "health_env": {"score": round(health_env, 1), "weight": 15},
        "duration": {"score": round(duration, 1), "weight": 10},
        "emergency": {"score": round(emergency_score, 1), "weight": 5},
    }

    return {
        "priority_level": level,
        "priority_label": LEVEL_LABELS[level],
        "legacy_priority": LEVEL_TO_LEGACY[level],
        "priority_score": score,
        "factors": factors,
        "emergency_flag": emergency_flag,
        "safety_risks": list(dict.fromkeys(emergency_hits + safety_risks))[:6],
        "health_risks": list(dict.fromkeys(health_hits))[:5],
        "estimated_people_affected": est_people,
        "estimated_impact": estimated_impact,
        "explanation": " · ".join(reasons),
        "recommended_action": recommended_action,
        "suggested_department": category or "Other Government Services",
        "needs_human_review": needs_review,
        "fairness_note": "Priority is calculated strictly from issue impact and safety — never from citizen identity, location prestige, caste, religion, gender, or economic status.",
    }


def evaluate_and_save_priority(
    db: Session,
    g: Grievance,
    change_type: str = "ai_initial",
    actor: Optional[User] = None,
    reason: str = "",
) -> dict[str, Any]:
    """Run AI priority scoring on a Grievance ORM row, update fields & record PriorityHistory."""
    old_level = g.priority_level or LEGACY_TO_LEVEL.get(g.priority, "P2")
    old_score = float(g.priority_score or 0.0)
    image_count = sum(1 for a in (g.attachments or []) if a.file_type in {"image", "video"})

    result = compute_priority_intelligence(
        title=g.title or "",
        description=g.description or "",
        category=g.category or (g.primary_department.name if g.primary_department else ""),
        voice_transcript=g.voice_transcript or "",
        image_count=image_count,
        is_multi_dept=bool(g.is_multi_dept),
        created_at=g.created_at,
        sla_due_at=g.sla_due_at,
        status=g.status,
    )

    g.priority_score = result["priority_score"]
    g.priority_level = result["priority_level"]
    g.priority = result["legacy_priority"]
    g.priority_factors_json = json.dumps(result["factors"])
    g.priority_explanation = result["explanation"]
    g.recommended_action = result["recommended_action"]
    g.estimated_people_affected = result["estimated_people_affected"]
    g.emergency_flag = result["emergency_flag"]
    g.priority_needs_review = result["needs_human_review"]
    g.priority_evaluated_at = datetime.now(timezone.utc)
    if change_type == "ai_initial":
        g.priority_overridden = False

    db.add(
        PriorityHistory(
            grievance_id=g.id,
            old_level=old_level if change_type != "ai_initial" else "",
            new_level=result["priority_level"],
            old_score=old_score if change_type != "ai_initial" else 0.0,
            new_score=result["priority_score"],
            change_type=change_type,
            reason=reason or result["explanation"],
            changed_by_id=actor.id if actor else None,
        )
    )
    return result


def backfill_missing_priorities(db: Session) -> int:
    """Idempotently compute Priority Intelligence for any existing grievances missing scores."""
    rows = db.query(Grievance).filter(Grievance.priority_evaluated_at.is_(None)).all()
    if not rows:
        return 0
    for g in rows:
        evaluate_and_save_priority(db, g, change_type="ai_initial")
    db.commit()
    return len(rows)


# Route all existing API and persistence callers through the accuracy-focused scorer.
# Keeping this public function name preserves the current router and database integration.
from .priority_accuracy import compute_priority_accuracy as compute_priority_intelligence
