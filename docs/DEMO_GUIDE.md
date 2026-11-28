# Demonstration & Verification Guide

**Project:** AI-Based College Bus Entry & Exit Monitoring System  
**Team:** Team HACKSTROM | SISTEC-R Smart Campus

---

## 1. Prerequisites & Environment

1. **Python 3.11–3.13** (tested on Python 3.13.15, CPU-only laptop; GPU optional).
2. **Node.js 20+** and **npm 10+** (tested on Node v22.20.0).
3. **Optional Model Weights** (for real campus CCTV / real-world footage):
   ```bash
   backend\.venv\Scripts\python.exe scripts\download_models.py --with-ocr
   ```
   If you do not have real CCTV footage or downloaded weights during an offline demo, use the built-in **Synthetic Fixture** mode (`synthetic_fixture`), which generates a real `.mp4` video and processes it frame-by-frame through OpenCV, Ultralytics ByteTrack, Virtual Line Geometry, and OpenCV plate OCR.

---

## 2. Starting the Application Locally (Windows PowerShell)

### Terminal 1 — Backend (FastAPI + SQLite)
```powershell
cd backend
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Terminal 2 — Frontend (React + Vite)
```powershell
cd frontend
npm run dev
```

Open `http://127.0.0.1:5173` in your browser.

---

## 3. Step-by-Step Live Demonstration Walkthrough

### Step 1: Sign In & Role Separation (RBAC)
- **Administrator**: `admin` / `Admin@12345`
- **Security Operator**: `operator` / `Operator@12345`
- Sign in as `admin` first to register buses and calibrate cameras.

### Step 2: Inspect or Register Fleet Buses (`Bus Registry`)
- Note the pre-seeded sample buses (`BUS-001` `MP04 AB 1234`, `BUS-002` `MP04 CB 2468`, etc.) or register a new bus.
- Try registering a duplicate plate like `mp-04 ab 1234` (with lowercase/hyphens) to demonstrate unique normalized registration enforcement (`409 Conflict`).

### Step 3: Calibrate Virtual Gate Line (`Cameras`)
- Select `CAM-GATE-01`.
- Drag the teal virtual gate line endpoints and the green `INSIDE CAMPUS` marker, or click **Flip Inside / Outside**.
- Adjust the hysteresis margin slider (prevents jitter false crossings) and click **Save Calibration**.
- Note that any RTSP URL entered for IP CCTV cameras has its password masked (`rtsp://user:****@host:554/stream`) in all UI views and logs.

### Step 4: Process Gate Video (`Live Monitor`)
- Switch to **Live Monitor** and select `CAM-GATE-01`.
- Either upload a real `.mp4`/`.avi`/`.mov` gate video OR click **Generate Synthetic Gate Demo MP4** to create a deterministic test video.
- Select the pipeline mode:
  - `Synthetic Fixture` (validates tracking, virtual line crossing, and event rules offline on CPU)
  - `YOLO11 + EasyOCR` (runs full YOLO11 bus detection + EasyOCR on real footage after running `download_models.py`)
- Click **Start Detection** and observe live progress, FPS, bounding boxes, temporary track IDs (`T-1`, `T-2`), and crossing direction notifications (`ENTRY` / `EXIT`).

### Step 5: Review Events, Immutable OCR & Audit Trail (`Event Logs`)
- Open **Event Logs** and filter by date, bus, direction, camera, review status, or data source (`VIDEO_PIPELINE` / `SYNTHETIC_FIXTURE` vs `DEMO_SEED`).
- Click **Review** on any `Unknown / Review` event:
  - Inspect the saved annotated gate frame and cropped plate ROI.
  - Notice **Original OCR (Immutable)** is preserved even after manual correction.
  - Assign the event to a registered bus and verify the **Audit Trail** logs the actor, timestamp, and before/after values.
- Click **Export Filtered CSV** to download an Excel-ready CSV report.

### Step 6: Inspect Rule-Based Alerts (`Alerts`)
- Open **Alerts** and review flagged events (`UNKNOWN_VEHICLE`, `REPEATED_MOVEMENT`, `POSSIBLE_MISSED_EXIT`, `UNUSUAL_HOURS`).
- Note the explicit badge confirming these are **deterministic rule-based heuristics**, not AI predictions.
- Acknowledge or resolve an alert with a verification note.

---

## 4. Known Limitations

- **OCR Environmental Sensitivity**: Real-world license plate OCR accuracy depends heavily on plate visibility, camera angle, lighting/glare, motion blur, and pixel resolution over the plate region.
- **CPU Inference Throughput**: Running YOLO11n + EasyOCR on a CPU-only laptop processes several frames per second (`FRAME_STRIDE=2` helps throughput), which is suitable for recorded video analysis and low-FPS gate streams; multi-camera real-time HD RTSP streams benefit from GPU acceleration.
- **Synthetic Fixture Scope**: The built-in synthetic MP4 fixture and OpenCV color/template proxy validate tracking, crossing geometry, deduplication, and persistence logic only—they do **not** establish real-world CCTV detection accuracy.
- **No Biometrics**: The system intentionally excludes driver/passenger face detection or recognition.
