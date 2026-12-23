# VOXORA — *Your Voice. Our Responsibility.*

A full-stack multilingual citizen grievance redressal platform featuring multimodal AI issue recognition (text + voice + images), smart least-loaded officer routing, conditional multi-department coordination, SLA escalation sweeps, and zero-PII public transparency.

> **Honest Prototype Notice:** This application runs out-of-the-box with **synthetic demo data**, a **local `scikit-learn` TF-IDF + LogisticRegression engine** (`analysis_mode: "local_ml"`, `vision_mode: "fallback"`), and clearly labeled **Demo OTP banners**. It is **not** connected to live government portals, SMS gateways, or external computer vision APIs unless you configure optional keys in `.env`.

---

## Tech Stack

- **Frontend (`/frontend`):** React 18, TypeScript (strict), Vite, Tailwind CSS, React Router v6, Lucide React, Recharts, Leaflet (`react-leaflet` + OpenStreetMap).
- **Backend (`/backend`):** Python 3.11+, FastAPI, SQLAlchemy 2.0, Pydantic v2, SQLite default (`DATABASE_URL` env-configurable for PostgreSQL), `bcrypt`, `pyjwt`.
- **Lightweight AI (`/backend/app/ai_engine.py`):** Local `scikit-learn` classifier, cosine similarity + Haversine geo duplicate detection, explainable evidence signals, and optional live LLM/Vision/OCR upgrades.

---

## Quick Start

### 1. Start the Backend (FastAPI + Auto DB Create & Seed)

```powershell
cd backend
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

- Health check: `http://127.0.0.1:8000/api/health`
- Interactive Swagger docs: `http://127.0.0.1:8000/docs`

### 2. Start the Frontend (Vite + React)

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

Open **`http://localhost:5173`**. Vite proxies `/api` requests to `http://127.0.0.1:8000`.

### 3. Run Tests & Production Build

```powershell
# Backend tests (auth, RBAC, AI, multi-dept gate, escalation sweep, zero-PII track)
cd backend
python -m pytest -q

# Frontend strict TypeScript + Vite build
cd frontend
npm.cmd run build
```

---

## Synthetic Demo Accounts

All accounts are seeded securely in SQLite with **bcrypt-hashed passwords** via `app.roster` (auto-runs on backend startup, or run manually: `cd backend; python -m app.roster`).

No credentials are hardcoded in React.

### Citizen & Super Admin

| Role | Login Field | Value | Password | Auto-Redirect |
| :--- | :--- | :--- | :--- | :--- |
| Citizen | Email | `citizen@demo.voxora.in` | `Citizen@123` | `/citizen` |
| Super Admin | Officer ID | `SUP-ADM-001` | `Super@123` | `/gov/admin` |

### All 13 Government Departments (39 Officers + 13 Dept Admins)

Use **Officer ID + Password** on the Government Portal login screen — the app automatically detects role & department from SQLite and redirects to `/gov/dept/<slug>`.

- **Officers password:** `Officer@123`
- **Dept Admin password:** `Admin@123`

| Department | Code | Officer IDs (3 per dept) | Dept Admin ID |
| :--- | :--- | :--- | :--- |
| Water Supply | `WTR` | `WTR-OFF-01`, `WTR-OFF-02`, `WTR-OFF-03` | `WTR-ADM-01` |
| Electricity | `ELC` | `ELC-OFF-01`, `ELC-OFF-02`, `ELC-OFF-03` | `ELC-ADM-01` |
| Roads and Infrastructure | `RDS` | `RDS-OFF-01`, `RDS-OFF-02`, `RDS-OFF-03` | `RDS-ADM-01` |
| Sanitation | `SAN` | `SAN-OFF-01`, `SAN-OFF-02`, `SAN-OFF-03` | `SAN-ADM-01` |
| Healthcare | `HLT` | `HLT-OFF-01`, `HLT-OFF-02`, `HLT-OFF-03` | `HLT-ADM-01` |
| Education | `EDU` | `EDU-OFF-01`, `EDU-OFF-02`, `EDU-OFF-03` | `EDU-ADM-01` |
| Public Safety | `SAF` | `SAF-OFF-01`, `SAF-OFF-02`, `SAF-OFF-03` | `SAF-ADM-01` |
| Municipal Services | `MUN` | `MUN-OFF-01`, `MUN-OFF-02`, `MUN-OFF-03` | `MUN-ADM-01` |
| Agriculture | `AGR` | `AGR-OFF-01`, `AGR-OFF-02`, `AGR-OFF-03` | `AGR-ADM-01` |
| Transportation | `TRN` | `TRN-OFF-01`, `TRN-OFF-02`, `TRN-OFF-03` | `TRN-ADM-01` |
| Pensions and Welfare | `WEL` | `WEL-OFF-01`, `WEL-OFF-02`, `WEL-OFF-03` | `WEL-ADM-01` |
| Corruption | `COR` | `COR-OFF-01`, `COR-OFF-02`, `COR-OFF-03` | `COR-ADM-01` |
| Other Government Services | `OTH` | `OTH-OFF-01`, `OTH-OFF-02`, `OTH-OFF-03` | `OTH-ADM-01` |

---

## Showcase Multi-Department Workflow

Track **`VXR-2026-TS-WTR-0001`** on `/track` or sign in as `officer.water-supply@demo.voxora.in`:

1. **Step 1 — Water Supply (Lead Nodal):** Repair damaged pipeline & stop leakage. Completing this step requires answering **"Mud/water clearance needed? Yes/No"**.
2. **Step 2 — Sanitation (Conditional):** Unlocks to `PENDING` if **Yes**, auto-marked `NOT_REQUIRED` if **No**.
3. **Step 3 — Roads and Infrastructure (Sequential):** Stays `BLOCKED_BY_DEPENDENCY` until Step 1 (and active Step 2) finishes.
4. **Shared Closure Gate:** Attempting to mark the parent ticket `RESOLVED` while any required sub-task is open returns `400 Bad Request` (unless a Dept Admin / Super Admin waives it with a mandatory reason).

---

## Optional Production Upgrades (`.env`)

Copy `.env.example` to `.env` and configure any of the following:

- **PostgreSQL:** Set `DATABASE_URL=postgresql+psycopg://user:pass@host:5432/voxora` (install `psycopg[binary]`).
- **Live LLM & Vision:** Set `LLM_PROVIDER=gemini` (or `openai`), `LLM_API_KEY=...`, and `LLM_MODEL=gemini-2.0-flash`. Switches response flags to `analysis_mode: "live_llm"` / `vision_mode: "live_vision"`.
- **Local OCR:** Install `pytesseract` + the Tesseract binary on your OS. Sets `vision_mode: "ocr_only"`.
- **Real Email OTP / Password Reset:** Set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, and `SMTP_FROM`.
- **Production Auth:** Replace `SECRET_KEY` with a strong random secret and set `DEMO_MODE=false`.
