# Saathi — Pune Metro's AI Co-Pilot (Every Ride Rewarded)

**Live Demo URL:** https://saathi-582487289456.asia-south1.run.app  
**Repository:** https://github.com/Hubcodee/Build-with-Gemini-Metro_edition  
**Event:** Build with Gemini: Pune Metro Edition (GDG Pune) — Track: Urban Mobility

---

## What Saathi Does
Saathi is a voice-first, offline-ready Progressive Web App (PWA) built with **Google Gemini** and **Google Cloud Run** for Pune Metro's **Pink (Line 3)**, **Purple**, and **Aqua** lines:

1. **Saathi Live (Point & Ask)** — Point your camera at a metro route map, exit board, or ticket machine and ask by voice in **Marathi, Hindi, or English** (`/api/ask` push-to-talk + `/ws/live` Gemini Live API proxy with barge-in interrupt, natural human-like pauses, and audio Pause/Resume/Stop controls).
2. **Offline Proof-of-Ride** — On-device `DeviceMotion` accelerometer stop counter + timetable fusion + **Replay Train Trace** mode for indoor demos (`frontend/stop-detector.js`), paired with **Gemini Vision structured ticket verification** (`/api/verify`) and IndexedDB offline sync (`/api/sync`).
3. **Rider Modes & Safety (Aaji, Ladies, Student & Tourism)** —
   - **Aaji Mode**: Large text, high contrast, and lift/escalator exit priority.
   - **Ladies Mode**: Ladies Coach 1 guidance, women-only Metro Pool, and 1-tap Live Trip Status share.
   - **Student Mode & Parent SOS Tracking**: 30% student pass guidance, live station tracking link (`/track/{session_id}`), and 1-tap SOS Alert (`/api/safety/track`).
   - **Tourism Mode**: Select popular Pune landmarks (*Shaniwar Wada*, *Dagadusheth Temple*, *FC Road*, *Aga Khan Palace*, *Saras Baug*, etc.) with GPS nearest-station detection, Metro route suggestions, and recommended cafes, restaurants & sights along the route (`/api/tourism/plan`).
4. **Green Miles** — Calculates avoided CO₂ using cited India transport emission factors (`backend/data/emission_factors.json`) and awards Green Miles with bonuses for off-peak travel, pooled last-mile rides, and streaks (`/api/miles`).
5. **Last-Mile Agent & Metro Pool** — Gemini function-calling agent (with optional Google Maps grounding) compares PMPML feeders, Rapido auto feeders, Metro Pool, solo auto, and walking (`/api/plan`), while semantic destination clustering matches co-riders into shared autos (`/api/pool/join`).
6. **Role-Based Auth & Employer ESG / Operator Insights** — Commuter Mobile + OTP login (`/api/auth/otp/request`, `/api/auth/otp/verify`) and Admin login (`/api/auth/admin/login`) gating k-anonymized (`k ≥ 5`) Commute Carbon Reports and unmet feeder demand insights (`/api/insights`).

---

## Architecture
- **Frontend (`frontend/`)**: Zero-build Vanilla JS PWA, Service Worker (`sw.js`), IndexedDB offline queue (`db.js`), and accelerometer stop counter (`stop-detector.js`).
- **Backend (`backend/`)**: Python 3.12 + FastAPI + `google-genai` SDK + SQLite (`saathi.db`) serving both `/api/*` + `/ws/live` and the static PWA on `/`.
- **Cloud**: Google Cloud Run (`asia-south1`) + Cloud Build + Secret Manager (`GEMINI_API_KEY`).

---

## Run Locally

```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r backend/requirements.txt

# 3. Configure environment (never commit .env)
Copy-Item .env.example .env
# Edit .env and set GEMINI_API_KEY, GEMINI_MODEL, GEMINI_LIVE_MODEL

# 4. Start server
uvicorn backend.main:app --reload --port 8080
```
Open `http://localhost:8080` (or `http://localhost:8080/healthz`).

---

## Deploy to Google Cloud Run (Single Live HTTPS URL)

> Confirm the active `GEMINI_MODEL` and `GEMINI_LIVE_MODEL` IDs in Google AI Studio before deploying. Both are environment-configurable in Cloud Run without rebuilding the container.

```bash
# One-time setup
gcloud services enable run.googleapis.com cloudbuild.googleapis.com \
    artifactregistry.googleapis.com secretmanager.googleapis.com

printf '%s' "$GEMINI_API_KEY" | gcloud secrets create gemini-key --data-file=-

# Deploy (builds root Dockerfile containing both backend/ and frontend/)
gcloud run deploy saathi \
  --source . \
  --region asia-south1 \
  --allow-unauthenticated \
  --min-instances 1 \
  --set-secrets GEMINI_API_KEY=gemini-key:latest \
  --set-env-vars GEMINI_MODEL=gemini-2.5-flash,GEMINI_LIVE_MODEL=gemini-2.5-flash-native-audio-preview-12-2025
```

---

## Data Sources & Citations
- **Station lists & fare slabs**: Maha Metro (Purple & Aqua lines) and Puneri Metro Line 3 (Pink Line: Maan/Hinjawadi to Civil Court). Coordinates, exit gate labels, and feeder frequencies marked `verified_by_hand: false` / `coords_verified: false` should be double-checked on-site.
- **Emission factors (`backend/data/emission_factors.json`)**:
  - India GHG Program (WRI India, CII, TERI) — *India Specific Road Transport Emission Factors v1.0* (petrol hatchback ~0.130–0.140 kg CO₂/km; CNG auto ~0.108 kg CO₂/km; petrol two-wheeler ~0.032–0.052 kg CO₂/km; intracity bus 0.015161 kg CO₂/pkm).
  - Indian Metro Rail LCA benchmark (~0.025 kg CO₂e/passenger-km).

---

## Team
- **Sumer Khatri**
- **Ansh Shrivas**
- **Bhavna Latare**
- **Subham Gupta**
