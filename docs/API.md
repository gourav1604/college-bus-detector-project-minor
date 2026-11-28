# REST API Reference

Base URL: `http://localhost:8000`  
Interactive Swagger UI: `http://localhost:8000/docs`  
Authentication: Bearer JWT (`Authorization: Bearer <token>`)

---

## Health

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/api/health` | Public | Backend health and configured campus name |

## Authentication & Users (`/api/auth`)

| Method | Endpoint | Role | Description |
|---|---|---|---|
| `POST` | `/api/auth/login` | Public | Exchange `username` + `password` for JWT access token |
| `GET` | `/api/auth/me` | Operator / Admin | Get signed-in user profile & role |
| `GET` | `/api/auth/users` | Admin | List user accounts |
| `POST` | `/api/auth/users` | Admin | Create new `admin` or `operator` account |
| `PATCH` | `/api/auth/users/{user_id}` | Admin | Update role, active flag, name, or password |

## Dashboard (`/api/dashboard`)

| Method | Endpoint | Role | Description |
|---|---|---|---|
| `GET` | `/api/dashboard/overview` | Operator / Admin | Today's entry/exit counts, live campus bus statuses, hourly chart buckets, recent events, camera health, and demo data indicator |

## Bus Registry (`/api/buses`)

| Method | Endpoint | Role | Description |
|---|---|---|---|
| `GET` | `/api/buses` | Operator / Admin | Search (`?search=`), filter (`?is_active=true&campus_status=INSIDE`) |
| `POST` | `/api/buses` | Admin | Register bus; returns `409 Conflict` if `bus_code` or `normalized_plate` already exists |
| `GET` | `/api/buses/{bus_id}` | Operator / Admin | Get single bus with live campus status |
| `PATCH` | `/api/buses/{bus_id}` | Admin | Edit bus details (enforces unique normalized plate) |
| `POST` | `/api/buses/{bus_id}/deactivate` | Admin | Soft-deactivate bus while preserving historical events |
| `POST` | `/api/buses/{bus_id}/activate` | Admin | Reactivate bus |

## Cameras & Calibration (`/api/cameras`)

| Method | Endpoint | Role | Description |
|---|---|---|---|
| `GET` | `/api/cameras` | Operator / Admin | List cameras (RTSP credentials are masked as `****`) |
| `POST` | `/api/cameras` | Admin | Register camera and validate RTSP URL scheme |
| `PATCH` | `/api/cameras/{camera_id}` | Admin | Update camera config and line coordinates |
| `PUT` | `/api/cameras/{camera_id}/calibration` | Admin | Save normalized virtual line (`line_x1..y2`), inside reference point, and hysteresis margin |
| `POST` | `/api/cameras/{camera_id}/upload-video` | Operator / Admin | Multipart upload (`.mp4/.avi/.mov/.mkv`), OpenCV decodability verification, and preview frame capture |
| `POST` | `/api/cameras/{camera_id}/load-sample-video` | Operator / Admin | Generate deterministic synthetic gate MP4 clip on camera |
| `POST` | `/api/cameras/{camera_id}/test-rtsp` | Operator / Admin | Verify RTSP reachability and frame decode (credentials masked in output) |

## Video Processing Jobs (`/api/jobs`)

| Method | Endpoint | Role | Description |
|---|---|---|---|
| `GET` | `/api/jobs` | Operator / Admin | List jobs (`?camera_id=&limit=`) |
| `POST` | `/api/jobs` | Operator / Admin | Launch background CV job (`pipeline_mode`: `synthetic_fixture`, `yolo_easyocr`, or `auto`) |
| `GET` | `/api/jobs/{job_id}` | Operator / Admin | Poll job progress (`progress_pct`, `processing_fps`, `live_telemetry`, `latest_frame_url`, `error_message`) |
| `POST` | `/api/jobs/{job_id}/cancel` | Operator / Admin | Request cooperative cancellation |

## Gate Events & Review (`/api/events`)

| Method | Endpoint | Role | Description |
|---|---|---|---|
| `GET` | `/api/events` | Operator / Admin | Filter by `date_from`, `date_to`, `bus_id`, `camera_id`, `direction`, `review_status`, `data_source`, `search` |
| `GET` | `/api/events/export.csv` | Operator / Admin | Download RFC-4180 CSV matching the active query filters |
| `GET` | `/api/events/{event_id}` | Operator / Admin | Event detail including immutable original OCR and `audit_logs` |
| `POST` | `/api/events/{event_id}/review` | Operator / Admin | `CORRECT_BUS`, `CONFIRM_UNKNOWN`, or `DISMISS_EVENT`; preserves `original_ocr_*` and records `EventAuditLog` |

## Rule-Based Alerts (`/api/alerts`)

| Method | Endpoint | Role | Description |
|---|---|---|---|
| `GET` | `/api/alerts` | Operator / Admin | Filter by `status`, `rule_code`, `severity` (`is_rule_based` is always `true`) |
| `POST` | `/api/alerts/evaluate-missed-exits` | Operator / Admin | Run missed-exit threshold sweep across active buses |
| `PATCH` | `/api/alerts/{alert_id}` | Operator / Admin | Acknowledge or resolve alert with optional security note |

## Settings & Maintenance (`/api/settings`)

| Method | Endpoint | Role | Description |
|---|---|---|---|
| `GET` | `/api/settings` | Operator / Admin | Current thresholds + Python/Torch/CUDA/YOLO/EasyOCR diagnostics |
| `PATCH` | `/api/settings` | Admin | Update thresholds and campus name |
| `POST` | `/api/settings/cleanup-evidence` | Admin | Purge expired evidence images older than `evidence_retention_days` |
| `POST` | `/api/settings/seed-demo` | Admin | Load explicitly labeled `DEMO_SEED` fleet & sample events |
| `POST` | `/api/settings/clear-demo` | Admin | Delete `DEMO_SEED` events while preserving real video-pipeline events |
