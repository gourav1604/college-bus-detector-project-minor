from __future__ import annotations

import json
from typing import Dict, Optional

from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.models import Alert, Bus, Camera, GateEvent, VideoJob
from app.schemas import AlertOut, AuditLogOut, BusOut, CameraOut, GateEventOut, JobOut
from app.security import mask_rtsp_url


def evidence_to_url(rel_path: Optional[str]) -> Optional[str]:
    if not rel_path:
        return None
    normalized = rel_path.replace("\\", "/").lstrip("/")
    if normalized.startswith("evidence/"):
        normalized = normalized[len("evidence/"):]
    return f"/evidence/{normalized}"


def compute_bus_live_map(db: Session) -> Dict[int, tuple[str, Optional[GateEvent]]]:
    """Return latest non-dismissed GateEvent per bus_id so campus status stays consistent across endpoints."""
    events = (
        db.query(GateEvent)
        .filter(GateEvent.bus_id.is_not(None), GateEvent.review_status != "DISMISSED")
        .order_by(desc(GateEvent.occurred_at), desc(GateEvent.id))
        .all()
    )
    latest_by_bus: Dict[int, tuple[str, Optional[GateEvent]]] = {}
    for ev in events:
        if ev.bus_id is None or ev.bus_id in latest_by_bus:
            continue
        status_label = "INSIDE" if ev.direction == "ENTRY" else "OUTSIDE"
        latest_by_bus[ev.bus_id] = (status_label, ev)
    return latest_by_bus


def bus_to_out(bus: Bus, live_entry: Optional[tuple[str, Optional[GateEvent]]] = None) -> BusOut:
    status_label = "UNKNOWN"
    last_event_at = None
    last_camera_name = None
    if live_entry is not None:
        status_label, ev = live_entry
        if ev is not None:
            last_event_at = ev.occurred_at
            last_camera_name = ev.camera.name if ev.camera else None
    return BusOut(
        id=bus.id,
        bus_code=bus.bus_code,
        registration_number=bus.registration_number,
        normalized_plate=bus.normalized_plate,
        route_name=bus.route_name,
        driver_name=bus.driver_name,
        capacity=bus.capacity,
        is_active=bus.is_active,
        notes=bus.notes,
        current_status=status_label,  # type: ignore[arg-type]
        last_event_at=last_event_at,
        last_camera_name=last_camera_name,
        created_at=bus.created_at,
        updated_at=bus.updated_at,
    )


def camera_to_out(camera: Camera) -> CameraOut:
    if camera.source_type == "RTSP":
        masked = mask_rtsp_url(camera.source_uri)
    elif camera.source_uri:
        # Expose only basename for local uploaded files, never full host path
        masked = camera.source_uri.replace("\\", "/").split("/")[-1]
    else:
        masked = None

    return CameraOut(
        id=camera.id,
        camera_code=camera.camera_code,
        name=camera.name,
        gate_location=camera.gate_location,
        source_type=camera.source_type,
        masked_source_uri=masked,
        has_source_configured=bool(camera.source_uri),
        line_x1=camera.line_x1,
        line_y1=camera.line_y1,
        line_x2=camera.line_x2,
        line_y2=camera.line_y2,
        inside_ref_x=camera.inside_ref_x,
        inside_ref_y=camera.inside_ref_y,
        hysteresis_margin=camera.hysteresis_margin,
        is_active=camera.is_active,
        status=camera.status,
        preview_url=evidence_to_url(camera.last_preview_path),
        created_at=camera.created_at,
        updated_at=camera.updated_at,
    )


def job_to_out(job: VideoJob) -> JobOut:
    telemetry = None
    if job.live_telemetry_json:
        try:
            telemetry = json.loads(job.live_telemetry_json)
        except json.JSONDecodeError:
            telemetry = None

    return JobOut(
        id=job.id,
        job_uuid=job.job_uuid,
        camera_id=job.camera_id,
        camera_name=job.camera.name if job.camera else None,
        source_type=job.source_type,
        source_label=job.source_label,
        pipeline_mode=job.pipeline_mode,
        status=job.status,
        progress_pct=round(job.progress_pct, 1),
        total_frames=job.total_frames,
        processed_frames=job.processed_frames,
        processing_fps=round(job.processing_fps, 2),
        detections_count=job.detections_count,
        events_created_count=job.events_created_count,
        latest_frame_url=evidence_to_url(job.latest_frame_path),
        annotated_video_url=evidence_to_url(job.annotated_video_path),
        live_telemetry=telemetry,
        error_message=job.error_message,
        cancel_requested=job.cancel_requested,
        started_at=job.started_at,
        completed_at=job.completed_at,
        created_at=job.created_at,
    )


def event_to_out(ev: GateEvent, include_audit: bool = True) -> GateEventOut:
    audits = [AuditLogOut.model_validate(a) for a in ev.audit_logs] if include_audit else []
    return GateEventOut(
        id=ev.id,
        event_uuid=ev.event_uuid,
        camera_id=ev.camera_id,
        camera_code=ev.camera.camera_code if ev.camera else None,
        camera_name=ev.camera.name if ev.camera else None,
        job_id=ev.job_id,
        bus_id=ev.bus_id,
        bus_code=ev.bus.bus_code if ev.bus else None,
        bus_route=ev.bus.route_name if ev.bus else None,
        direction=ev.direction,
        occurred_at=ev.occurred_at,
        temp_track_id=ev.temp_track_id,
        frame_number=ev.frame_number,
        original_ocr_text=ev.original_ocr_text,
        original_ocr_normalized=ev.original_ocr_normalized,
        original_ocr_confidence=round(ev.original_ocr_confidence, 3),
        resolved_plate_text=ev.resolved_plate_text,
        match_method=ev.match_method,
        review_status=ev.review_status,
        data_source=ev.data_source,
        frame_evidence_url=evidence_to_url(ev.frame_evidence_path),
        plate_evidence_url=evidence_to_url(ev.plate_evidence_path),
        duplicate_suppressed_count=ev.duplicate_suppressed_count,
        notes=ev.notes,
        created_at=ev.created_at,
        audit_logs=audits,
    )


def alert_to_out(alert: Alert, db: Optional[Session] = None) -> AlertOut:
    bus_code = None
    camera_name = None
    if db is not None:
        if alert.bus_id:
            bus = db.get(Bus, alert.bus_id)
            bus_code = bus.bus_code if bus else None
        if alert.camera_id:
            cam = db.get(Camera, alert.camera_id)
            camera_name = cam.name if cam else None
    return AlertOut(
        id=alert.id,
        rule_code=alert.rule_code,
        severity=alert.severity,
        title=alert.title,
        message=alert.message,
        is_rule_based=alert.is_rule_based,
        bus_id=alert.bus_id,
        bus_code=bus_code,
        camera_id=alert.camera_id,
        camera_name=camera_name,
        event_id=alert.event_id,
        status=alert.status,
        acknowledged_by=alert.acknowledged_by,
        resolution_note=alert.resolution_note,
        created_at=alert.created_at,
        updated_at=alert.updated_at,
    )
