from __future__ import annotations

import json
import random
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from .auth import hash_password
from .models import (
    AIAnalysis,
    Department,
    DuplicateMatch,
    Feedback,
    Grievance,
    GrievanceSubtask,
    Notification,
    Remark,
    SLAPolicy,
    StatusHistory,
    User,
)
from .services import STATE_CODES, log_audit

DEPARTMENT_DEFS = [
    ("Water Supply", "water-supply", "WTR", "Drinking water distribution, pipeline leaks, borewells, and quality.", 48),
    ("Electricity", "electricity", "ELC", "Power outages, streetlights, transformers, wiring hazards, and billing.", 36),
    ("Roads and Infrastructure", "roads-infrastructure", "RDS", "Potholes, asphalt resurfacing, footpaths, culverts, and bridges.", 96),
    ("Sanitation", "sanitation", "SAN", "Garbage collection, sewage drains, stagnant water clearance, and toilets.", 36),
    ("Healthcare", "healthcare", "HLT", "PHC clinics, government hospitals, medicines, ambulances, and fogging.", 24),
    ("Education", "education", "EDU", "Government school buildings, teachers, mid-day meals, and scholarships.", 96),
    ("Public Safety", "public-safety", "SAF", "Traffic signals, CCTV, street lighting safety, and police patrols.", 24),
    ("Municipal Services", "municipal-services", "MUN", "Certificates, property tax, encroachments, parks, and licenses.", 72),
    ("Agriculture", "agriculture", "AGR", "Crop loss relief, irrigation canals, fertilizer supply, and procurement.", 96),
    ("Transportation", "transportation", "TRN", "Public bus routes, shelters, metro feeders, and fare enforcement.", 72),
    ("Pensions and Welfare", "pensions-welfare", "WEL", "Old-age/widow pensions, ration cards, housing schemes, and DBT.", 120),
    ("Corruption", "corruption", "COR", "Bribery reports, fund misappropriation, and vigilance complaints.", 48),
    ("Other Government Services", "other-services", "OTH", "General civic inquiries, Aadhaar/passport facilitation, and cross-agency help.", 72),
]

LOCATIONS = [
    ("Telangana", "Hyderabad", "Serilingampally", "Ward 104", 17.4486, 78.3908),
    ("Telangana", "Hyderabad", "LB Nagar", "Ward 22", 17.3457, 78.5522),
    ("Telangana", "Warangal", "Hanamkonda", "Ward 14", 17.9964, 79.5584),
    ("Maharashtra", "Pune", "Kothrud", "Ward 31", 18.5074, 73.8077),
    ("Maharashtra", "Mumbai Suburban", "Andheri West", "Ward 68", 19.1363, 72.8277),
    ("Karnataka", "Bengaluru Urban", "Whitefield", "Ward 84", 12.9698, 77.7500),
    ("Karnataka", "Mysuru", "Vijayanagar", "Ward 19", 12.3375, 76.6186),
    ("Tamil Nadu", "Chennai", "Adyar", "Ward 173", 13.0012, 80.2565),
    ("Tamil Nadu", "Coimbatore", "RS Puram", "Ward 52", 11.0085, 76.9508),
    ("Uttar Pradesh", "Lucknow", "Gomti Nagar", "Ward 45", 26.8500, 80.9990),
    ("Uttar Pradesh", "Varanasi", "Sigra", "Ward 11", 25.3176, 82.9739),
]

ISSUE_TEMPLATES: dict[str, list[tuple[str, str, str]]] = {
    "Water Supply": [
        ("Low morning water pressure in residential lane", "Residents receive water for barely 15 minutes with low pressure since Monday.", "en"),
        ("Contaminated muddy tap water supply", "Foul smelling brown water is coming out of household taps after line maintenance.", "en"),
        ("पाइपलाइन से पानी का रिसाव हो रहा है", "मुख्य मार्ग के पास पानी की पाइपलाइन फट गई है और रोज़ हजारों लीटर पानी बर्बाद हो रहा है।", "hi"),
        ("త్రాగునీరు రావడం లేదు", "మా కాలనీలో గత మూడు రోజులుగా త్రాగునీటి సరఫరా నిలిచిపోయింది.", "te"),
    ],
    "Electricity": [
        ("Frequent night power outages and voltage drop", "Three unplanned blackouts every evening are damaging household appliances.", "en"),
        ("Non-functional streetlights along main junction", "Six consecutive LED streetlights have been dark for ten days near the bus stop.", "en"),
        ("Sparking overhead transformer warning", "Loose cables on the pole emit sparks during windy evenings.", "en"),
        ("மின்சாரம் அடிக்கடி துண்டிக்கப்படுகிறது", "கடந்த ஒரு வாரமாக இரவில் மின்சாரம் இல்லை, தெரு விளக்குகளும் எரியவில்லை.", "ta"),
    ],
    "Roads and Infrastructure": [
        ("Deep potholes outside government school gate", "Severe asphalt potholes near the school entrance caused two minor two-wheeler skids.", "en"),
        ("Broken footpath slabs endangering pedestrians", "Open storm slabs and uneven walkway near the market force citizens onto traffic lanes.", "en"),
        ("Excavation trench left unpaved after cable work", "A 40-meter road stretch remains filled with loose gravel causing heavy dust.", "en"),
        ("ರಸ್ತೆಯಲ್ಲಿ ದೊಡ್ಡ ಗುಂಡಿಗಳು", "ಬಸ್ ನಿಲ್ದಾಣದ ಬಳಿ ರಸ್ತೆ ಸಂಪೂರ್ಣ ಹಾಳಾಗಿದೆ, ತುರ್ತು ದುರಸ್ತಿ ಅಗತ್ಯವಿದೆ.", "kn"),
    ],
    "Sanitation": [
        ("Garbage pileup overflowing community bin", "Uncollected household waste for five days is attracting stray cattle and foul smell.", "en"),
        ("Blocked stormwater drain causing overflow", "Drainage silt has choked the corner culvert leading to stagnant dirty water.", "en"),
        ("Public toilet maintenance urgently needed", "Water taps broken and sanitation staff absent at the transit hub restroom.", "en"),
        ("আবর্জনার স্তূপ জমে আছে", "বাজারের সামনে গত ছয় দিন ধরে আবর্জনা পরিষ্কার হয়নি।", "bn"),
    ],
    "Healthcare": [
        ("Essential medicines out of stock at PHC", "BP and pediatric antibiotics have been unavailable at the local primary health center.", "en"),
        ("Delayed ambulance response reported", "Emergency dispatch took over 50 minutes to reach the residential sector.", "en"),
        ("Preventive dengue fogging requested", "Rising mosquito density near waterlogged plots needs immediate vector control.", "en"),
    ],
    "Education": [
        ("School classroom roof leaking during rain", "Water drips onto benches inside Grade 6 classroom whenever it rains heavily.", "en"),
        ("Broken student drinking water unit at school", "RO purifier installed in the school yard has been non-operational for three weeks.", "en"),
        ("Scholarship portal verification pending", "Multiple eligible students have not received quarterly verification approval.", "en"),
    ],
    "Public Safety": [
        ("Malfunctioning traffic signal at busy crossroad", "Amber blink mode during peak hours is causing near-collisions daily.", "en"),
        ("Dark lane needs evening police patrol", "Residents walking back from the metro station report unsafe lighting and loitering.", "en"),
        ("Broken pedestrian zebra crossing signage", "Reflective warning board knocked down near hospital crossing zone.", "en"),
    ],
    "Municipal Services": [
        ("Birth certificate correction delayed", "Application submitted four weeks ago is still stuck at initial desk review.", "en"),
        ("Encroachment blocking neighborhood park gate", "Temporary stalls are obstructing evening access for senior citizens.", "en"),
        ("Property tax receipt mismatch on portal", "Online payment completed but updated receipt still shows dues pending.", "en"),
    ],
    "Agriculture": [
        ("Blocked irrigation canal branch", "Silt buildup stops water from reaching tail-end paddy plots.", "en"),
        ("Delayed fertilizer stock at cooperative depot", "Farmers have queued for two mornings waiting for urea supply update.", "en"),
        ("Crop damage assessment request pending", "Unseasonal hailstorm affected local vegetable farms; field panchnama awaited.", "en"),
    ],
    "Transportation": [
        ("Irregular morning city bus frequency", "Route 47A buses skip scheduled peak departures affecting office commuters.", "en"),
        ("Damaged bus shelter roof before monsoon", "Corrugated tin sheets are loose and leaking over waiting passengers.", "en"),
        ("Feeder shuttle stop signage missing", "Commuters are confused about pickup points near the metro terminal.", "en"),
    ],
    "Pensions and Welfare": [
        ("Old-age pension credit delayed for two months", "Beneficiary DBT status shows bank mapping pending without explanation.", "en"),
        ("Ration card eKYC biometric mismatch", "Senior citizen facing repeated failures at fair price shop scanner.", "en"),
        ("Widow welfare allowance renewal stalled", "Submitted income and residency papers remain under verification.", "en"),
    ],
    "Corruption": [
        ("Unauthorized fee demanded for building NOC", "Complainant alleges extra cash payment requested without official receipt.", "en"),
        ("Suspicious billing in ward road repair tender", "Local residents flag resurfacing completed only partially despite full billing notice.", "en"),
    ],
    "Other Government Services": [
        ("Aadhaar update camp schedule unclear", "Notice board outside ward office displays outdated weekly timing.", "en"),
        ("Document attestation counter understaffed", "Citizens waiting over two hours due to single functional verification window.", "en"),
    ],
}


def seed_database(db: Session) -> None:
    if db.query(Department).count() > 0:
        return  # Idempotent: run only once on empty DB

    rng = random.Random(2026)
    now = datetime.now(timezone.utc)

    # 1. Seed 13 Departments + SLA Policies
    dept_by_name: dict[str, Department] = {}
    for name, slug, code, desc, base_sla in DEPARTMENT_DEFS:
        d = Department(name=name, slug=slug, code=code, description=desc, default_sla_hours=base_sla, is_active=True)
        db.add(d)
        db.flush()
        dept_by_name[name] = d
        for pr, mult in [("CRITICAL", 0.35), ("HIGH", 0.65), ("MEDIUM", 1.0), ("LOW", 1.5)]:
            res_h = max(6, int(round(base_sla * mult)))
            db.add(
                SLAPolicy(
                    department_id=d.id,
                    priority=pr,
                    response_hours=max(2, int(round(res_h * 0.25))),
                    resolution_hours=res_h,
                )
            )

    # 2. Seed Users (Citizen, Super Admin, Officer + Dept Admin for ALL 13 departments)
    pw_citizen = hash_password("Citizen@123")
    pw_super = hash_password("Super@123")
    pw_officer = hash_password("Officer@123")
    pw_admin = hash_password("Admin@123")

    citizen = User(
        full_name="Aarav Reddy",
        email="citizen@demo.voxora.in",
        phone="9876543210",
        password_hash=pw_citizen,
        role="citizen",
        state="Telangana",
        district="Hyderabad",
        mandal="Serilingampally",
        ward="Ward 104",
        preferred_lang="en",
        is_verified=True,
        is_active=True,
        is_demo=True,
    )
    extra_citizen_1 = User(
        full_name="Priya Nair",
        email="priya.nair@synthetic.voxora.in",
        phone="9876500112",
        password_hash=pw_citizen,
        role="citizen",
        state="Karnataka",
        district="Bengaluru Urban",
        ward="Ward 84",
        is_verified=True,
        is_demo=False,
    )
    extra_citizen_2 = User(
        full_name="Rohan Deshmukh",
        email="rohan.d@synthetic.voxora.in",
        phone="9876500223",
        password_hash=pw_citizen,
        role="citizen",
        state="Maharashtra",
        district="Pune",
        ward="Ward 31",
        is_verified=True,
        is_demo=False,
    )
    super_admin = User(
        full_name="Meera Krishnan (Super Admin)",
        email="superadmin@demo.voxora.in",
        phone="9000000001",
        password_hash=pw_super,
        role="super_admin",
        state="Telangana",
        district="Hyderabad",
        ward="HQ",
        is_verified=True,
        is_demo=True,
    )
    db.add_all([citizen, extra_citizen_1, extra_citizen_2, super_admin])
    db.flush()

    officers_by_dept: dict[str, User] = {}
    admins_by_dept: dict[str, User] = {}

    first_names = ["Srinivas", "Kavitha", "Vikram", "Ananya", "Rajesh", "Sunita", "Harish", "Deepa", "Arjun", "Lakshmi", "Nitin", "Shruti", "Karthik"]
    last_names = ["Rao", "Menon", "Sharma", "Iyer", "Patel", "Verma", "Reddy", "Kulkarni", "Nair", "Babu", "Gupta", "Joshi", "Pillai"]

    for idx, (name, slug, _code, _desc, _sla) in enumerate(DEPARTMENT_DEFS):
        dept = dept_by_name[name]
        loc = LOCATIONS[idx % len(LOCATIONS)]
        off = User(
            full_name=f"{first_names[idx]} {last_names[idx]}",
            email=f"officer.{slug}@demo.voxora.in",
            phone=f"9000100{idx:03d}",
            password_hash=pw_officer,
            role="officer",
            department_id=dept.id,
            state="Telangana" if idx < 4 else loc[0],
            district="Hyderabad" if idx < 4 else loc[1],
            mandal="Serilingampally" if idx < 4 else loc[2],
            ward="Ward 104" if idx < 4 else loc[3],
            is_verified=True,
            is_demo=True,
        )
        adm = User(
            full_name=f"{last_names[(idx + 4) % 13]} {first_names[(idx + 3) % 13]} (Admin)",
            email=f"admin.{slug}@demo.voxora.in",
            phone=f"9000200{idx:03d}",
            password_hash=pw_admin,
            role="dept_admin",
            department_id=dept.id,
            state=off.state,
            district=off.district,
            mandal=off.mandal,
            ward=off.ward,
            is_verified=True,
            is_demo=True,
        )
        db.add_all([off, adm])
        db.flush()
        officers_by_dept[name] = off
        admins_by_dept[name] = adm

    citizens = [citizen, extra_citizen_1, extra_citizen_2]

    def make_tid(st: str, dcode: str, n: int) -> str:
        return f"VXR-2026-{STATE_CODES.get(st, 'IN')}-{dcode}-{n:04d}"

    seq = 1

    # 3. MANDATORY SHOWCASE MULTI-DEPT CASE #1: Damaged Water Pipeline → Sanitation (conditional) → Roads
    w_dept = dept_by_name["Water Supply"]
    s_dept = dept_by_name["Sanitation"]
    r_dept = dept_by_name["Roads and Infrastructure"]

    showcase = Grievance(
        tracking_id=make_tid("Telangana", "WTR", seq),
        title="Damaged water pipeline flooding road and leaving mud",
        description="Underground main water pipeline burst near Kondapur Junction. Clean water is leaking continuously, mud and stagnant water have accumulated across two lanes, and the asphalt road surface has caved in.",
        voice_transcript="Pipeline near Kondapur main road broke yesterday night. Muddy water is pooled everywhere and school buses are struggling with the damaged road.",
        original_language="en",
        translated_text="Underground main water pipeline burst near Kondapur Junction. Clean water is leaking continuously, mud and stagnant water accumulated, road surface caved in.",
        summary="Water Supply pipeline burst with downstream Sanitation mud clearance (conditional) and Roads resurfacing.",
        category="Water Supply",
        primary_department_id=w_dept.id,
        assigned_officer_id=officers_by_dept["Water Supply"].id,
        citizen_id=citizen.id,
        priority="CRITICAL",
        status="IN_PROGRESS",
        state="Telangana",
        district="Hyderabad",
        mandal="Serilingampally",
        ward="Ward 104",
        address_text="Kondapur Main Junction, opposite Community Park",
        latitude=17.4601,
        longitude=78.3568,
        is_multi_dept=True,
        verify_ai_badge=False,
        spam_risk=0.02,
        sla_due_at=now + timedelta(hours=18),
        is_synthetic=True,
        created_at=now - timedelta(hours=20),
        updated_at=now - timedelta(hours=2),
    )
    seq += 1
    db.add(showcase)
    db.flush()

    st1 = GrievanceSubtask(
        grievance_id=showcase.id,
        department_id=w_dept.id,
        assigned_officer_id=officers_by_dept["Water Supply"].id,
        step_order=1,
        title="Repair damaged pipeline & stop leakage",
        description="Primary / Lead Nodal: Isolate valve, weld/replace cracked joint, verify zero pressure drop.",
        is_primary=True,
        is_conditional=False,
        status="IN_PROGRESS",
        sla_due_at=now + timedelta(hours=14),
    )
    db.add(st1)
    db.flush()
    st2 = GrievanceSubtask(
        grievance_id=showcase.id,
        department_id=s_dept.id,
        assigned_officer_id=officers_by_dept["Sanitation"].id,
        step_order=2,
        title="Remove accumulated mud & stagnant water",
        description="Supporting (Conditional): Unlocked to PENDING if Lead Nodal answers Yes; auto-marked NOT_REQUIRED if No.",
        is_primary=False,
        is_conditional=True,
        depends_on_subtask_id=st1.id,
        condition_question="Mud/water clearance needed?",
        status="BLOCKED_BY_DEPENDENCY",
        sla_due_at=now + timedelta(hours=36),
    )
    db.add(st2)
    db.flush()
    st3 = GrievanceSubtask(
        grievance_id=showcase.id,
        department_id=r_dept.id,
        assigned_officer_id=officers_by_dept["Roads and Infrastructure"].id,
        step_order=3,
        title="Repair & resurface damaged road",
        description="Supporting (Sequential): Stays BLOCKED_BY_DEPENDENCY until Step 1 (and active Step 2) finishes.",
        is_primary=False,
        is_conditional=False,
        depends_on_subtask_id=st2.id,
        status="BLOCKED_BY_DEPENDENCY",
        sla_due_at=now + timedelta(hours=72),
    )
    db.add(st3)
    db.add_all([
        StatusHistory(grievance_id=showcase.id, old_status="", new_status="SUBMITTED", changed_by_id=citizen.id, note="Submitted via multimodal intake (Synthetic Demo Case).", created_at=now - timedelta(hours=20)),
        StatusHistory(grievance_id=showcase.id, old_status="SUBMITTED", new_status="AI_ANALYZED", changed_by_id=None, note="AI detected multi-dept chain: Water Supply → Sanitation (conditional) → Roads.", created_at=now - timedelta(hours=19, minutes=55)),
        StatusHistory(grievance_id=showcase.id, old_status="AI_ANALYZED", new_status="IN_PROGRESS", changed_by_id=officers_by_dept["Water Supply"].id, note="Field team dispatched with valve clamp & dewatering pump.", created_at=now - timedelta(hours=16)),
        Remark(grievance_id=showcase.id, author_id=officers_by_dept["Water Supply"].id, department_id=w_dept.id, visibility="citizen", content="Excavation started to isolate the 300mm joint leak. Water tanker deployed nearby.", created_at=now - timedelta(hours=10)),
        Remark(grievance_id=showcase.id, author_id=officers_by_dept["Water Supply"].id, department_id=w_dept.id, visibility="inter_dept", content="Heads-up Sanitation & Roads teams: expecting ~2 hours left on pipe welding. Will confirm mud clearance need immediately after.", created_at=now - timedelta(hours=4)),
        AIAnalysis(
            grievance_id=showcase.id,
            input_text=showcase.description,
            voice_transcript=showcase.voice_transcript,
            detected_issue="Burst water pipeline causing mud accumulation and asphalt road damage",
            primary_sector="Water Supply",
            additional_sectors_json=json.dumps([
                {"sector": "Sanitation", "role": "Supporting (Conditional)", "task": "Remove accumulated mud & stagnant water", "is_conditional": True, "condition_question": "Mud/water clearance needed?", "depends_on_step": 1, "step_order": 2},
                {"sector": "Roads and Infrastructure", "role": "Supporting (Sequential)", "task": "Repair & resurface damaged road", "is_conditional": False, "depends_on_step": 2, "step_order": 3},
            ]),
            confidence_score=0.92,
            evidence_signals_json=json.dumps([
                {"source": "text", "clue": "Pipeline burst, water leak, mud, and road caved in", "matched_sector": "Water Supply"},
                {"source": "voice", "clue": "School buses struggling with muddy pooled road", "matched_sector": "Roads and Infrastructure"},
            ]),
            priority="CRITICAL",
            urgency_factors_json=json.dumps(["Active water main loss", "Road safety impact on school buses", "Multi-department compound issue"]),
            sentiment="Urgent",
            translated_text=showcase.translated_text,
            summary=showcase.summary,
            spam_risk=0.02,
            analysis_mode="local_ml",
            vision_mode="fallback",
            final_human_sector="Water Supply",
        ),
    ])

    # Multi-Dept Case #2: Fallen Electric Pole + Traffic Block
    e_dept = dept_by_name["Electricity"]
    ps_dept = dept_by_name["Public Safety"]
    m2 = Grievance(
        tracking_id=make_tid("Maharashtra", "ELC", seq),
        title="Leaning streetlight pole sparking near metro lane",
        description="Streetlight pole bent after heavy wind with live wire sparks; traffic needs barricading immediately.",
        category="Electricity",
        primary_department_id=e_dept.id,
        assigned_officer_id=officers_by_dept["Electricity"].id,
        citizen_id=extra_citizen_2.id,
        priority="HIGH",
        status="IN_PROGRESS",
        state="Maharashtra",
        district="Pune",
        mandal="Kothrud",
        ward="Ward 31",
        latitude=18.5112,
        longitude=73.8122,
        is_multi_dept=True,
        sla_due_at=now + timedelta(hours=10),
        is_synthetic=True,
        created_at=now - timedelta(hours=28),
        updated_at=now - timedelta(hours=3),
    )
    seq += 1
    db.add(m2)
    db.flush()
    m2s1 = GrievanceSubtask(grievance_id=m2.id, department_id=e_dept.id, assigned_officer_id=officers_by_dept["Electricity"].id, step_order=1, title="Disconnect power and replace pole", is_primary=True, status="IN_PROGRESS", sla_due_at=now + timedelta(hours=8))
    db.add(m2s1)
    db.flush()
    db.add(GrievanceSubtask(grievance_id=m2.id, department_id=ps_dept.id, assigned_officer_id=officers_by_dept["Public Safety"].id, step_order=2, title="Barricade junction and manage traffic", is_primary=False, depends_on_subtask_id=m2s1.id, status="PENDING", sla_due_at=now + timedelta(hours=12)))
    db.add(StatusHistory(grievance_id=m2.id, old_status="", new_status="IN_PROGRESS", changed_by_id=officers_by_dept["Electricity"].id, note="Joint safety response activated.", created_at=now - timedelta(hours=22)))

    # Multi-Dept Case #3: Overflowing Sewage + Health Fogging (with overdue subtask ready for sweep!)
    h_dept = dept_by_name["Healthcare"]
    m3 = Grievance(
        tracking_id=make_tid("Karnataka", "SAN", seq),
        title="Stagnant sewage overflow with dengue risk near colony",
        description="Drain overflowing into residential lane for 5 days; mosquito breeding rising and clinic requested fogging.",
        category="Sanitation",
        primary_department_id=s_dept.id,
        assigned_officer_id=officers_by_dept["Sanitation"].id,
        citizen_id=extra_citizen_1.id,
        priority="HIGH",
        status="IN_PROGRESS",
        state="Karnataka",
        district="Bengaluru Urban",
        mandal="Whitefield",
        ward="Ward 84",
        latitude=12.9711,
        longitude=77.7521,
        is_multi_dept=True,
        sla_due_at=now - timedelta(hours=16),  # OVERDUE for sweep!
        is_synthetic=True,
        created_at=now - timedelta(days=3),
        updated_at=now - timedelta(hours=12),
    )
    seq += 1
    db.add(m3)
    db.flush()
    m3s1 = GrievanceSubtask(grievance_id=m3.id, department_id=s_dept.id, assigned_officer_id=officers_by_dept["Sanitation"].id, step_order=1, title="Clear blocked sewage drain", is_primary=True, status="IN_PROGRESS", sla_due_at=now - timedelta(hours=14))
    db.add(m3s1)
    db.flush()
    db.add(GrievanceSubtask(grievance_id=m3.id, department_id=h_dept.id, assigned_officer_id=officers_by_dept["Healthcare"].id, step_order=2, title="Conduct fogging and larvaecide spray", is_primary=False, depends_on_subtask_id=m3s1.id, status="PENDING", sla_due_at=now - timedelta(hours=4)))
    db.add(StatusHistory(grievance_id=m3.id, old_status="", new_status="IN_PROGRESS", changed_by_id=officers_by_dept["Sanitation"].id, note="Drain suction tanker scheduled.", created_at=now - timedelta(days=2)))

    # 4. Seed 120+ realistic grievances across 5 states & 13 departments
    dept_names = [d[0] for d in DEPARTMENT_DEFS]
    statuses_pool = ["RESOLVED", "RESOLVED", "RESOLVED", "IN_PROGRESS", "IN_PROGRESS", "ASSIGNED", "NEEDS_INFO", "SUBMITTED"]
    priorities_pool = ["LOW", "MEDIUM", "MEDIUM", "HIGH", "CRITICAL"]

    seeded_by_cat: dict[str, list[Grievance]] = {dn: [] for dn in dept_names}
    for i in range(120):
        dname = dept_names[i % len(dept_names)]
        dept = dept_by_name[dname]
        loc = LOCATIONS[(i * 3 + rng.randint(0, 2)) % len(LOCATIONS)]
        tmpl = ISSUE_TEMPLATES[dname][i % len(ISSUE_TEMPLATES[dname])]
        days_ago = rng.randint(1, 140)
        created_at = now - timedelta(days=days_ago, hours=rng.randint(0, 23))
        pr = rng.choice(priorities_pool)
        st = rng.choice(statuses_pool)
        # Guarantee citizen@demo.voxora.in owns a rich set of complaints (~18)
        owner = citizen if i % 6 == 0 else rng.choice(citizens)
        off = officers_by_dept[dname]

        lat = loc[4] + rng.uniform(-0.025, 0.025)
        lng = loc[5] + rng.uniform(-0.025, 0.025)

        sla_h = max(12, int(dept.default_sla_hours * {"CRITICAL": 0.4, "HIGH": 0.7, "MEDIUM": 1.0, "LOW": 1.4}[pr]))
        sla_due = created_at + timedelta(hours=sla_h)
        resolved_at = None
        if st == "RESOLVED":
            resolved_at = created_at + timedelta(hours=rng.randint(4, min(140, int(sla_h * 1.25))))
            if resolved_at > now:
                resolved_at = now - timedelta(hours=2)

        g = Grievance(
            tracking_id=make_tid(loc[0], dept.code, seq),
            title=tmpl[0],
            description=tmpl[1],
            original_language=tmpl[2],
            translated_text=tmpl[1] if tmpl[2] == "en" else f"[Multilingual sample ({tmpl[2]})] {tmpl[1]}",
            summary=f"{dname} grievance reported in {loc[3]}, {loc[1]}.",
            category=dname,
            primary_department_id=dept.id,
            assigned_officer_id=off.id,
            citizen_id=owner.id,
            priority=pr,
            status=st,
            state=loc[0],
            district=loc[1],
            mandal=loc[2],
            ward=loc[3],
            address_text=f"Near Sector {rng.randint(1, 9)} Main Road, {loc[3]}",
            latitude=round(lat, 5),
            longitude=round(lng, 5),
            is_multi_dept=False,
            is_misrouted=(i in {11, 27, 54, 89}),
            misrouted_note=("Likely belongs to adjacent department jurisdiction." if i in {11, 27, 54, 89} else ""),
            verify_ai_badge=(i % 17 == 0),
            spam_risk=0.05,
            sla_due_at=sla_due if st != "IN_PROGRESS" or i not in {4, 19, 33, 62, 77} else (now - timedelta(hours=rng.randint(8, 60))),
            resolved_at=resolved_at,
            resolution_notes=("Issue inspected and resolved on site by field unit." if st == "RESOLVED" else ""),
            is_synthetic=True,
            created_at=created_at,
            updated_at=resolved_at or (created_at + timedelta(hours=2)),
        )
        seq += 1
        db.add(g)
        db.flush()
        seeded_by_cat[dname].append(g)

        db.add(StatusHistory(grievance_id=g.id, old_status="", new_status="SUBMITTED", changed_by_id=owner.id, note="Submitted by citizen.", created_at=created_at))
        db.add(StatusHistory(grievance_id=g.id, old_status="SUBMITTED", new_status=st, changed_by_id=off.id, note=f"Updated to {st}.", created_at=resolved_at or (created_at + timedelta(hours=4))))
        if st == "RESOLVED" and rng.random() > 0.35:
            db.add(Feedback(grievance_id=g.id, citizen_id=owner.id, rating=rng.choice([3, 4, 4, 5, 5]), comment=rng.choice(["Prompt field team action.", "Resolved cleanly.", "Good follow-up.", "Took slightly longer than expected, but fixed."])))

        # Seed AIAnalysis row so Super Admin AI Accuracy view has rich data
        human_sec = dname
        ai_sec = dname if i % 10 != 0 else dept_names[(i + 1) % len(dept_names)]
        db.add(
            AIAnalysis(
                grievance_id=g.id,
                input_text=g.description,
                detected_issue=g.title,
                primary_sector=ai_sec,
                confidence_score=round(rng.uniform(0.62, 0.94), 2),
                priority=pr,
                sentiment=rng.choice(["Urgent", "Concerned", "Frustrated", "Neutral"]),
                analysis_mode="local_ml",
                vision_mode="fallback",
                final_human_sector=human_sec,
                created_at=created_at,
            )
        )

    # 5. Seed 2 SPAM_FLAGGED items
    for s_idx, (title, body) in enumerate([
        ("Win instant lottery prize click here now", "Free money casino giveaway click here test test test"),
        ("Buy cheap crypto tokens urgent offer", "Click here buy now crypto giveaway free money"),
    ]):
        o_dept = dept_by_name["Other Government Services"]
        sp = Grievance(
            tracking_id=make_tid("Uttar Pradesh", "OTH", seq),
            title=title,
            description=body,
            category=o_dept.name,
            primary_department_id=o_dept.id,
            assigned_officer_id=officers_by_dept[o_dept.name].id,
            citizen_id=extra_citizen_2.id,
            priority="LOW",
            status="SPAM_FLAGGED",
            state="Uttar Pradesh",
            district="Lucknow",
            ward="Ward 45",
            latitude=26.851,
            longitude=80.998,
            verify_ai_badge=True,
            spam_risk=0.89 - s_idx * 0.05,
            sla_due_at=now + timedelta(hours=72),
            is_synthetic=True,
            created_at=now - timedelta(days=2 + s_idx),
        )
        seq += 1
        db.add(sp)

    # 6. Seed 4 Duplicate Clusters
    dup_cats = ["Water Supply", "Roads and Infrastructure", "Sanitation", "Electricity"]
    for dcat in dup_cats:
        pair = seeded_by_cat.get(dcat, [])
        if len(pair) >= 2:
            db.add(
                DuplicateMatch(
                    grievance_id=pair[0].id,
                    matched_grievance_id=pair[1].id,
                    similarity_score=round(rng.uniform(0.71, 0.91), 2),
                    geo_distance_km=round(rng.uniform(0.3, 1.8), 2),
                    time_diff_hours=round(rng.uniform(4.0, 72.0), 1),
                    reason=f"High wording similarity · Same sector ({dcat}) · Nearby ward coordinates",
                    reviewed_status="PENDING",
                )
            )

    # 7. Seed Welcome Notifications
    db.add(Notification(user_id=citizen.id, grievance_id=showcase.id, title=f"Multi-Dept Case Active: {showcase.tracking_id}", message="Water Supply Lead Nodal team is repairing the burst pipeline. Sanitation & Roads are linked."))
    db.add(Notification(user_id=officers_by_dept["Water Supply"].id, grievance_id=showcase.id, title=f"Lead Nodal Action: {showcase.tracking_id}", message="Answer 'Mud/water clearance needed?' when completing Step 1."))
    db.add(Notification(user_id=super_admin.id, title="Escalation Sweep Ready", message="6 overdue demo cases/sub-tasks are waiting in Admin & Escalations."))

    log_audit(db, super_admin, "SEED_DATABASE_COMPLETED", "system", "init", {"departments": len(DEPARTMENT_DEFS), "grievances": seq - 1})
    db.commit()
