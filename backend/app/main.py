from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .database import Base, SessionLocal, engine
from .events import router as events_router
from .priority_engine import backfill_missing_priorities
from .routers import admin, ai, analytics, auth, departments, grievances, priority, public, subtasks
from .roster import ensure_officer_roster
from .seed import seed_database
from .services import detect_complaint_groups, ensure_schema_columns, record_external_handoffs


def _ensure_default_integrations_and_dual_case(db) -> None:
    """Idempotently seed honest external portal handoff registry + Electricity/Water dual case."""
    from .models import Department, ExternalIntegration, Grievance, GrievanceSubtask, User

    if db.query(ExternalIntegration).count() == 0:
        depts = {d.name: d for d in db.query(Department).all()}
        defaults = [
            ("Water Supply Portal (Handoff)", "water.gov.in (placeholder)", "Water Supply", "Manual official handoff until department API credentials are authorized."),
            ("Electricity Discom Portal (Handoff)", "power.gov.in (placeholder)", "Electricity", "Manual official handoff for pole/transformer/feeder tickets."),
            ("Municipal & Roads Portal (Handoff)", "municipal.gov.in (placeholder)", "Roads and Infrastructure", "Manual handoff for road clearing, obstruction & resurfacing."),
            ("Sanitation Services Portal (Handoff)", "sanitation.gov.in (placeholder)", "Sanitation", "Manual handoff for waste, drain & sludge clearance."),
        ]
        for name, domain, dname, notes in defaults:
            d = depts.get(dname)
            if d:
                db.add(ExternalIntegration(name=name, domain=domain, department_id=d.id, integration_type="handoff", endpoint_url="", auth_configured=False, status="HANDOFF_ONLY", notes=notes, is_active=True))
        db.commit()

    detect_complaint_groups(db)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        ensure_schema_columns(engine, db)
        seed_database(db)
        ensure_schema_columns(engine, db)
        ensure_officer_roster(db)
        _ensure_default_integrations_and_dual_case(db)
        backfill_missing_priorities(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="VOXORA API",
    description="Multilingual Citizen Grievance Redressal, Multimodal AI Routing & Multi-Department Coordination.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "tagline": settings.TAGLINE,
        "live_llm_configured": settings.has_live_llm,
        "demo_mode": settings.DEMO_MODE,
    }


app.include_router(events_router)
app.include_router(auth.router)
app.include_router(public.router)
app.include_router(ai.router)
app.include_router(grievances.router)
app.include_router(subtasks.router)
app.include_router(departments.router)
app.include_router(priority.router)
app.include_router(analytics.router)
app.include_router(admin.router)
