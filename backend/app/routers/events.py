from __future__ import annotations

import csv
import io
from datetime import date, datetime, time, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Alert, Bus, EventAuditLog, GateEvent, User
from app.schemas import EventReviewRequest, GateEventOut
from app.security import require_operator_or_admin
from app.services.alerts_engine import evaluate_event_rules
from app.services.plate_utils import format_plate_display, normalize_plate
from app.services.presenters import event_to_out


router = APIRouter(prefix="/api/events", tags=["Gate Events"])


def _query_filtered_events(
    db: Session,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    bus_id: Optional[int] = None,
    camera_id: Optional[int] = None,
    direction: Optional[str] = None,
    review_status: Optional[str] = None,
    data_source: Optional[str] = None,
    search: Optional[str] = None,
):
    q = (
        db.query(GateEvent)
        .options(
            joinedload(GateEvent.bus),
            joinedload(GateEvent.camera),
            joinedload(GateEvent.audit_logs),
        )
    )
    if date_from is not None:
        start_dt = datetime.combine(date_from, time.min, tzinfo=timezone.utc)
        q = q.filter(GateEvent.occurred_at >= start_dt)
    if date_to is not None:
        end_dt = datetime.combine(date_to, time.max, tzinfo=timezone.utc)
        q = q.filter(GateEvent.occurred_at <= end_dt)
    if bus_id is not None:
        q = q.filter(GateEvent.bus_id == bus_id)
    if camera_id is not None:
        q = q.filter(GateEvent.camera_id == camera_id)
    if direction and direction != "ALL":
        q = q.filter(GateEvent.direction == direction)
    if review_status and review_status != "ALL":
        q = q.filter(GateEvent.review_status == review_status)
    if data_source and data_source != "ALL":
        q = q.filter(GateEvent.data_source == data_source)

    events = q.order_by(desc(GateEvent.occurred_at), desc(GateEvent.id)).all()

    if search:
        s_lower = search.strip().lower()
        s_norm = normalize_plate(search)
        filtered = []
        for ev in events:
            in_bus_code = bool(ev.bus and s_lower in ev.bus.bus_code.lower())
            in_route = bool(ev.bus and s_lower in ev.bus.route_name.lower())
            in_resolved = bool(
                ev.resolved_plate_text
                and (s_lower in ev.resolved_plate_text.lower() or (s_norm and s_norm in normalize_plate(ev.resolved_plate_text)))
            )
            in_orig = bool(
                ev.original_ocr_text
                and (s_lower in ev.original_ocr_text.lower() or (s_norm and s_norm in (ev.original_ocr_normalized or "")))
            )
            if in_bus_code or in_route or in_resolved or in_orig:
                filtered.append(ev)
        return filtered

    return events


@router.get("", response_model=list[GateEventOut])
def list_events(
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    bus_id: Optional[int] = Query(default=None),
    camera_id: Optional[int] = Query(default=None),
    direction: Optional[str] = Query(default=None),
    review_status: Optional[str] = Query(default=None),
    data_source: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    _user: User = Depends(require_operator_or_admin),
    db: Session = Depends(get_db),
) -> list[GateEventOut]:
    events = _query_filtered_events(
        db=db,
        date_from=date_from,
        date_to=date_to,
        bus_id=bus_id,
        camera_id=camera_id,
        direction=direction,
        review_status=review_status,
        data_source=data_source,
        search=search,
    )
    return [event_to_out(ev) for ev in events[:limit]]


@router.get("/export.csv")
def export_events_csv(
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    bus_id: Optional[int] = Query(default=None),
    camera_id: Optional[int] = Query(default=None),
    direction: Optional[str] = Query(default=None),
    review_status: Optional[str] = Query(default=None),
    data_source: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    _user: User = Depends(require_operator_or_admin),
    db: Session = Depends(get_db),
):
    events = _query_filtered_events(
        db=db,
        date_from=date_from,
        date_to=date_to,
        bus_id=bus_id,
        camera_id=camera_id,
        direction=direction,
        review_status=review_status,
        data_source=data_source,
        search=search,
    )

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "event_id",
            "occurred_at_utc",
            "camera_code",
            "camera_name",
            "direction",
            "bus_code",
            "resolved_plate",
            "original_ocr_text",
            "original_ocr_confidence",
            "match_method",
            "review_status",
            "temp_track_id",
            "frame_number",
            "data_source",
            "notes",
        ]
    )
    for ev in events:
        writer.writerow(
            [
                ev.id,
                ev.occurred_at.isoformat(),
                ev.camera.camera_code if ev.camera else "",
                ev.camera.name if ev.camera else "",
                ev.direction,
                ev.bus.bus_code if ev.bus else "UNKNOWN",
                ev.resolved_plate_text or "",
                ev.original_ocr_text or "",
                f"{ev.original_ocr_confidence:.3f}",
                ev.match_method,
                ev.review_status,
                ev.temp_track_id if ev.temp_track_id is not None else "",
                ev.frame_number if ev.frame_number is not None else "",
                ev.data_source,
                ev.notes or "",
            ]
        )

    csv_bytes = buffer.getvalue().encode("utf-8-sig")
    filename = f"bus_gate_events_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.csv"
    return StreamingResponse(
        io.BytesIO(csv_bytes),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{event_id}", response_model=GateEventOut)
def get_event(
    event_id: int,
    _user: User = Depends(require_operator_or_admin),
    db: Session = Depends(get_db),
) -> GateEventOut:
    ev = (
        db.query(GateEvent)
        .options(
            joinedload(GateEvent.bus),
            joinedload(GateEvent.camera),
            joinedload(GateEvent.audit_logs),
        )
        .filter(GateEvent.id == event_id)
        .first()
    )
    if ev is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Gate event not found.")
    return event_to_out(ev)


@router.post("/{event_id}/review", response_model=GateEventOut)
def review_event(
    event_id: int,
    payload: EventReviewRequest,
    user: User = Depends(require_operator_or_admin),
    db: Session = Depends(get_db),
) -> GateEventOut:
    """Correct or verify an event with an immutable audit trail. Never overwrites original_ocr_* columns."""
    ev = db.get(GateEvent, event_id)
    if ev is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Gate event not found.")

    prev_bus_id = ev.bus_id
    prev_plate = ev.resolved_plate_text
    prev_dir = ev.direction
    prev_status = ev.review_status

    if payload.direction is not None:
        ev.direction = payload.direction

    if payload.action == "CORRECT_BUS":
        target_bus: Optional[Bus] = None
        if payload.bus_id is not None:
            target_bus = db.get(Bus, payload.bus_id)
            if target_bus is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected bus not found.")
        elif payload.corrected_plate:
            norm = normalize_plate(payload.corrected_plate)
            target_bus = db.query(Bus).filter(Bus.normalized_plate == norm).first()
            if target_bus is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"No registered bus matches normalized plate '{norm}'. Register the bus first or confirm as unknown.",
                )
        else:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Specify either bus_id or corrected_plate to assign this event.",
            )

        ev.bus_id = target_bus.id
        ev.resolved_plate_text = (
            format_plate_display(payload.corrected_plate)
            if payload.corrected_plate
            else target_bus.registration_number
        )
        ev.match_method = "MANUAL"
        ev.review_status = "MANUALLY_CORRECTED"

    elif payload.action == "CONFIRM_UNKNOWN":
        ev.bus_id = None
        if payload.corrected_plate:
            ev.resolved_plate_text = format_plate_display(payload.corrected_plate)
        ev.match_method = "UNMATCHED"
        ev.review_status = "CONFIRMED_UNKNOWN"

    elif payload.action == "DISMISS_EVENT":
        ev.review_status = "DISMISSED"

    if payload.note:
        ev.notes = payload.note.strip()

    audit = EventAuditLog(
        event_id=ev.id,
        actor_user_id=user.id,
        actor_username=user.username,
        action=payload.action,
        previous_bus_id=prev_bus_id,
        new_bus_id=ev.bus_id,
        previous_plate=prev_plate,
        new_plate=ev.resolved_plate_text,
        previous_direction=prev_dir,
        new_direction=ev.direction,
        previous_review_status=prev_status,
        new_review_status=ev.review_status,
        note=payload.note.strip() if payload.note else None,
    )
    db.add(audit)

    # Resolve open OCR/unknown alerts linked to this event once reviewed
    linked_alerts = (
        db.query(Alert)
        .filter(
            Alert.event_id == ev.id,
            Alert.rule_code.in_(["UNKNOWN_VEHICLE", "LOW_CONFIDENCE_OCR"]),
            Alert.status.in_(["OPEN", "ACKNOWLEDGED"]),
        )
        .all()
    )
    for alert in linked_alerts:
        alert.status = "RESOLVED"
        alert.acknowledged_by = user.username
        alert.resolution_note = f"Resolved via event review ({payload.action})."

    db.flush()
    if payload.action == "CORRECT_BUS" and ev.bus_id is not None:
        evaluate_event_rules(db, ev)

    db.commit()
    return get_event(ev.id, user, db)
