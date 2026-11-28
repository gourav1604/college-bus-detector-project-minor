from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Alert, Bus, Camera, GateEvent, SystemSetting, User
from app.security import hash_password
from app.services.plate_utils import normalize_plate


DEFAULT_SETTINGS = {
    "campus_name": settings.CAMPUS_NAME,
    "detection_conf_threshold": str(settings.DETECTION_CONF_THRESHOLD),
    "ocr_min_confidence": str(settings.OCR_MIN_CONFIDENCE),
    "duplicate_event_cooldown_sec": str(settings.DUPLICATE_EVENT_COOLDOWN_SEC),
    "line_hysteresis_margin": str(settings.LINE_HYSTERESIS_MARGIN),
    "evidence_retention_days": str(settings.EVIDENCE_RETENTION_DAYS),
    "repeated_movement_window_min": str(settings.REPEATED_MOVEMENT_WINDOW_MIN),
    "missed_exit_threshold_hours": str(settings.MISSED_EXIT_THRESHOLD_HOURS),
    "operating_hour_start": str(settings.OPERATING_HOUR_START),
    "operating_hour_end": str(settings.OPERATING_HOUR_END),
}


def ensure_bootstrap_users_and_settings(db: Session) -> None:
    """Create initial admin/operator accounts and default settings idempotently."""
    if db.query(User).filter(User.username == settings.BOOTSTRAP_ADMIN_USERNAME).first() is None:
        db.add(
            User(
                username=settings.BOOTSTRAP_ADMIN_USERNAME,
                full_name="Campus Transport Administrator",
                role="admin",
                password_hash=hash_password(settings.BOOTSTRAP_ADMIN_PASSWORD),
                is_active=True,
            )
        )

    if db.query(User).filter(User.username == settings.BOOTSTRAP_OPERATOR_USERNAME).first() is None:
        db.add(
            User(
                username=settings.BOOTSTRAP_OPERATOR_USERNAME,
                full_name="Gate Security Operator",
                role="operator",
                password_hash=hash_password(settings.BOOTSTRAP_OPERATOR_PASSWORD),
                is_active=True,
            )
        )

    for key, val in DEFAULT_SETTINGS.items():
        if db.get(SystemSetting, key) is None:
            db.add(SystemSetting(key=key, value=val))

    db.commit()


def seed_demo_data(db: Session) -> dict[str, int]:
    """Populate clearly labeled DEMO_SEED buses, cameras, and sample gate events for demonstration."""
    ensure_bootstrap_users_and_settings(db)

    demo_buses = [
        ("BUS-001", "MP04 AB 1234", "Route 1 — MP Nagar to SISTEC-R", "Ramesh Verma", 52),
        ("BUS-002", "MP04 CB 2468", "Route 2 — Kolar Road to SISTEC-R", "Suresh Patel", 48),
        ("BUS-003", "MP04 PA 0786", "Route 3 — Bairagarh to SISTEC-R", "Mahesh Yadav", 52),
        ("BUS-004", "MP04 ZH 5511", "Route 4 — Habibganj to SISTEC-R", "Dinesh Thakur", 45),
    ]
    buses_created = 0
    bus_map: dict[str, Bus] = {}
    for code, reg_no, route, driver, cap in demo_buses:
        existing = db.query(Bus).filter(Bus.bus_code == code).first()
        if existing is None:
            bus = Bus(
                bus_code=code,
                registration_number=reg_no,
                normalized_plate=normalize_plate(reg_no),
                route_name=route,
                driver_name=driver,
                capacity=cap,
                is_active=True,
                notes="Seeded campus fleet record",
            )
            db.add(bus)
            db.flush()
            bus_map[code] = bus
            buses_created += 1
        else:
            bus_map[code] = existing

    demo_cameras = [
        ("CAM-GATE-01", "Main Campus Gate (North)", "Main Entrance Barrier 1", "SYNTHETIC_DEMO", 0.12, 0.55, 0.88, 0.55, 0.50, 0.85),
        ("CAM-GATE-02", "East Bus Bay Gate", "Workshop & Bus Parking Gate", "RECORDED_VIDEO", 0.15, 0.58, 0.85, 0.58, 0.50, 0.85),
    ]
    cams_created = 0
    cam_map: dict[str, Camera] = {}
    for code, name, loc, src_type, x1, y1, x2, y2, rx, ry in demo_cameras:
        existing = db.query(Camera).filter(Camera.camera_code == code).first()
        if existing is None:
            cam = Camera(
                camera_code=code,
                name=name,
                gate_location=loc,
                source_type=src_type,
                line_x1=x1,
                line_y1=y1,
                line_x2=x2,
                line_y2=y2,
                inside_ref_x=rx,
                inside_ref_y=ry,
                hysteresis_margin=0.025,
                is_active=True,
                status="READY",
            )
            db.add(cam)
            db.flush()
            cam_map[code] = cam
            cams_created += 1
        else:
            cam_map[code] = existing

    events_created = 0
    if db.query(GateEvent).filter(GateEvent.data_source == "DEMO_SEED").count() == 0:
        now = datetime.now(timezone.utc)
        cam1 = cam_map["CAM-GATE-01"]
        cam2 = cam_map["CAM-GATE-02"]
        samples = [
            (bus_map["BUS-001"], cam1, "ENTRY", now - timedelta(hours=4, minutes=30), "MP04 AB 1234", 0.94, "AUTO_VERIFIED", "EXACT", "Sample seeded morning arrival"),
            (bus_map["BUS-002"], cam1, "ENTRY", now - timedelta(hours=4, minutes=10), "MP04 CB 2468", 0.91, "AUTO_VERIFIED", "EXACT", "Sample seeded morning arrival"),
            (bus_map["BUS-003"], cam2, "ENTRY", now - timedelta(hours=3, minutes=50), "MP04 PA 0786", 0.88, "AUTO_VERIFIED", "EXACT", "Sample seeded morning arrival"),
            (bus_map["BUS-003"], cam2, "EXIT", now - timedelta(hours=1, minutes=20), "MP04 PA 0786", 0.89, "AUTO_VERIFIED", "EXACT", "Sample seeded afternoon shuttle departure"),
            (None, cam1, "ENTRY", now - timedelta(minutes=35), "MP04 ?? 991", 0.42, "UNKNOWN_NEEDS_REVIEW", "UNMATCHED", "Sample unreadable plate awaiting operator review"),
        ]
        for idx, (bus, cam, direction, ts, ocr_raw, conf, rev_status, method, note) in enumerate(samples, start=1):
            ev = GateEvent(
                event_uuid=str(uuid.uuid4()),
                camera_id=cam.id,
                job_id=None,
                bus_id=bus.id if bus else None,
                direction=direction,
                occurred_at=ts,
                temp_track_id=100 + idx,
                frame_number=idx * 45,
                original_ocr_text=ocr_raw,
                original_ocr_normalized=normalize_plate(ocr_raw),
                original_ocr_confidence=conf,
                resolved_plate_text=bus.registration_number if bus else ocr_raw,
                match_method=method,
                review_status=rev_status,
                data_source="DEMO_SEED",
                notes=note,
            )
            db.add(ev)
            db.flush()
            events_created += 1

            if bus is None:
                db.add(
                    Alert(
                        rule_code="UNKNOWN_VEHICLE",
                        severity="HIGH",
                        title="Unregistered or Unreadable Vehicle (ENTRY) [Demo Seed]",
                        message=(
                            "Rule-based demo alert: Sample gate crossing could not match OCR "
                            f"'{ocr_raw}' (confidence {conf:.2f}) to an active bus."
                        ),
                        is_rule_based=True,
                        bus_id=None,
                        camera_id=cam.id,
                        event_id=ev.id,
                        status="OPEN",
                    )
                )

    db.commit()
    return {
        "buses_created": buses_created,
        "cameras_created": cams_created,
        "demo_events_created": events_created,
    }


def clear_demo_seed_events(db: Session) -> int:
    """Remove only explicitly labeled DEMO_SEED events (and their cascaded alerts/audits)."""
    demo_events = db.query(GateEvent).filter(GateEvent.data_source == "DEMO_SEED").all()
    count = len(demo_events)
    for ev in demo_events:
        db.delete(ev)
    db.commit()
    return count
