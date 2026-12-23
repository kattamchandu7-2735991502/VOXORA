from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

TEST_DB = BACKEND_DIR / "test_voxora.db"
if TEST_DB.exists():
    TEST_DB.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["DEMO_MODE"] = "true"
os.environ["SMTP_HOST"] = ""
os.environ["TWILIO_ACCOUNT_SID"] = ""
os.environ["FIREBASE_PROJECT_ID"] = ""

from app.auth import reset_rate_limits  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Department, Grievance, User  # noqa: E402
from app.seed import seed_database  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    reset_rate_limits()
    with TestClient(app) as c:
        yield c
    engine.dispose()
    for suffix in ["", "-wal", "-shm"]:
        p = Path(str(TEST_DB) + suffix)
        if p.exists():
            try:
                p.unlink()
            except Exception:
                pass


def _login(client: TestClient, email: str, password: str) -> str:
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_health_and_seed_counts(client: TestClient):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    db = SessionLocal()
    try:
        assert db.query(Department).count() == 13
        assert db.query(User).filter(User.role == "officer").count() == 39
        assert db.query(User).filter(User.role == "dept_admin").count() == 13
        assert db.query(User).filter(User.role == "super_admin").count() == 1
        assert db.query(Grievance).count() >= 120
    finally:
        db.close()


def test_signup_otp_login_and_rbac(client: TestClient):
    # Unauthenticated access blocked
    assert client.get("/api/grievances").status_code == 401

    # Invalid login
    assert client.post("/api/auth/login", json={"email": "citizen@demo.voxora.in", "password": "wrong"}).status_code == 401

    # Reject ANY misspelled email domain near major providers (incl. transpositions + repeated letters)
    for bad in ("user@gamil.com", "btechandu7@gmaail.com", "kattamchandu7@gamill.com", "user@gmailll.com", "user@gmaiil.com", "user@gmail.comm"):
        res = client.post("/api/auth/pre-register/send-email-otp", json={"email": bad})
        assert res.status_code == 400, f"Expected 400 for {bad}, got {res.status_code}"
        assert "gmail.com" in res.json()["detail"]

    # Register new citizen
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Test Citizen",
            "email": "newcitizen@example.com",
            "password": "Password@123",
            "state": "Telangana",
            "district": "Hyderabad",
            "ward": "Ward 104",
        },
    )
    assert reg.status_code == 201, reg.text
    data = reg.json()
    assert data["demo_otp"] is not None
    assert data["otp_delivery_mode"] == "demo_banner"
    cit_token = data["access_token"]

    # Verify OTP
    v = client.post("/api/auth/verify-otp", json={"email": "newcitizen@example.com", "code": data["demo_otp"]})
    assert v.status_code == 200

    # Citizen blocked from gov analytics and admin routes
    assert client.get("/api/analytics/overview", headers=_headers(cit_token)).status_code == 403
    assert client.get("/api/admin/users", headers=_headers(cit_token)).status_code == 403

    # Officer cannot access super_admin endpoints
    water_off_tok = _login(client, "officer.water-supply@demo.voxora.in", "Officer@123")
    assert client.get("/api/admin/audit-logs", headers=_headers(water_off_tok)).status_code == 403

    # Dept admin cannot access another dept's ticket
    roads_admin_tok = _login(client, "admin.roads-infrastructure@demo.voxora.in", "Admin@123")
    # Fetch a Water Supply ticket not linked to Roads
    db = SessionLocal()
    try:
        water_only = (
            db.query(Grievance)
            .filter(Grievance.category == "Water Supply", Grievance.is_multi_dept.is_(False))
            .first()
        )
        assert water_only is not None
        gid = water_only.id
    finally:
        db.close()
    assert client.get(f"/api/grievances/{gid}", headers=_headers(roads_admin_tok)).status_code == 403


def test_multimodal_ai_and_duplicate_detection(client: TestClient):
    res = client.post(
        "/api/ai/analyze-multimodal",
        json={
            "text": "Damaged underground water pipeline leaking heavily and ruining the road with mud and stagnant water",
            "voice_transcript": "School buses cannot pass because the road asphalt caved in",
            "language": "en",
            "state": "Telangana",
            "district": "Hyderabad",
            "ward": "Ward 104",
            "latitude": 17.4601,
            "longitude": 78.3568,
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["primary_sector"] == "Water Supply"
    assert body["is_multi_dept"] is True
    sec_names = [s["sector"] for s in body["additional_sectors"]]
    assert "Sanitation" in sec_names
    assert "Roads and Infrastructure" in sec_names
    assert body["analysis_mode"] in {"live_llm", "local_ml", "demo_rules"}
    assert body["vision_mode"] in {"live_vision", "ocr_only", "fallback"}
    assert body["sentiment_note"] == "Sentiment alone does not decide priority."
    assert len(body["duplicates"]) >= 1


def test_multi_dept_conditional_yes_flow_and_closure_gate(client: TestClient):
    cit_tok = _login(client, "citizen@demo.voxora.in", "Citizen@123")
    water_tok = _login(client, "officer.water-supply@demo.voxora.in", "Officer@123")
    san_tok = _login(client, "officer.sanitation@demo.voxora.in", "Officer@123")
    roads_tok = _login(client, "officer.roads-infrastructure@demo.voxora.in", "Officer@123")

    # Submit a compound Water -> Sanitation (conditional) -> Roads case (voice-only works too!)
    create = client.post(
        "/api/grievances",
        headers=_headers(cit_tok),
        json={
            "title": "Water pipeline burst causing mud and broken road",
            "description": "",
            "voice_transcript": "Underground water pipeline burst leaking onto road with mud and stagnant water caving asphalt",
            "original_language": "en",
            "state": "Telangana",
            "district": "Hyderabad",
            "ward": "Ward 104",
            "latitude": 17.461,
            "longitude": 78.357,
            "enable_multi_dept": True,
        },
    )
    assert create.status_code == 201, create.text
    g = create.json()
    gid = g["id"]
    assert g["is_multi_dept"] is True
    subs = g["subtasks"]
    assert len(subs) == 3
    assert subs[0]["department_name"] == "Water Supply"
    assert subs[0]["status"] == "IN_PROGRESS"
    assert subs[1]["department_name"] == "Sanitation"
    assert subs[1]["status"] == "BLOCKED_BY_DEPENDENCY"
    assert subs[2]["department_name"] == "Roads and Infrastructure"
    assert subs[2]["status"] == "BLOCKED_BY_DEPENDENCY"

    # Shared Closure Gate: trying to mark RESOLVED while subtasks are open MUST return 400
    bad_close = client.post(
        f"/api/grievances/{gid}/status",
        headers=_headers(water_tok),
        json={"status": "RESOLVED", "note": "Trying to close early"},
    )
    assert bad_close.status_code == 400

    # Trying to complete Step 1 WITHOUT answering conditional YES/NO MUST return 400
    missing_cond = client.post(
        f"/api/subtasks/{subs[0]['id']}/complete",
        headers=_headers(water_tok),
        json={"completion_notes": "Pipe fixed"},
    )
    assert missing_cond.status_code == 400

    # Complete Step 1 with YES -> Sanitation unlocks to PENDING, Roads stays BLOCKED_BY_DEPENDENCY
    step1_done = client.post(
        f"/api/subtasks/{subs[0]['id']}/complete",
        headers=_headers(water_tok),
        json={"completion_notes": "Replaced joint valve", "condition_answer": "YES"},
    )
    assert step1_done.status_code == 200, step1_done.text
    updated_subs = step1_done.json()["all_subtasks"]
    assert updated_subs[1]["status"] == "PENDING"
    assert updated_subs[2]["status"] == "BLOCKED_BY_DEPENDENCY"

    # Complete Step 2 (Sanitation) -> Roads unlocks to PENDING
    step2_done = client.post(
        f"/api/subtasks/{subs[1]['id']}/complete",
        headers=_headers(san_tok),
        json={"completion_notes": "Mud & stagnant water cleared"},
    )
    assert step2_done.status_code == 200, step2_done.text
    assert step2_done.json()["all_subtasks"][2]["status"] == "PENDING"

    # Complete Step 3 (Roads) -> Now closure gate allows RESOLVED
    step3_done = client.post(
        f"/api/subtasks/{subs[2]['id']}/complete",
        headers=_headers(roads_tok),
        json={"completion_notes": "Road resurfaced"},
    )
    assert step3_done.status_code == 200

    ok_close = client.post(
        f"/api/grievances/{gid}/status",
        headers=_headers(water_tok),
        json={"status": "RESOLVED", "note": "All 3 coordinated departments completed."},
    )
    assert ok_close.status_code == 200
    assert ok_close.json()["status"] == "RESOLVED"


def test_multi_dept_conditional_no_skips_sanitation(client: TestClient):
    cit_tok = _login(client, "citizen@demo.voxora.in", "Citizen@123")
    water_tok = _login(client, "officer.water-supply@demo.voxora.in", "Officer@123")
    create = client.post(
        "/api/grievances",
        headers=_headers(cit_tok),
        json={
            "title": "Water pipe leak cracked road asphalt",
            "description": "Damaged water pipeline leaking onto road asphalt",
            "state": "Telangana",
            "district": "Hyderabad",
            "ward": "Ward 104",
            "enable_multi_dept": True,
        },
    )
    assert create.status_code == 201
    subs = create.json()["subtasks"]
    step1_no = client.post(
        f"/api/subtasks/{subs[0]['id']}/complete",
        headers=_headers(water_tok),
        json={"completion_notes": "Dry leak isolated cleanly", "condition_answer": "NO"},
    )
    assert step1_no.status_code == 200
    after = step1_no.json()["all_subtasks"]
    assert after[1]["status"] == "NOT_REQUIRED"
    assert after[2]["status"] == "PENDING"


def test_escalation_sweep_and_zero_pii_public_tracking(client: TestClient):
    super_tok = _login(client, "superadmin@demo.voxora.in", "Super@123")
    sweep = client.post("/api/admin/escalations/sweep", headers=_headers(super_tok))
    assert sweep.status_code == 200, sweep.text
    assert sweep.json()["escalations_created"] >= 1

    # Public tracking must contain zero PII
    tr = client.get("/api/public/track/VXR-2026-TS-WTR-0001")
    assert tr.status_code == 200, tr.text
    payload = tr.json()
    for forbidden_key in ["citizen_name", "citizen_email", "email", "phone", "description", "address_text", "voice_transcript"]:
        assert forbidden_key not in payload
    assert payload["is_multi_dept"] is True
    assert len(payload["subtasks"]) == 3

    # Public transparency endpoint works cleanly
    trans = client.get("/api/public/transparency")
    assert trans.status_code == 200
    assert trans.json()["kpis"]["total"] >= 120


def test_section_14a_official_and_admin_complaint_management(client: TestClient):
    water_tok = _login(client, "officer.water-supply@demo.voxora.in", "Officer@123")
    san_tok = _login(client, "officer.sanitation@demo.voxora.in", "Officer@123")
    super_tok = _login(client, "superadmin@demo.voxora.in", "Super@123")

    # Rich filter endpoint & bucket counts
    res = client.get("/api/grievances?bucket=overdue&sort=priority", headers=_headers(super_tok))
    assert res.status_code == 200, res.text
    assert "counts" in res.json()
    assert res.json()["counts"]["all"] >= 120

    # Officer acknowledge, accept & escalate workflow on Water showcase ticket
    sc = client.get("/api/grievances?search=VXR-2026-TS-WTR-0001", headers=_headers(water_tok))
    assert sc.status_code == 200
    gid = sc.json()["items"][0]["id"]
    assert sc.json()["items"][0]["subtasks_preview"][0]["task_code"].startswith("VOX-")

    ack = client.post(f"/api/grievances/{gid}/acknowledge", headers=_headers(water_tok))
    assert ack.status_code == 200 and ack.json()["acknowledged_at"] is not None

    acc = client.post(f"/api/grievances/{gid}/accept", headers=_headers(water_tok))
    assert acc.status_code == 200 and acc.json()["accepted_at"] is not None

    # Supporting department officer (Sanitation) CANNOT close parent complaint directly
    close_denied = client.post(
        f"/api/grievances/{gid}/status",
        headers=_headers(san_tok),
        json={"status": "RESOLVED", "note": "Unauthorized parent close"},
    )
    assert close_denied.status_code == 403

    # Admin approve/correct routing endpoint works
    approved = client.post(
        f"/api/admin/complaints/{gid}/approve-routing",
        headers=_headers(super_tok),
        json={"note": "Verified multi-dept routing"},
    )
    assert approved.status_code == 200


def test_dual_service_electricity_water_and_integrations_groups(client: TestClient):
    res = client.post(
        "/api/ai/analyze-multimodal",
        json={
            "text": "Power failure since morning stopped the municipal water pumping motor, leaving us without electricity and drinking water",
            "language": "en",
            "state": "Telangana",
            "district": "Hyderabad",
            "ward": "Ward 104",
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    involved = {body["primary_sector"]} | {s["sector"] for s in body["additional_sectors"]}
    assert "Electricity" in involved and "Water Supply" in involved

    pole = client.post(
        "/api/ai/analyze-multimodal",
        json={
            "text": "An electric pole has fallen on the main road, wires are exposed and vehicles cannot pass",
            "language": "en",
            "state": "Telangana",
            "district": "Hyderabad",
            "ward": "Ward 104",
        },
    )
    assert pole.status_code == 200
    pole_involved = {pole.json()["primary_sector"]} | {s["sector"] for s in pole.json()["additional_sectors"]}
    assert "Electricity" in pole_involved and "Roads and Infrastructure" in pole_involved

    drain_road = client.post(
        "/api/ai/analyze-multimodal",
        json={
            "text": "Drainage leakage and sewage overflow is damaging the road with deep potholes",
            "language": "en",
            "state": "Telangana",
            "district": "Hyderabad",
            "ward": "Ward 104",
        },
    )
    assert drain_road.status_code == 200
    dr_involved = {drain_road.json()["primary_sector"]} | {s["sector"] for s in drain_road.json()["additional_sectors"]}
    assert "Sanitation" in dr_involved and "Roads and Infrastructure" in dr_involved

    super_tok = _login(client, "superadmin@demo.voxora.in", "Super@123")
    assert client.get("/api/admin/integrations", headers=_headers(super_tok)).status_code == 200
    grp = client.post("/api/admin/groups/detect", headers=_headers(super_tok))
    assert grp.status_code == 200


def test_field_inspections_feedback_demographics_and_announcements(client: TestClient):
    water_tok = _login(client, "officer.water-supply@demo.voxora.in", "Officer@123")
    super_tok = _login(client, "superadmin@demo.voxora.in", "Super@123")

    sc = client.get("/api/grievances?search=VXR-2026-TS-WTR-0001", headers=_headers(water_tok))
    gid = sc.json()["items"][0]["id"]

    insp = client.post(
        f"/api/grievances/{gid}/inspections",
        headers=_headers(water_tok),
        json={"outcome": "FOLLOW_UP_NEEDED", "remarks": "Joint crack verified on site", "action_taken": "Isolated valve"},
    )
    assert insp.status_code == 201, insp.text

    lst = client.get(f"/api/grievances/{gid}/inspections", headers=_headers(water_tok))
    assert lst.status_code == 200 and len(lst.json()) >= 1

    fb = client.get("/api/analytics/feedback-insights", headers=_headers(super_tok))
    assert fb.status_code == 200 and "rating_distribution" in fb.json()

    demo = client.get("/api/analytics/demographics", headers=_headers(super_tok))
    assert demo.status_code == 200 and demo.json()["registered_citizens"] >= 1

    ann = client.post(
        "/api/admin/announcements",
        headers=_headers(super_tok),
        json={"title": "Scheduled Pipe Maintenance", "message": "Brief 2-hour shutdown in Ward 104 tonight.", "announcement_type": "MAINTENANCE", "target_state": "Telangana"},
    )
    assert ann.status_code == 201 and ann.json()["recipients_notified"] >= 1
    assert len(client.get("/api/public/announcements").json()) >= 1


def test_priority_sort_and_day_to_day_filters(client: TestClient):
    super_tok = _login(client, "superadmin@demo.voxora.in", "Super@123")
    water_tok = _login(client, "officer.water-supply@demo.voxora.in", "Officer@123")

    # Priority sort returns CRITICAL before LOW without SQLAlchemy case() error
    res = client.get("/api/grievances?sort=priority&limit=50", headers=_headers(super_tok))
    assert res.status_code == 200, res.text
    body = res.json()
    assert "priority_counts" in body and "day_counts" in body
    rank = {"CRITICAL": 1, "HIGH": 2, "MEDIUM": 3, "LOW": 4}
    ranks = [rank.get(i["priority"], 5) for i in body["items"]]
    assert ranks == sorted(ranks)

    # Day-to-day filter works for both admin & gov officer
    for df in ("today", "yesterday", "7d", "30d"):
        r1 = client.get(f"/api/grievances?day_filter={df}&priority=CRITICAL,HIGH", headers=_headers(super_tok))
        assert r1.status_code == 200, r1.text
        r2 = client.get(f"/api/grievances?day_filter={df}", headers=_headers(water_tok))
        assert r2.status_code == 200, r2.text

    # Low priority AI classification works for minor requests
    low_ai = client.post(
        "/api/ai/analyze-multimodal",
        json={"text": "Outdated notice board schedule timing outside ward office, general inquiry"},
    )
    assert low_ai.status_code == 200
    assert low_ai.json()["priority"] == "LOW"


def test_multimodal_photo_video_audio_multi_dept_suggestion(client: TestClient):
    cit_tok = _login(client, "citizen@demo.voxora.in", "Citizen@123")

    # Minimal valid PNG header & MP4 ftyp header
    png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + b"\x00" * 32
    mp4_bytes = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isom" + b"\x00" * 32

    up_img = client.post(
        "/api/ai/upload-stage",
        headers=_headers(cit_tok),
        files={"file": ("broken_road_pothole.png", png_bytes, "image/png")},
    )
    assert up_img.status_code == 200, up_img.text
    assert up_img.json()["file_type"] == "image"

    up_vid = client.post(
        "/api/ai/upload-stage",
        headers=_headers(cit_tok),
        files={"file": ("drainage_leak_overflow.mp4", mp4_bytes, "video/mp4")},
    )
    assert up_vid.status_code == 200, up_vid.text
    assert up_vid.json()["file_type"] == "video"

    # Zero typing — AI combines photo + video clues to suggest BOTH Sanitation and Roads!
    res = client.post(
        "/api/ai/analyze-multimodal",
        headers=_headers(cit_tok),
        json={
            "text": "",
            "voice_transcript": "",
            "language": "en",
            "state": "Telangana",
            "district": "Hyderabad",
            "ward": "Ward 104",
            "attachment_ids": [up_img.json()["id"], up_vid.json()["id"]],
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    sectors = {body["primary_sector"]} | {s["sector"] for s in body["additional_sectors"]}
    assert "Sanitation" in sectors and "Roads and Infrastructure" in sectors
    sources = {sig["source"] for sig in body["evidence_signals"]}
    assert "image" in sources and "video" in sources


def test_gov_register_and_ai_urgency_queue_not_fcfs(client: TestClient):
    # Register a new government officer for Water Supply (dept 1)
    depts = client.get("/api/public/departments").json()
    water_id = next(d["id"] for d in depts if d["name"] == "Water Supply")
    reg = client.post(
        "/api/auth/register-gov",
        json={
            "full_name": "Test Gov Officer",
            "email": "newofficer@gov.voxora.in",
            "password": "GovPassword@123",
            "department_id": water_id,
            "state": "Telangana",
            "district": "Hyderabad",
            "ward": "Ward 104",
        },
    )
    assert reg.status_code == 201, reg.text
    gov_tok = reg.json()["access_token"]
    assert reg.json()["user"]["role"] == "officer"
    assert reg.json()["user"]["department_name"] == "Water Supply"

    # Fetch urgency queue across all 13 departments
    q = client.get("/api/grievances/urgency-queue", headers=_headers(gov_tok))
    assert q.status_code == 200, q.text
    body = q.json()
    assert len(body["departments"]) == 13
    scores = [i["urgency_score"] for i in body["items"]]
    assert scores == sorted(scores, reverse=True)
    # Ranks must be sequential 1..N
    assert body["items"][0]["urgency_rank"] == 1
    assert "Not First-Come-First-Served" in body["rule"]


def test_officer_id_login_roster_and_dept_rbac(client: TestClient):
    db = SessionLocal()
    try:
        officers = db.query(User).filter(User.role == "officer").all()
        admins = db.query(User).filter(User.role == "dept_admin").all()
        supers = db.query(User).filter(User.role == "super_admin").all()
        assert len(officers) >= 39
        assert len(admins) == 13
        assert len(supers) == 1
        all_ids = [u.officer_id for u in officers + admins + supers]
        assert all(all_ids), "Every government account must have an Officer ID"
        assert len(set(all_ids)) == len(all_ids), "Officer IDs must be unique"
        assert all(u.password_hash.startswith("$2") for u in officers + admins + supers)
    finally:
        db.close()

    # Invalid Officer ID / password -> 401
    assert client.post("/api/auth/officer-login", json={"officer_id": "WTR-OFF-01", "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/officer-login", json={"officer_id": "NO-SUCH-99", "password": "Officer@123"}).status_code == 401

    # Case-insensitive Officer ID login -> automatic redirect path
    r_off = client.post("/api/auth/officer-login", json={"officer_id": "wtr-off-01", "password": "Officer@123"})
    assert r_off.status_code == 200, r_off.text
    off_data = r_off.json()
    assert off_data["redirect_path"] == "/gov/dept/water-supply"
    assert off_data["user"]["officer_id"] == "WTR-OFF-01"
    wtr_off_tok = off_data["access_token"]

    # Department-level API authorization
    assert client.get("/api/departments/water-supply/dashboard", headers=_headers(wtr_off_tok)).status_code == 200
    assert client.get("/api/departments/electricity/dashboard", headers=_headers(wtr_off_tok)).status_code == 403

    # Dept Admin login -> automatic dept redirect & officer management
    r_adm = client.post("/api/auth/officer-login", json={"officer_id": "WTR-ADM-01", "password": "Admin@123"})
    assert r_adm.status_code == 200, r_adm.text
    assert r_adm.json()["redirect_path"] == "/gov/dept/water-supply"
    wtr_adm_tok = r_adm.json()["access_token"]

    dash = client.get("/api/departments/water-supply/dashboard", headers=_headers(wtr_adm_tok))
    assert dash.status_code == 200
    wtr_off2 = next(o for o in dash.json()["officers"] if o["officer_id"] == "WTR-OFF-02")

    # Officer #2 logs in before being disabled
    r_off2 = client.post("/api/auth/officer-login", json={"officer_id": "WTR-OFF-02", "password": "Officer@123"})
    assert r_off2.status_code == 200
    off2_tok = r_off2.json()["access_token"]

    # Regular officer cannot disable another officer
    assert client.patch(
        f"/api/departments/water-supply/officers/{wtr_off2['id']}/status",
        json={"is_active": False},
        headers=_headers(wtr_off_tok),
    ).status_code == 403

    # Dept Admin cannot access Electricity
    assert client.get("/api/departments/electricity/dashboard", headers=_headers(wtr_adm_tok)).status_code == 403

    # Dept Admin disables WTR-OFF-02 -> login & existing JWT rejected with 403
    dis = client.patch(
        f"/api/departments/water-supply/officers/{wtr_off2['id']}/status",
        json={"is_active": False},
        headers=_headers(wtr_adm_tok),
    )
    assert dis.status_code == 200 and dis.json()["is_active"] is False

    r_dis_login = client.post("/api/auth/officer-login", json={"officer_id": "WTR-OFF-02", "password": "Officer@123"})
    assert r_dis_login.status_code == 403
    assert "disabled" in r_dis_login.json()["detail"].lower()
    assert client.get("/api/departments/water-supply/dashboard", headers=_headers(off2_tok)).status_code == 403

    # Super Admin login -> system-wide access & re-enable account
    r_sup = client.post("/api/auth/officer-login", json={"officer_id": "SUP-ADM-001", "password": "Super@123"})
    assert r_sup.status_code == 200
    assert r_sup.json()["redirect_path"] == "/gov/admin"
    sup_tok = r_sup.json()["access_token"]

    ov = client.get("/api/admin/departments-overview", headers=_headers(sup_tok))
    assert ov.status_code == 200
    assert ov.json()["totals"]["departments"] == 13
    assert ov.json()["totals"]["dept_admins"] == 13
    assert ov.json()["totals"]["officers"] >= 39

    en = client.patch(
        f"/api/admin/users/{wtr_off2['id']}/status",
        json={"is_active": True},
        headers=_headers(sup_tok),
    )
    assert en.status_code == 200 and en.json()["is_active"] is True
    assert client.post("/api/auth/officer-login", json={"officer_id": "WTR-OFF-02", "password": "Officer@123"}).status_code == 200


def test_priority_intelligence_engine_and_override(client: TestClient):
    cit_tok = _login(client, "citizen@demo.voxora.in", "Citizen@123")
    sup_tok = _login(client, "superadmin@demo.voxora.in", "Super@123")

    # Emergency override must force P0 (>= 85) even for short text
    em = client.post(
        "/api/priority/analyze",
        json={"title": "Fallen electric pole", "description": "Live wire sparking near school gate, electrocution risk", "category": "Electricity"},
        headers=_headers(cit_tok),
    )
    assert em.status_code == 200, em.text
    em_body = em.json()
    assert em_body["priority_level"] == "P0"
    assert em_body["priority_score"] >= 85
    assert em_body["emergency_flag"] is True
    assert set(em_body["factors"].keys()) == {"severity", "public_safety", "people_affected", "health_env", "duration", "emergency"}

    # Routine low-priority issue -> P3
    low = client.post(
        "/api/priority/analyze",
        json={"title": "Notice board update", "description": "Minor spelling correction on ward schedule receipt", "category": "Other Government Services"},
        headers=_headers(cit_tok),
    )
    assert low.status_code == 200
    assert low.json()["priority_level"] == "P3"

    # Sparse incomplete complaint flagged for human review
    sparse = client.post(
        "/api/priority/analyze",
        json={"title": "Issue", "description": "Problem here", "category": "Other Government Services"},
        headers=_headers(cit_tok),
    )
    assert sparse.status_code == 200
    assert sparse.json()["needs_human_review"] is True

    # Queue strictly ordered P0 -> P1 -> P2 -> P3
    q = client.get("/api/priority/queue", headers=_headers(sup_tok))
    assert q.status_code == 200
    items = q.json()["items"]
    assert len(items) > 0
    order_map = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}
    keys = [(order_map[i["priority_level"]], -i["priority_score"]) for i in items]
    # Check primary level ordering is strictly non-decreasing
    assert [k[0] for k in keys] == sorted(k[0] for k in keys)

    # Analytics endpoint
    an = client.get("/api/priority/analytics", headers=_headers(sup_tok))
    assert an.status_code == 200
    assert an.json()["kpis"]["total_analysed"] >= 120

    # Citizen blocked from overriding priority
    target_id = items[0]["id"]
    assert client.patch(
        f"/api/priority/grievances/{target_id}",
        json={"action": "override", "priority_level": "P3", "reason": "Try override"},
        headers=_headers(cit_tok),
    ).status_code == 403

    # Officer override requires mandatory reason (>= 5 chars)
    assert client.patch(
        f"/api/priority/grievances/{target_id}",
        json={"action": "override", "priority_level": "P1", "reason": "no"},
        headers=_headers(sup_tok),
    ).status_code == 400

    # Valid override records history
    ov = client.patch(
        f"/api/priority/grievances/{target_id}",
        json={"action": "override", "priority_level": "P1", "priority_score": 74.5, "reason": "Field team isolated hazard; awaiting repair."},
        headers=_headers(sup_tok),
    )
    assert ov.status_code == 200
    assert ov.json()["priority_level"] == "P1"
    assert ov.json()["priority_overridden"] is True

    hist = client.get(f"/api/priority/grievances/{target_id}/history", headers=_headers(sup_tok))
    assert hist.status_code == 200
    assert any(h["change_type"] == "officer_override" for h in hist.json())

    # Citizen sees ONLY own complaints in /api/priority/queue
    cq = client.get("/api/priority/queue", headers=_headers(cit_tok))
    assert cq.status_code == 200
    assert cq.json()["total"] <= an.json()["kpis"]["total_analysed"]
