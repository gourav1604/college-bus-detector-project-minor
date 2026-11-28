# AI-Based College Bus Entry & Exit Monitoring System

**Presented by:** Team HACKSTROM | SISTEC-R Smart Campus  
**Stack:** React, TypeScript, Vite, Tailwind CSS · Python, FastAPI, SQLAlchemy, Alembic, SQLite / PostgreSQL · OpenCV, YOLO11, ByteTrack, EasyOCR

A complete, runnable smart-campus gate monitoring application designed to run smoothly on a student CPU laptop. It detects college buses in gate footage (or optional RTSP streams), tracks temporary IDs across frames, evaluates calibrated virtual-line crossings (`ENTRY` / `EXIT`), reads registration plates via multi-frame OCR, logs timestamped events with evidence frames, supports staff review with an immutable audit trail, and raises explicit rule-based operational alerts.

---

## Core Capabilities

- **Bus Registry**: Create, edit, search, and deactivate buses (`BUS-001`, route, driver, capacity). Enforces unique normalized registration plates (`MP04 AB 1234` == `mp-04ab1234` → `MP04AB1234`, HTTP `409 Conflict` on duplicates).
- **Camera Configuration & Virtual Line Calibration**: Register cameras for recorded videos, synthetic demo clips, or optional RTSP streams (`rtsp://...`). Interactive visual calibrator lets administrators drag the virtual gate line, set/flip the `INSIDE CAMPUS` zone, and tune the hysteresis margin. RTSP credentials are masked (`****`) in all API responses, UI views, and error logs.
- **Detection, Tracking & Crossing Pipeline**:
  - **YOLO11 (`yolo11n.pt`) + EasyOCR** for real campus gate footage.
  - **Synthetic Fixture Mode (`synthetic_fixture`)** using OpenCV + Ultralytics **ByteTrack** + OpenCV template plate OCR on deterministic generated `.mp4` videos so event logic can be demonstrated and tested on any laptop without GPU or pre-downloaded weights.
  - **Hysteresis & Duplicate Suppression**: Deadband margin suppresses boundary jitter; cooldown + spatial/plate tracking recovery prevent duplicate crossings on temporary tracking gaps.
- **Immutable Original OCR & Manual Review Audit Trail**: Unreadable or unmatched plates create `UNKNOWN_NEEDS_REVIEW` events without guessing an identity. Authorized staff can inspect the gate frame and cropped plate ROI, assign the registered bus, confirm unknown, or dismiss false positives—recording every change in `event_audit_logs` while keeping `original_ocr_text` and `original_ocr_confidence` untouched.
- **Rule-Based Alerts (Not AI Predictions)**: Flags `UNKNOWN_VEHICLE`, `LOW_CONFIDENCE_OCR`, `REPEATED_MOVEMENT`, `POSSIBLE_MISSED_EXIT`, and `UNUSUAL_HOURS` with explicit `"Rule-Based"` badges and acknowledge/resolve workflows.
- **Smart-Campus Dashboard & CSV Export**: Overview KPIs, hourly entry/exit activity chart, live campus fleet status (`INSIDE` / `OUTSIDE` / `UNKNOWN`), live monitor bounding boxes/track IDs, searchable/filterable event logs, RFC-4180 CSV export, light/dark themes, and explicit demo-data labeling.
- **Role-Based Access Control (RBAC)**: Bcrypt password hashing + JWT Bearer authentication for `admin` (full configuration & fleet management) and `operator` (monitoring, video jobs, event review, alert handling, CSV export).

---

## Documentation

- [Architecture, Crossing State Machine, Database ER Diagram & PostgreSQL Migration](docs/ARCHITECTURE.md)
- [REST API Reference](docs/API.md)
- [Step-by-Step Demo Walkthrough & Known Limitations](docs/DEMO_GUIDE.md)

---

## Repository Structure

```text
├── .env.example
├── docker-compose.yml
├── docs/
│   ├── ARCHITECTURE.md
│   ├── API.md
│   └── DEMO_GUIDE.md
├── scripts/
│   ├── download_models.py        # Downloads yolo11n.pt and caches EasyOCR models
│   ├── generate_demo_videos.py   # Generates deterministic synthetic gate MP4 demo clip
│   └── run_e2e.py                # Starts backend+frontend and runs Playwright E2E cleanly
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt          # Pinned compatible dependencies
│   ├── alembic.ini & alembic/    # Database schema migrations
│   ├── app/
│   │   ├── main.py               # FastAPI app, lifespan, evidence endpoint
│   │   ├── config.py, database.py, models.py, schemas.py, security.py, seed.py
│   │   ├── routers/              # auth, buses, cameras, jobs, events, alerts, dashboard, settings
│   │   └── services/             # detector, tracker, geometry, ocr, event_engine, alerts_engine, video_processor
│   └── tests/                    # Pytest unit, pipeline, failure-case & expected fixture tests
└── frontend/
    ├── Dockerfile & nginx.conf
    ├── package.json
    ├── src/
    │   ├── api/, context/, components/
    │   ├── pages/                # Overview, LiveMonitor, BusRegistry, EventLogs, Cameras, Alerts, Settings, Login
    │   └── __tests__/            # Vitest component & unit tests
    └── e2e/                      # Playwright full workflow E2E test
```

---

## Hardware Requirements & Licensing

- **Minimum Laptop Spec**: 64-bit Windows 10/11 or Linux, 4-core CPU, 8 GB RAM, ~2 GB free disk space (no GPU required).
- **Recommended for Real HD CCTV**: 16 GB RAM or NVIDIA CUDA GPU for higher real-time RTSP throughput.
- **Dependency Licenses**:
  - **Ultralytics YOLO11**: AGPL-3.0 (commercial enterprise license required from Ultralytics for closed-source commercial distribution).
  - **EasyOCR**: Apache-2.0.
  - **OpenCV, FastAPI, React, Tailwind CSS, SQLAlchemy**: Apache-2.0 / MIT.

---

## Setup & Startup Instructions

### 1. Environment Configuration
Copy `.env.example` to `.env` and update `JWT_SECRET_KEY` before any non-local deployment:
```bash
cp .env.example .env
```

### 2A. Native Setup — Windows (PowerShell)

```powershell
# 1. Backend virtual environment & dependencies
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

# 2. Apply database migrations
cd backend
.\.venv\Scripts\alembic.exe upgrade head
cd ..

# 3. (Optional) Download YOLO11n + EasyOCR weights for real CCTV footage
backend\.venv\Scripts\python.exe scripts\download_models.py --with-ocr

# 4. Generate deterministic sample gate MP4 clip
backend\.venv\Scripts\python.exe scripts\generate_demo_videos.py

# 5. Install frontend dependencies
cd frontend
npm install
cd ..
```

Run in two terminals:
```powershell
# Terminal 1 (Backend on http://127.0.0.1:8000)
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Terminal 2 (Frontend on http://127.0.0.1:5173)
cd frontend
npm run dev
```

### 2B. Native Setup — Linux / macOS

```bash
python3 -m venv backend/.venv
source backend/.venv/bin/activate
pip install -r backend/requirements.txt

cd backend && alembic upgrade head && cd ..
python scripts/generate_demo_videos.py
# Optional for real footage: python scripts/download_models.py --with-ocr

cd frontend && npm install && cd ..

# Terminal 1:
cd backend && ../.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
# Terminal 2:
cd frontend && npm run dev
```

### 2C. Docker Compose

```bash
cp .env.example .env
docker compose up --build
```
- Frontend Dashboard: `http://localhost:8080`
- Backend API Docs: `http://localhost:8000/docs`
- To use PostgreSQL instead of SQLite: `docker compose --profile postgres up --build` (and set `DATABASE_URL` in `.env` per `docs/ARCHITECTURE.md`).

### Default Development Accounts
- **Administrator**: `admin` / `Admin@12345`
- **Security Operator**: `operator` / `Operator@12345`

---

## Testing & Verification

### 1. Backend Pytest Suite
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```
Covers: authentication & RBAC, bus CRUD & duplicate normalized plate rejection (`409`), virtual-line crossing geometry (both directions, angled line, no-crossing, jitter hysteresis), ByteTrack interruption recovery & duplicate suppression, OCR normalization & immutable review audit logs, deterministic MP4 video job processing against `tests/fixtures/expected_events.json`, job cancellation, invalid video uploads, missing YOLO weights failure handling, unavailable RTSP failure + credential masking, safe database error handling, rule-based alerts, dashboard KPIs, and CSV export.

### 2. Frontend Build & Vitest Unit Tests
```powershell
cd frontend
npm run build
npm test
```

### 3. Playwright End-to-End Workflow Test
```powershell
backend\.venv\Scripts\python.exe scripts\run_e2e.py
```
Exercises the complete user journey in Chromium: login → register buses → configure camera & virtual line → generate & process sample MP4 video → verify crossing events & immutable OCR modal → export filtered CSV → verify overview KPIs.

---

## Troubleshooting

- **Job fails with `YOLO11 weights not found`**: Either run `python scripts/download_models.py --with-ocr` to download `yolo11n.pt` + EasyOCR models, or choose **Synthetic Fixture** mode in Live Monitor when testing logic offline without weights.
- **RTSP stream fails to connect**: Confirm the camera IP, port (`554`), and firewall rules from your host machine; use **Test RTSP Stream** on the Cameras page. Note that credentials are always masked in logs/UI.
- **SQLite `database is locked`**: Ensure only one Uvicorn worker process runs against SQLite (`--workers 1`), or migrate to PostgreSQL for multi-worker concurrency (`docs/ARCHITECTURE.md`).
- **Playwright fails with missing browser**: Run `cd frontend && npx playwright install chromium`.

---

## Known Limitations

1. Real-world OCR accuracy depends heavily on plate legibility, illumination, camera angle, glare, motion blur, and pixel resolution over the plate area.
2. No campus CCTV stream or labeled campus video dataset is bundled; CCTV access and real footage must be supplied by the campus operator.
3. The synthetic `.mp4` fixture and OpenCV proxy detector validate tracking, geometry, deduplication, and persistence workflows only—they do **not** establish real-world detection accuracy on natural CCTV footage.
4. Face recognition and biometric tracking are intentionally omitted for campus privacy compliance.
