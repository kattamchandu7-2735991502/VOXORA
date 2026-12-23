"""Idempotent roster initializer: ensures 13 departments have
3 fictional demo officers each (39 officers), 13 dept admins, and 1 super admin,
each with a unique Officer ID and bcrypt-hashed password.

Run standalone:
    python -m app.roster
"""
from __future__ import annotations

import re

from sqlalchemy.orm import Session

from .auth import hash_password
from .models import Department, User

# Fictional demo names for officers #2 and #3 per department
EXTRA_OFFICER_NAMES_2 = [
    "Mahesh Verma", "Sridevi Reddy", "Ramesh Kulkarni", "Divya Nair",
    "Prakash Rao", "Bhavana Sharma", "Suresh Iyer", "Rekha Patel",
    "Gopal Joshi", "Nandini Menon", "Kiran Gupta", "Swapna Pillai", "Deepak Babu",
]
EXTRA_OFFICER_NAMES_3 = [
    "Anil Deshmukh", "Pooja Shetty", "Venkat Subramanian", "Shalini Tiwari",
    "Manoj Agarwal", "Latha Krishnan", "Naveen Chawla", "Radha Banerjee",
    "Sanjay Mishra", "Gayatri Hegde", "Vivek Saxena", "Meenakshi Sundaram", "Tarun Kapoor",
]


def generate_next_officer_id(db: Session, dept: Department | None, role: str) -> str:
    prefix = "SUP-ADM" if role == "super_admin" else (
        f"{dept.code}-ADM" if role == "dept_admin" and dept else f"{dept.code}-OFF" if dept else "GOV-OFF"
    )
    existing = {
        row[0]
        for row in db.query(User.officer_id).filter(User.officer_id.isnot(None)).all()
    }
    seq = 1
    width = 3 if role == "super_admin" else 2
    while True:
        candidate = f"{prefix}-{seq:0{width}d}"
        if candidate not in existing:
            return candidate
        seq += 1


def normalize_officer_id(raw: str) -> str:
    return re.sub(r"\s+", "", (raw or "").strip()).upper()


def ensure_officer_roster(db: Session) -> dict[str, int]:
    """Idempotently backfill unique Officer IDs and ensure 3 officers/dept (39 total),
    13 dept admins, and 1 super admin exist with bcrypt-hashed passwords.
    """
    pw_officer = hash_password("Officer@123")
    pw_admin = hash_password("Admin@123")
    pw_super = hash_password("Super@123")

    created_officers = 0
    assigned_ids = 0

    # 1. Super Admin -> SUP-ADM-001
    super_admin = db.query(User).filter(User.role == "super_admin").order_by(User.id).first()
    if super_admin:
        if not super_admin.officer_id:
            super_admin.officer_id = "SUP-ADM-001"
            assigned_ids += 1
    else:
        db.add(
            User(
                full_name="Meera Krishnan (Super Admin)",
                officer_id="SUP-ADM-001",
                email="superadmin@demo.voxora.in",
                phone="9000000001",
                password_hash=pw_super,
                role="super_admin",
                state="Telangana",
                district="Hyderabad",
                ward="HQ",
                is_verified=True,
                is_active=True,
                is_demo=True,
            )
        )
        assigned_ids += 1
    db.flush()

    depts = db.query(Department).order_by(Department.id).all()
    for idx, dept in enumerate(depts):
        code = dept.code.upper()
        slug = dept.slug

        # 2. Department Admin -> {CODE}-ADM-01
        adm = (
            db.query(User)
            .filter(User.role == "dept_admin", User.department_id == dept.id)
            .order_by(User.id)
            .first()
        )
        if adm and not adm.officer_id:
            adm.officer_id = f"{code}-ADM-01"
            assigned_ids += 1
        elif not adm:
            db.add(
                User(
                    full_name=f"{dept.name} Admin",
                    officer_id=f"{code}-ADM-01",
                    email=f"admin.{slug}@demo.voxora.in",
                    phone=f"9000200{idx:03d}",
                    password_hash=pw_admin,
                    role="dept_admin",
                    department_id=dept.id,
                    state="Telangana",
                    district="Hyderabad",
                    ward="HQ",
                    is_verified=True,
                    is_active=True,
                    is_demo=True,
                )
            )
            assigned_ids += 1
        db.flush()

        # 3. Officers -> {CODE}-OFF-01, {CODE}-OFF-02, {CODE}-OFF-03 (3 per department)
        existing_officers = (
            db.query(User)
            .filter(User.role == "officer", User.department_id == dept.id)
            .order_by(User.id)
            .all()
        )
        used_codes = {o.officer_id for o in existing_officers if o.officer_id}

        # Backfill officer_id for existing officers first (preserving their assignments)
        for o_idx, off in enumerate(existing_officers):
            if not off.officer_id:
                slot = o_idx + 1
                candidate = f"{code}-OFF-{slot:02d}"
                while candidate in used_codes or db.query(User.id).filter(User.officer_id == candidate).first():
                    slot += 1
                    candidate = f"{code}-OFF-{slot:02d}"
                off.officer_id = candidate
                used_codes.add(candidate)
                assigned_ids += 1
        db.flush()

        # Create remaining demo officers until at least 3 exist in this department
        name_pool = [
            EXTRA_OFFICER_NAMES_2[idx % len(EXTRA_OFFICER_NAMES_2)],
            EXTRA_OFFICER_NAMES_3[idx % len(EXTRA_OFFICER_NAMES_3)],
        ]
        target_slots = [1, 2, 3]
        for slot in target_slots:
            if len(existing_officers) >= 3:
                break
            candidate = f"{code}-OFF-{slot:02d}"
            if candidate in used_codes or db.query(User.id).filter(User.officer_id == candidate).first():
                continue
            email_candidate = f"officer{slot}.{slug}@demo.voxora.in"
            if db.query(User.id).filter(User.email == email_candidate).first():
                email_candidate = f"officer{slot}.{slug}.demo@voxora.in"
            base_loc = existing_officers[0] if existing_officers else adm
            full_name = name_pool[(slot - 2) % len(name_pool)] if slot >= 2 else f"{dept.name} Officer {slot}"
            new_off = User(
                full_name=full_name,
                officer_id=candidate,
                email=email_candidate,
                phone=f"9000{slot + 2}00{idx:03d}",
                password_hash=pw_officer,
                role="officer",
                department_id=dept.id,
                state=base_loc.state if base_loc else "Telangana",
                district=base_loc.district if base_loc else "Hyderabad",
                mandal=base_loc.mandal if base_loc else "Serilingampally",
                ward=f"Ward {100 + ((idx + slot * 7) % 80)}",
                is_verified=True,
                is_active=True,
                is_demo=True,
            )
            db.add(new_off)
            db.flush()
            existing_officers.append(new_off)
            used_codes.add(candidate)
            created_officers += 1

    db.commit()
    return {
        "departments": len(depts),
        "officers_created": created_officers,
        "officer_ids_assigned": assigned_ids,
        "total_officers": db.query(User).filter(User.role == "officer").count(),
        "total_dept_admins": db.query(User).filter(User.role == "dept_admin").count(),
        "total_super_admins": db.query(User).filter(User.role == "super_admin").count(),
    }


if __name__ == "__main__":
    from .database import Base, SessionLocal, engine
    from .seed import seed_database
    from .services import ensure_schema_columns

    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        ensure_schema_columns(engine, session)
        seed_database(session)
        summary = ensure_officer_roster(session)
        print("VOXORA Officer Roster Initialized:", summary)
    finally:
        session.close()
