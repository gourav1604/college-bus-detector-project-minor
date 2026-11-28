from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ---------------------------------------------------------------------------
# Auth & Users
# ---------------------------------------------------------------------------
class LoginRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)
    password: str = Field(..., min_length=4, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    full_name: str
    role: Literal["admin", "operator"]
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    full_name: str = Field(..., min_length=2, max_length=128)
    role: Literal["admin", "operator"] = "operator"
    password: str = Field(..., min_length=6, max_length=128)


class UserUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=128)
    role: Optional[Literal["admin", "operator"]] = None
    is_active: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=6, max_length=128)


# ---------------------------------------------------------------------------
# Bus Registry
# ---------------------------------------------------------------------------
class BusCreate(BaseModel):
    bus_code: str = Field(..., min_length=2, max_length=32, examples=["BUS-001"])
    registration_number: str = Field(..., min_length=4, max_length=40, examples=["MP04 AB 1234"])
    route_name: str = Field(..., min_length=2, max_length=160)
    driver_name: Optional[str] = Field(default=None, max_length=100)
    capacity: Optional[int] = Field(default=None, ge=1, le=150)
    is_active: bool = True
    notes: Optional[str] = None

    @field_validator("bus_code")
    @classmethod
    def clean_bus_code(cls, v: str) -> str:
        return v.strip().upper()


class BusUpdate(BaseModel):
    bus_code: Optional[str] = Field(default=None, min_length=2, max_length=32)
    registration_number: Optional[str] = Field(default=None, min_length=4, max_length=40)
    route_name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    driver_name: Optional[str] = Field(default=None, max_length=100)
    capacity: Optional[int] = Field(default=None, ge=1, le=150)
    is_active: Optional[bool] = None
    notes: Optional[str] = None

    @field_validator("bus_code")
    @classmethod
    def clean_bus_code(cls, v: Optional[str]) -> Optional[str]:
        return v.strip().upper() if v is not None else None


class BusOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    bus_code: str
    registration_number: str
    normalized_plate: str
    route_name: str
    driver_name: Optional[str]
    capacity: Optional[int]
    is_active: bool
    notes: Optional[str]
    current_status: Literal["INSIDE", "OUTSIDE", "UNKNOWN"] = "UNKNOWN"
    last_event_at: Optional[datetime] = None
    last_camera_name: Optional[str] = None
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Cameras & Virtual Line Calibration
# ---------------------------------------------------------------------------
class CameraCalibration(BaseModel):
    line_x1: float = Field(..., ge=0.0, le=1.0)
    line_y1: float = Field(..., ge=0.0, le=1.0)
    line_x2: float = Field(..., ge=0.0, le=1.0)
    line_y2: float = Field(..., ge=0.0, le=1.0)
    inside_ref_x: float = Field(..., ge=0.0, le=1.0)
    inside_ref_y: float = Field(..., ge=0.0, le=1.0)
    hysteresis_margin: float = Field(default=0.025, ge=0.002, le=0.25)


class CameraCreate(BaseModel):
    camera_code: str = Field(..., min_length=2, max_length=32, examples=["CAM-GATE-01"])
    name: str = Field(..., min_length=2, max_length=120)
    gate_location: str = Field(..., min_length=2, max_length=160)
    source_type: Literal["RECORDED_VIDEO", "RTSP", "SYNTHETIC_DEMO"] = "RECORDED_VIDEO"
    source_uri: Optional[str] = None
    line_x1: float = Field(default=0.10, ge=0.0, le=1.0)
    line_y1: float = Field(default=0.55, ge=0.0, le=1.0)
    line_x2: float = Field(default=0.90, ge=0.0, le=1.0)
    line_y2: float = Field(default=0.55, ge=0.0, le=1.0)
    inside_ref_x: float = Field(default=0.50, ge=0.0, le=1.0)
    inside_ref_y: float = Field(default=0.85, ge=0.0, le=1.0)
    hysteresis_margin: float = Field(default=0.025, ge=0.002, le=0.25)
    is_active: bool = True

    @field_validator("camera_code")
    @classmethod
    def clean_code(cls, v: str) -> str:
        return v.strip().upper()


class CameraUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    gate_location: Optional[str] = Field(default=None, min_length=2, max_length=160)
    source_type: Optional[Literal["RECORDED_VIDEO", "RTSP", "SYNTHETIC_DEMO"]] = None
    source_uri: Optional[str] = None
    line_x1: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    line_y1: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    line_x2: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    line_y2: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    inside_ref_x: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    inside_ref_y: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    hysteresis_margin: Optional[float] = Field(default=None, ge=0.002, le=0.25)
    is_active: Optional[bool] = None


class CameraOut(BaseModel):
    id: int
    camera_code: str
    name: str
    gate_location: str
    source_type: str
    masked_source_uri: Optional[str] = None
    has_source_configured: bool = False
    line_x1: float
    line_y1: float
    line_x2: float
    line_y2: float
    inside_ref_x: float
    inside_ref_y: float
    hysteresis_margin: float
    is_active: bool
    status: str
    preview_url: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class RtspTestRequest(BaseModel):
    rtsp_url: Optional[str] = None


class RtspTestResponse(BaseModel):
    reachable: bool
    masked_url: Optional[str] = None
    message: str


# ---------------------------------------------------------------------------
# Video Processing Jobs
# ---------------------------------------------------------------------------
class JobStartRequest(BaseModel):
    camera_id: int
    pipeline_mode: Literal["auto", "yolo_easyocr", "synthetic_fixture"] = "auto"
    rtsp_url: Optional[str] = None
    max_frames: Optional[int] = Field(default=None, ge=10, le=20000)


class JobOut(BaseModel):
    id: int
    job_uuid: str
    camera_id: int
    camera_name: Optional[str] = None
    source_type: str
    source_label: str
    pipeline_mode: str
    status: str
    progress_pct: float
    total_frames: int
    processed_frames: int
    processing_fps: float
    detections_count: int
    events_created_count: int
    latest_frame_url: Optional[str] = None
    annotated_video_url: Optional[str] = None
    live_telemetry: Optional[dict[str, Any]] = None
    error_message: Optional[str] = None
    cancel_requested: bool
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime


# ---------------------------------------------------------------------------
# Gate Events & Audit Trail
# ---------------------------------------------------------------------------
class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_id: int
    actor_username: str
    action: str
    previous_bus_id: Optional[int]
    new_bus_id: Optional[int]
    previous_plate: Optional[str]
    new_plate: Optional[str]
    previous_direction: Optional[str]
    new_direction: Optional[str]
    previous_review_status: Optional[str]
    new_review_status: Optional[str]
    note: Optional[str]
    created_at: datetime


class GateEventOut(BaseModel):
    id: int
    event_uuid: str
    camera_id: int
    camera_code: Optional[str] = None
    camera_name: Optional[str] = None
    job_id: Optional[int]
    bus_id: Optional[int]
    bus_code: Optional[str] = None
    bus_route: Optional[str] = None
    direction: str
    occurred_at: datetime
    temp_track_id: Optional[int]
    frame_number: Optional[int]
    original_ocr_text: Optional[str]
    original_ocr_normalized: Optional[str]
    original_ocr_confidence: float
    resolved_plate_text: Optional[str]
    match_method: str
    review_status: str
    data_source: str
    frame_evidence_url: Optional[str] = None
    plate_evidence_url: Optional[str] = None
    duplicate_suppressed_count: int
    notes: Optional[str]
    created_at: datetime
    audit_logs: list[AuditLogOut] = []


class EventReviewRequest(BaseModel):
    action: Literal["CORRECT_BUS", "CONFIRM_UNKNOWN", "DISMISS_EVENT"]
    bus_id: Optional[int] = None
    corrected_plate: Optional[str] = Field(default=None, max_length=40)
    direction: Optional[Literal["ENTRY", "EXIT"]] = None
    note: Optional[str] = Field(default=None, max_length=500)


# ---------------------------------------------------------------------------
# Alerts (Rule-Based Only)
# ---------------------------------------------------------------------------
class AlertOut(BaseModel):
    id: int
    rule_code: str
    severity: str
    title: str
    message: str
    is_rule_based: bool
    bus_id: Optional[int]
    bus_code: Optional[str] = None
    camera_id: Optional[int]
    camera_name: Optional[str] = None
    event_id: Optional[int]
    status: str
    acknowledged_by: Optional[str]
    resolution_note: Optional[str]
    created_at: datetime
    updated_at: datetime


class AlertUpdateRequest(BaseModel):
    status: Literal["ACKNOWLEDGED", "RESOLVED"]
    resolution_note: Optional[str] = Field(default=None, max_length=500)


# ---------------------------------------------------------------------------
# Dashboard & Settings
# ---------------------------------------------------------------------------
class HourlyBucket(BaseModel):
    label: str
    entries: int
    exits: int


class DashboardOverviewOut(BaseModel):
    campus_name: str
    today_entries: int
    today_exits: int
    total_active_buses: int
    buses_inside: int
    buses_outside: int
    buses_unknown: int
    pending_review_count: int
    open_alerts_count: int
    demo_records_present: bool
    demo_events_count: int
    real_events_count: int
    hourly_chart: list[HourlyBucket]
    recent_events: list[GateEventOut]
    bus_statuses: list[BusOut]
    cameras: list[CameraOut]


class SettingsOut(BaseModel):
    campus_name: str
    detection_conf_threshold: float
    ocr_min_confidence: float
    duplicate_event_cooldown_sec: int
    line_hysteresis_margin: float
    evidence_retention_days: int
    repeated_movement_window_min: int
    missed_exit_threshold_hours: int
    operating_hour_start: int
    operating_hour_end: int
    diagnostics: dict[str, Any]


class SettingsUpdateRequest(BaseModel):
    campus_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    detection_conf_threshold: Optional[float] = Field(default=None, ge=0.1, le=0.95)
    ocr_min_confidence: Optional[float] = Field(default=None, ge=0.1, le=0.99)
    duplicate_event_cooldown_sec: Optional[int] = Field(default=None, ge=5, le=600)
    line_hysteresis_margin: Optional[float] = Field(default=None, ge=0.005, le=0.2)
    evidence_retention_days: Optional[int] = Field(default=None, ge=1, le=365)
    repeated_movement_window_min: Optional[int] = Field(default=None, ge=1, le=240)
    missed_exit_threshold_hours: Optional[int] = Field(default=None, ge=1, le=72)
    operating_hour_start: Optional[int] = Field(default=None, ge=0, le=23)
    operating_hour_end: Optional[int] = Field(default=None, ge=0, le=23)
