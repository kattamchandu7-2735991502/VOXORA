from datetime import datetime, timedelta, timezone
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.priority_accuracy import compute_priority_accuracy


def score(title: str, description: str = "", **kwargs):
    return compute_priority_accuracy(title=title, description=description, **kwargs)


def test_clear_life_safety_emergency_is_p0():
    result = score(
        "Fallen electric pole",
        "Live wire sparking near school gate; electrocution risk",
        category="Electricity",
    )
    assert result["priority_level"] == "P0"
    assert result["priority_score"] >= 86
    assert result["emergency_flag"] is True


def test_negated_hazard_does_not_trigger_emergency_override():
    result = score(
        "Road inspection",
        "There is no live wire near the school gate and no electrocution risk.",
    )
    assert result["emergency_flag"] is False
    assert result["priority_level"] != "P0"


def test_word_boundaries_prevent_substring_false_positive():
    result = score("Firefly festival notice", "Information about the firefly event.")
    assert result["emergency_flag"] is False


def test_vague_broad_area_does_not_invent_affected_population():
    result = score("Main road water leak", "Leak reported along the main road.")
    assert result["estimated_people_affected"] == 0
    assert "headcount not supplied" in result["impact_estimate_basis"]


def test_explicit_population_count_is_retained_as_unverified_report():
    result = score("Water outage", "About 120 residents have no drinking water.")
    assert result["estimated_people_affected"] == 120
    assert "not independently verified" in result["estimated_impact"]


def test_image_count_does_not_increase_severity():
    without_image = score("Streetlight issue", "Streetlight is not working.")
    with_image = score("Streetlight issue", "Streetlight is not working.", image_count=2)
    assert with_image["factors"]["severity"]["score"] == without_image["factors"]["severity"]["score"]


def test_actual_sla_overdue_increases_duration_factor():
    now = datetime.now(timezone.utc)
    fresh = score("Water supply", "Low water pressure.", created_at=now)
    overdue = score(
        "Water supply",
        "Low water pressure.",
        created_at=now - timedelta(days=3),
        sla_due_at=now - timedelta(hours=1),
    )
    assert overdue["factors"]["duration"]["score"] > fresh["factors"]["duration"]["score"]


def test_sparse_complaint_requires_human_review():
    result = score("Issue", "Problem here")
    assert result["needs_human_review"] is True


def test_multi_department_flag_does_not_artificially_raise_severity():
    single = score("Road issue", "Road is damaged.")
    multi = score("Road issue", "Road is damaged.", is_multi_dept=True)
    assert multi["factors"]["severity"]["score"] == single["factors"]["severity"]["score"]
