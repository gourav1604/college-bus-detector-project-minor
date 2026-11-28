"""Initial smart campus bus monitoring schema

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-11-27
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("full_name", sa.String(length=128), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_users_id", "users", ["id"])
    op.create_index("ix_users_username", "users", ["username"], unique=True)

    op.create_table(
        "buses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("bus_code", sa.String(length=32), nullable=False),
        sa.Column("registration_number", sa.String(length=40), nullable=False),
        sa.Column("normalized_plate", sa.String(length=32), nullable=False),
        sa.Column("route_name", sa.String(length=160), nullable=False),
        sa.Column("driver_name", sa.String(length=100), nullable=True),
        sa.Column("capacity", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_buses_id", "buses", ["id"])
    op.create_index("ix_buses_bus_code", "buses", ["bus_code"], unique=True)
    op.create_index("ix_buses_normalized_plate", "buses", ["normalized_plate"], unique=True)

    op.create_table(
        "cameras",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("camera_code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("gate_location", sa.String(length=160), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("source_uri", sa.String(length=512), nullable=True),
        sa.Column("line_x1", sa.Float(), nullable=False),
        sa.Column("line_y1", sa.Float(), nullable=False),
        sa.Column("line_x2", sa.Float(), nullable=False),
        sa.Column("line_y2", sa.Float(), nullable=False),
        sa.Column("inside_ref_x", sa.Float(), nullable=False),
        sa.Column("inside_ref_y", sa.Float(), nullable=False),
        sa.Column("hysteresis_margin", sa.Float(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("last_preview_path", sa.String(length=512), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_cameras_id", "cameras", ["id"])
    op.create_index("ix_cameras_camera_code", "cameras", ["camera_code"], unique=True)

    op.create_table(
        "video_jobs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("job_uuid", sa.String(length=36), nullable=False),
        sa.Column("camera_id", sa.Integer(), sa.ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("source_label", sa.String(length=255), nullable=False),
        sa.Column("source_path", sa.String(length=512), nullable=False),
        sa.Column("pipeline_mode", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("progress_pct", sa.Float(), nullable=False),
        sa.Column("total_frames", sa.Integer(), nullable=False),
        sa.Column("processed_frames", sa.Integer(), nullable=False),
        sa.Column("processing_fps", sa.Float(), nullable=False),
        sa.Column("detections_count", sa.Integer(), nullable=False),
        sa.Column("events_created_count", sa.Integer(), nullable=False),
        sa.Column("latest_frame_path", sa.String(length=512), nullable=True),
        sa.Column("annotated_video_path", sa.String(length=512), nullable=True),
        sa.Column("live_telemetry_json", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("cancel_requested", sa.Boolean(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_video_jobs_id", "video_jobs", ["id"])
    op.create_index("ix_video_jobs_job_uuid", "video_jobs", ["job_uuid"], unique=True)
    op.create_index("ix_video_jobs_camera_id", "video_jobs", ["camera_id"])
    op.create_index("ix_video_jobs_status", "video_jobs", ["status"])

    op.create_table(
        "gate_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_uuid", sa.String(length=36), nullable=False),
        sa.Column("camera_id", sa.Integer(), sa.ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("video_jobs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("bus_id", sa.Integer(), sa.ForeignKey("buses.id", ondelete="SET NULL"), nullable=True),
        sa.Column("direction", sa.String(length=16), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("temp_track_id", sa.Integer(), nullable=True),
        sa.Column("frame_number", sa.Integer(), nullable=True),
        sa.Column("original_ocr_text", sa.String(length=64), nullable=True),
        sa.Column("original_ocr_normalized", sa.String(length=64), nullable=True),
        sa.Column("original_ocr_confidence", sa.Float(), nullable=False),
        sa.Column("resolved_plate_text", sa.String(length=64), nullable=True),
        sa.Column("match_method", sa.String(length=32), nullable=False),
        sa.Column("review_status", sa.String(length=32), nullable=False),
        sa.Column("data_source", sa.String(length=32), nullable=False),
        sa.Column("frame_evidence_path", sa.String(length=512), nullable=True),
        sa.Column("plate_evidence_path", sa.String(length=512), nullable=True),
        sa.Column("duplicate_suppressed_count", sa.Integer(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "camera_id",
            "job_id",
            "temp_track_id",
            "direction",
            "frame_number",
            name="uq_gate_event_track_frame",
        ),
    )
    op.create_index("ix_gate_events_id", "gate_events", ["id"])
    op.create_index("ix_gate_events_event_uuid", "gate_events", ["event_uuid"], unique=True)
    op.create_index("ix_gate_events_camera_id", "gate_events", ["camera_id"])
    op.create_index("ix_gate_events_job_id", "gate_events", ["job_id"])
    op.create_index("ix_gate_events_bus_id", "gate_events", ["bus_id"])
    op.create_index("ix_gate_events_direction", "gate_events", ["direction"])
    op.create_index("ix_gate_events_occurred_at", "gate_events", ["occurred_at"])
    op.create_index("ix_gate_events_resolved_plate_text", "gate_events", ["resolved_plate_text"])
    op.create_index("ix_gate_events_review_status", "gate_events", ["review_status"])
    op.create_index("ix_gate_events_data_source", "gate_events", ["data_source"])

    op.create_table(
        "event_audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_id", sa.Integer(), sa.ForeignKey("gate_events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("actor_username", sa.String(length=64), nullable=False),
        sa.Column("action", sa.String(length=48), nullable=False),
        sa.Column("previous_bus_id", sa.Integer(), nullable=True),
        sa.Column("new_bus_id", sa.Integer(), nullable=True),
        sa.Column("previous_plate", sa.String(length=64), nullable=True),
        sa.Column("new_plate", sa.String(length=64), nullable=True),
        sa.Column("previous_direction", sa.String(length=16), nullable=True),
        sa.Column("new_direction", sa.String(length=16), nullable=True),
        sa.Column("previous_review_status", sa.String(length=32), nullable=True),
        sa.Column("new_review_status", sa.String(length=32), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_event_audit_logs_id", "event_audit_logs", ["id"])
    op.create_index("ix_event_audit_logs_event_id", "event_audit_logs", ["event_id"])

    op.create_table(
        "alerts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("rule_code", sa.String(length=48), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("is_rule_based", sa.Boolean(), nullable=False),
        sa.Column("bus_id", sa.Integer(), sa.ForeignKey("buses.id", ondelete="SET NULL"), nullable=True),
        sa.Column("camera_id", sa.Integer(), sa.ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True),
        sa.Column("event_id", sa.Integer(), sa.ForeignKey("gate_events.id", ondelete="CASCADE"), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("acknowledged_by", sa.String(length=64), nullable=True),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_alerts_id", "alerts", ["id"])
    op.create_index("ix_alerts_rule_code", "alerts", ["rule_code"])
    op.create_index("ix_alerts_status", "alerts", ["status"])
    op.create_index("ix_alerts_created_at", "alerts", ["created_at"])

    op.create_table(
        "system_settings",
        sa.Column("key", sa.String(length=64), primary_key=True),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("system_settings")
    op.drop_table("alerts")
    op.drop_table("event_audit_logs")
    op.drop_table("gate_events")
    op.drop_table("video_jobs")
    op.drop_table("cameras")
    op.drop_table("buses")
    op.drop_table("users")
