"""Safer, deterministic priority scoring for VOXORA civic complaints.

The score is decision support, not an automatic administrative decision.
Emergency indicators are conservative phrase matches with basic negation handling.
Unquantified community impact is not converted into invented resident counts.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone
from typing import Any, Optional

LEVEL_TO_LEGACY = {"P0": "CRITICAL", "P1": "HIGH", "P2": "MEDIUM", "P3": "LOW"}
LEVEL_LABELS = {
    "P0": "P0 – Critical",
    "P1": "P1 – High",
    "P2": "P2 – Medium",
    "P3": "P3 – Low",
}

EMERGENCY_TERMS = (
    "live wire", "exposed wire", "electrocution", "electrocuted",
    "fallen electric pole", "fallen pole", "transformer blast",
    "transformer exploded", "gas leak", "gas cylinder blast",
    "building collapse", "wall collapse", "bridge collapse", "road caved",
    "sinkhole", "major accident", "fatal accident", "unconscious",
    "severe flood", "flash flood", "chemical spill", "fire broke out",
    "building on fire", "house on fire", "fire spreading", "smoke and flames",
    "flames", "person injured", "people injured", "multiple people injured",
    "తక్షణ ప్రమాదం", "కరెంట్ షాక్", "విద్యుత్ తీగ", "आग लग गई",
    "बिजली का तार", "बिजली का झटका", "इमारत गिर गई",
)
SAFETY_TERMS = (
    "accident", "danger", "hazard", "unsafe", "open manhole", "open drain",
    "deep pothole", "broken slab", "dark street", "no streetlight", "crime",
    "theft", "assault", "traffic signal", "school gate", "school bus",
    "hospital road", "slip", "skid", "fall", "leakage", "flooding",
    "sparking", "burst main", "sewage overflow",
)
HIGH_SEVERITY_TERMS = (
    "burst", "broken", "collapsed", "blocked", "stopped", "outage",
    "blackout", "no water", "no electricity", "power cut", "power failure",
    "complete failure", "severe", "major", "urgent", "critical", "massive",
    "overflow", "choked", "bribe", "corruption", "extortion",
)
MEDIUM_SEVERITY_TERMS = (
    "delay", "pending", "irregular", "low pressure", "damaged", "crack",
    "flickering", "missing", "pothole", "garbage", "uncollected",
    "not working", "faulty", "issue",
)
HEALTH_ENV_TERMS = (
    "contaminated", "dirty water", "muddy water", "foul smell", "sewage",
    "stagnant", "mosquito", "dengue", "malaria", "fever", "medicine",
    "clinic", "hospital", "phc", "waste", "garbage", "trash", "plastic",
    "smoke", "pollution", "toxin", "drainage", "toilet", "sanitation",
    "hygiene", "sludge", "breeding",
)
BROAD_SCOPE_TERMS = (
    "entire village", "whole village", "whole colony", "entire colony",
    "all residents", "all houses", "multiple streets", "several streets",
    "main road", "highway", "junction", "market", "school", "college",
    "hospital", "community", "locality", "ward",
)
NEGATIONS = {"no", "not", "without", "never", "neither", "nor", "resolved", "fixed", "removed", "cleared"}
FIRE_CONTEXT_EXCLUSIONS = {"extinguisher", "station", "safety", "prevention", "drill"}


def _normalise(text: str) -> str:
    return unicodedata.normalize("NFKC", text or "").casefold()


def _phrase_matches(text: str, phrase: str) -> list[re.Match[str]]:
    # Word boundaries prevent substring accidents such as "fire" inside another word.
    pattern = re.escape(phrase)
    if phrase.isascii() and re.search(r"[a-z0-9]", phrase):
        pattern = rf"(?<!\w){pattern}(?!\w)"
    return list(re.finditer(pattern, text, flags=re.IGNORECASE))


def _is_negated(text: str, start: int) -> bool:
    prefix = text[max(0, start - 90):start]
    clause = re.split(r"[.!?;\n]", prefix)[-1]
    tokens = re.findall(r"[\w]+", clause, flags=re.UNICODE)
    return any(token in NEGATIONS for token in tokens[-4:])


def _matched_terms(text: str, terms: tuple[str, ...], *, ignore_negated: bool = False) -> list[str]:
    found: list[str] = []
    for term in terms:
        for match in _phrase_matches(text, term):
            if ignore_negated and _is_negated(text, match.start()):
                continue
            if term == "fire":
                after = text[match.end():].strip().split()
                if after and after[0].strip(".,:;") in FIRE_CONTEXT_EXCLUSIONS:
                    continue
            found.append(term)
            break
    return found


def _utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _impact_estimate(text: str) -> tuple[int, float, str]:
    """Use citizen-supplied counts only; otherwise score stated scope without inventing a headcount."""
    counts = [
        int(value)
        for value in re.findall(
            r"(?<!\d)(\d{1,6})\s*(?:people|persons|citizens|residents|students|commuters)\b",
            text,
            flags=re.IGNORECASE,
        )
    ]
    if counts:
        count = max(counts)
        if count >= 500:
            return count, 100.0, "citizen-reported count"
        if count >= 200:
            return count, 84.0, "citizen-reported count"
        if count >= 100:
            return count, 68.0, "citizen-reported count"
        if count >= 40:
            return count, 50.0, "citizen-reported count"
        if count >= 15:
            return count, 32.0, "citizen-reported count"
        return count, 18.0, "citizen-reported count"

    if any(term in text for term in BROAD_SCOPE_TERMS):
        return 0, 55.0, "broad area mentioned; headcount not supplied"
    if any(term in text for term in ("several families", "multiple families", "many residents", "many people")):
        return 0, 40.0, "multiple people mentioned; headcount not supplied"
    return 0, 18.0, "impact count not supplied"


def compute_priority_accuracy(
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
    """Return an explainable P0-P3 score. A human remains responsible for final action."""
    raw_text = " ".join(part for part in (title, description, voice_transcript) if part).strip()
    text = _normalise(raw_text)
    category_norm = _normalise(category)
    word_count = len(re.findall(r"\w+", text, flags=re.UNICODE))

    emergency_hits = _matched_terms(text, EMERGENCY_TERMS, ignore_negated=True)
    safety_hits = _matched_terms(text, SAFETY_TERMS, ignore_negated=True)
    high_hits = _matched_terms(text, HIGH_SEVERITY_TERMS, ignore_negated=True)
    medium_hits = _matched_terms(text, MEDIUM_SEVERITY_TERMS, ignore_negated=True)
    health_hits = _matched_terms(text, HEALTH_ENV_TERMS, ignore_negated=True)
    broad_scope = any(term in text for term in BROAD_SCOPE_TERMS)

    # 1. Severity (25%). Repeated synonyms do not inflate the factor.
    if len(high_hits) >= 2:
        severity = 88.0
    elif len(high_hits) == 1:
        severity = 68.0
    elif len(medium_hits) >= 2:
        severity = 54.0
    elif len(medium_hits) == 1:
        severity = 40.0
    else:
        severity = 32.0

    # 2. Public safety (25%).
    if emergency_hits:
        safety = 96.0
    elif len(safety_hits) >= 2:
        safety = 80.0
    elif len(safety_hits) == 1:
        safety = 60.0
    elif category_norm in {"public safety", "electricity"} and high_hits:
        safety = 65.0
    else:
        safety = 18.0

    # 3. People affected (20%). Do not convert vague place names into fake counts.
    estimated_people, people_score, impact_basis = _impact_estimate(text)
    if existing_reports_in_area >= 3:
        people_score = max(people_score, 55.0)
        impact_basis += "; corroborated by related reports"

    # 4. Health/environment (15%).
    if len(health_hits) >= 2 or category_norm == "healthcare":
        health_env = 86.0
    elif len(health_hits) == 1:
        health_env = 62.0
    elif category_norm in {"sanitation", "water supply"}:
        health_env = 42.0
    else:
        health_env = 15.0

    # 5. Actual elapsed time and SLA (10%). Ignore unverified durations typed by a citizen.
    now = datetime.now(timezone.utc)
    created = _utc(created_at) or now
    age_hours = max(0.0, (now - created).total_seconds() / 3600.0)
    due = _utc(sla_due_at)
    if status.upper() == "RESOLVED":
        duration = 10.0
    elif due and due < now:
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

    # 6. Emergency conditions (5%) plus a non-negotiable life-safety override.
    emergency_flag = bool(emergency_hits)
    emergency_score = 100.0 if emergency_flag else (
        55.0 if len(safety_hits) >= 2 and high_hits else 0.0
    )
    weighted = (
        severity * 0.25
        + safety * 0.25
        + people_score * 0.20
        + health_env * 0.15
        + duration * 0.10
        + emergency_score * 0.05
    )

    if emergency_flag:
        score, level = round(max(86.0, weighted), 1), "P0"
    else:
        score = round(min(100.0, max(0.0, weighted)), 1)
        level = "P0" if score >= 80 else "P1" if score >= 60 else "P2" if score >= 35 else "P3"

    # Images alone are not evidence of severity unless a validated vision result is supplied.
    needs_review = word_count < 5 and not emergency_flag
    reasons: list[str] = []
    if emergency_flag:
        reasons.append("Emergency indicator detected: " + ", ".join(emergency_hits[:2]))
    if safety >= 60:
        reasons.append("Public safety risk indicators detected")
    if health_env >= 60:
        reasons.append("Health or environmental hazard indicators detected")
    if broad_scope:
        reasons.append("A broad public area is mentioned; actual affected population is unverified")
    if estimated_people:
        reasons.append(f"Citizen-reported affected population: {estimated_people}")
    if duration >= 65 and status.upper() != "RESOLVED":
        reasons.append("Actual elapsed time or SLA indicates delay")
    if is_multi_dept:
        reasons.append("Multiple departments may need to coordinate; this alone does not increase severity")
    if needs_review:
        reasons.append("Insufficient text detail; human review required")
    if not reasons:
        reasons.append("No high-confidence emergency indicator detected")

    recommended_action = {
        "P0": "Treat as a potential emergency: alert the responsible response team and have an authorised officer verify immediately.",
        "P1": "Prioritise prompt field assessment and begin departmental action within the applicable SLA.",
        "P2": "Schedule inspection and departmental action within the standard SLA window.",
        "P3": "Queue for routine resolution and provide the citizen with an expected timeline.",
    }[level]
    if is_multi_dept:
        recommended_action = "Coordinate the relevant departments under the same complaint ID. " + recommended_action

    estimated_impact = (
        f"Citizen-reported impact: {estimated_people} people (not independently verified)"
        if estimated_people
        else impact_basis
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
        "safety_risks": list(dict.fromkeys(emergency_hits + safety_hits))[:6],
        "health_risks": list(dict.fromkeys(health_hits))[:5],
        "estimated_people_affected": estimated_people,
        "estimated_impact": estimated_impact,
        "impact_estimate_basis": impact_basis,
        "explanation": " · ".join(reasons),
        "recommended_action": recommended_action,
        "suggested_department": category or "Other Government Services",
        "needs_human_review": needs_review,
        "fairness_note": "Priority uses issue impact, safety and actual service delay—not citizen identity, caste, religion, gender, economic status, or perceived prestige of a locality. Human review remains available.",
    }
