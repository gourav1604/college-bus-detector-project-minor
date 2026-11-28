# Architecture & Database Design

**Project:** AI-Based College Bus Entry & Exit Monitoring System  
**Team:** Team HACKSTROM | SISTEC-R Smart Campus

---

## 1. End-to-End System Architecture

```mermaid
flowchart LR
    subgraph Input["1. Video Input Sources"]
        V1["Recorded MP4 / AVI / MOV"]
        V2["Live IP CCTV / NVR (RTSP)"]
        V3["Synthetic Fixture MP4 (CPU Demo)"]
    end

    subgraph CV["2. Background Computer Vision Worker (ThreadPool)"]
        D["Bus Detection\nYOLO11n (class=5) / Fixture Proxy"]
        T["Multi-Frame Tracking\nUltralytics ByteTrack (temp track_id)"]
        G["Virtual Line Crossing\nSigned Distance + Hysteresis + Cooldown"]
        O["Plate Crop + Multi-Frame OCR\nEasyOCR / Fixture Template OCR"]
        M["Plate Normalization & Registry Match\nExact + Conservative Ambiguity Map"]
    end

    subgraph Core["3. Backend API & Persistence (FastAPI + SQLAlchemy)"]
        API["REST API + RBAC (JWT + bcrypt)"]
        RULES["Rule-Based Alert Engine\n(Unknown, Repeated, Missed Exit, After-Hours)"]
        DB[("SQLite (default)\nor PostgreSQL")]
        EV["Local Evidence Store\n(Frame + Plate Crops, Retention Purge)"]
    end

    subgraph UI["4. Smart Campus Dashboard (React + TypeScript + Tailwind)"]
        OV["Overview & KPIs"]
        LM["Live Monitor + Bounding Boxes"]
        BR["Bus Registry"]
        EL["Event Logs + Review Audit + CSV"]
        CAM["Camera & Virtual Line Calibrator"]
        AL["Rule-Based Alerts"]
        SET["Settings & Diagnostics"]
    end

    V1 & V2 & V3 --> D --> T --> G
    T --> O --> M
    G --> API
    M --> API
    API --> RULES
    API <--> DB
    API <--> EV
    UI <--> API
```

---

## 2. Virtual Line Crossing & Event State Machine

Matching the gate geometry methodology:

1. **Calibrated Line & Inside Reference Point**:
   - Each camera stores normalized coordinates `(line_x1, line_y1) -> (line_x2, line_y2)` and an inside-campus reference point `(inside_ref_x, inside_ref_y)` in `[0.0, 1.0]`.
   - Signed perpendicular distance `d` is oriented so `INSIDE CAMPUS > 0` and `OUTSIDE CAMPUS < 0`.
2. **Jitter Hysteresis (`DEADBAND`)**:
   - Positions within `|d| < hysteresis_margin` (default `0.025`) are classified as `DEADBAND` and do not alter the track's last confirmed zone.
3. **Direction Decision**:
   - `OUTSIDE -> INSIDE` across the gate span emits **`ENTRY`**.
   - `INSIDE -> OUTSIDE` across the gate span emits **`EXIT`**.
4. **Duplicate Suppression & Tracking Interruption Recovery**:
   - ByteTrack `track_buffer=30` preserves `track_id` across brief occlusions.
   - `CrossingEventEngine` maintains per-track cooldown AND a recent-crossings spatial/plate buffer (`duplicate_event_cooldown_sec`, default `30s`) so a re-acquired `track_id` for the same bus cannot create duplicate events.
   - Database constraint `uq_gate_event_track_frame` prevents duplicate inserts on `(camera_id, job_id, temp_track_id, direction, frame_number)`.
5. **Immutable Original OCR + Audit Trail**:
   - `original_ocr_text`, `original_ocr_normalized`, and `original_ocr_confidence` are written once at detection time and **never overwritten**.
   - Staff corrections update `bus_id`, `resolved_plate_text`, and `review_status`, and append a row to `event_audit_logs`.

---

## 3. Database Entity-Relationship Diagram

```mermaid
erDiagram
    users ||--o{ video_jobs : creates
    users ||--o{ event_audit_logs : performs
    cameras ||--o{ video_jobs : runs
    cameras ||--o{ gate_events : captures
    buses ||--o{ gate_events : identifies
    video_jobs ||--o{ gate_events : emits
    gate_events ||--o{ event_audit_logs : records
    gate_events ||--o{ alerts : triggers
    buses ||--o{ alerts : references
    cameras ||--o{ alerts : references

    users {
        int id PK
        string username UK
        string full_name
        string role
        string password_hash
        bool is_active
        datetime created_at
    }

    buses {
        int id PK
        string bus_code UK
        string registration_number
        string normalized_plate UK
        string route_name
        string driver_name
        int capacity
        bool is_active
    }

    cameras {
        int id PK
        string camera_code UK
        string name
        string gate_location
        string source_type
        string source_uri
        float line_x1
        float line_y1
        float line_x2
        float line_y2
        float inside_ref_x
        float inside_ref_y
        float hysteresis_margin
        string status
    }

    video_jobs {
        int id PK
        string job_uuid UK
        int camera_id FK
        string source_type
        string source_label
        string pipeline_mode
        string status
        float progress_pct
        int total_frames
        int processed_frames
        float processing_fps
        int detections_count
        int events_created_count
    }

    gate_events {
        int id PK
        string event_uuid UK
        int camera_id FK
        int job_id FK
        int bus_id FK
        string direction
        datetime occurred_at
        int temp_track_id
        int frame_number
        string original_ocr_text
        string original_ocr_normalized
        float original_ocr_confidence
        string resolved_plate_text
        string match_method
        string review_status
        string data_source
    }

    event_audit_logs {
        int id PK
        int event_id FK
        int actor_user_id FK
        string actor_username
        string action
        int previous_bus_id
        int new_bus_id
        string previous_plate
        string new_plate
        string note
        datetime created_at
    }

    alerts {
        int id PK
        string rule_code
        string severity
        string title
        text message
        bool is_rule_based
        int bus_id FK
        int camera_id FK
        int event_id FK
        string status
    }

    system_settings {
        string key PK
        text value
        datetime updated_at
    }
```

---

## 4. Migrating from SQLite (Default) to PostgreSQL

The backend uses SQLAlchemy 2.x and Alembic migrations compatible with both SQLite and PostgreSQL.

1. Install the PostgreSQL driver inside `backend/.venv`:
   ```bash
   pip install "psycopg[binary]==3.2.4"
   ```
2. Start PostgreSQL (e.g., via Docker Compose `postgres` profile):
   ```bash
   docker compose --profile postgres up -d postgres
   ```
3. Update `.env`:
   ```dotenv
   DATABASE_URL="postgresql+psycopg://bus_user:bus_pass@localhost:5432/bus_monitor"
   ```
4. Apply Alembic migrations against PostgreSQL:
   ```bash
   cd backend
   alembic upgrade head
   ```
5. (Optional) Export rows from existing SQLite `data/bus_monitor.db` or start fresh with bootstrap users created automatically on FastAPI startup.
