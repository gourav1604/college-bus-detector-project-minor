from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(128), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="operator")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Bus(Base):
    __tablename__ = "buses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    bus_code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    registration_number: Mapped[str] = mapped_column(String(40), nullable=False)
    normalized_plate: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    route_name: Mapped[str] = mapped_column(String(160), nullable=False)
    driver_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    events: Mapped[list[GateEvent]] = relationship("GateEvent", back_populates="bus")


class Camera(Base):
    __tablename__ = "cameras"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    camera_code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    gate_location: Mapped[str] = mapped_column(String(160), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="RECORDED_VIDEO")
    source_uri: Mapped[str | None] = mapped_column(String(512), nullable=True)

    # Normalized virtual line coordinates in [0.0, 1.0]
    line_x1: Mapped[float] = mapped_column(Float, nullable=False, default=0.10)
    line_y1: Mapped[float] = mapped_column(Float, nullable=False, default=0.55)
    line_x2: Mapped[float] = mapped_column(Float, nullable=False, default=0.90)
    line_y2: Mapped[float] = mapped_column(Float, nullable=False, default=0.55)
    # Reference point indicating which side of the line corresponds to INSIDE CAMPUS
    inside_ref_x: Mapped[float] = mapped_column(Float, nullable=False, default=0.50)
    inside_ref_y: Mapped[float] = mapped_column(Float, nullable=False, default=0.85)
    hysteresis_margin: Mapped[float] = mapped_column(Float, nullable=False, default=0.025)

    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="READY")
    last_preview_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    jobs: Mapped[list[VideoJob]] = relationship("VideoJob", back_populates="camera", cascade="all, delete-orphan")
    events: Mapped[list[GateEvent]] = relationship("GateEvent", back_populates="camera", cascade="all, delete-orphan")


class VideoJob(Base):
    __tablename__ = "video_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    job_uuid: Mapped[str] = mapped_column(String(36), unique=True, index=True, nullable=False)
    camera_id: Mapped[int] = mapped_column(Integer, ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False, index=True)
    created_by_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_label: Mapped[str] = mapped_column(String(255), nullable=False)
    source_path: Mapped[str] = mapped_column(String(512), nullable=False)
    pipeline_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="auto")

    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING", index=True)
    progress_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_frames: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processed_frames: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processing_fps: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    detections_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    events_created_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    latest_frame_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    annotated_video_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    live_telemetry_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    camera: Mapped[Camera] = relationship("Camera", back_populates="jobs")


class GateEvent(Base):
    __tablename__ = "gate_events"
    __table_args__ = (
        UniqueConstraint(
            "camera_id",
            "job_id",
            "temp_track_id",
            "direction",
            "frame_number",
            name="uq_gate_event_track_frame",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    event_uuid: Mapped[str] = mapped_column(String(36), unique=True, index=True, nullable=False)
    camera_id: Mapped[int] = mapped_column(Integer, ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False, index=True)
    job_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("video_jobs.id", ondelete="SET NULL"), nullable=True, index=True)
    bus_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("buses.id", ondelete="SET NULL"), nullable=True, index=True)

    direction: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    temp_track_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    frame_number: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Immutable original OCR telemetry (never overwritten during manual review)
    original_ocr_text: Mapped[str | None] = mapped_column(String(64), nullable=True)
    original_ocr_normalized: Mapped[str | None] = mapped_column(String(64), nullable=True)
    original_ocr_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    # Current resolved identity after matching or staff review
    resolved_plate_text: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    match_method: Mapped[str] = mapped_column(String(32), nullable=False, default="UNMATCHED")
    review_status: Mapped[str] = mapped_column(String(32), nullable=False, default="UNKNOWN_NEEDS_REVIEW", index=True)
    data_source: Mapped[str] = mapped_column(String(32), nullable=False, default="VIDEO_PIPELINE", index=True)

    frame_evidence_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    plate_evidence_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    duplicate_suppressed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    camera: Mapped[Camera] = relationship("Camera", back_populates="events")
    bus: Mapped[Bus | None] = relationship("Bus", back_populates="events")
    audit_logs: Mapped[list[EventAuditLog]] = relationship(
        "EventAuditLog", back_populates="event", cascade="all, delete-orphan", order_by="EventAuditLog.created_at.desc()"
    )


class EventAuditLog(Base):
    __tablename__ = "event_audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    event_id: Mapped[int] = mapped_column(Integer, ForeignKey("gate_events.id", ondelete="CASCADE"), nullable=False, index=True)
    actor_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_username: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(48), nullable=False)

    previous_bus_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    new_bus_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    previous_plate: Mapped[str | None] = mapped_column(String(64), nullable=True)
    new_plate: Mapped[str | None] = mapped_column(String(64), nullable=True)
    previous_direction: Mapped[str | None] = mapped_column(String(16), nullable=True)
    new_direction: Mapped[str | None] = mapped_column(String(16), nullable=True)
    previous_review_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    new_review_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    event: Mapped[GateEvent] = relationship("GateEvent", back_populates="audit_logs")


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    rule_code: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="MEDIUM")
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_rule_based: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    bus_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("buses.id", ondelete="SET NULL"), nullable=True)
    camera_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True)
    event_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("gate_events.id", ondelete="CASCADE"), nullable=True)

    status: Mapped[str] = mapped_column(String(24), nullable=False, default="OPEN", index=True)
    acknowledged_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class SystemSetting(Base):
    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
