from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Alert, Bus, GateEvent, SystemSetting


def _get_int_setting(db: Session, key: str, default: int) -> int:
    row = db.get(SystemSetting, key)
    if row is None:
        return default
    try:
        return int(float(row.value))
    except ValueError:
        return default


def _ensure_aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def evaluate_event_rules(db: Session, event: GateEvent) -> list[Alert]:
    """Evaluate deterministic rule-based alerts for a newly recorded GateEvent.

    All alerts created here are rule-based heuristics (is_rule_based=True), never AI predictions.
    """
    created_alerts: list[Alert] = []
    if event.review_status == "DISMISSED":
        return created_alerts

    # Rule 1: Unmatched / Unreadable Vehicle
    if event.bus_id is None:
        plate_label = event.original_ocr_text or "UNREADABLE"
        alert = Alert(
            rule_code="UNKNOWN_VEHICLE",
            severity="HIGH",
            title=f"Unregistered or Unreadable Vehicle ({event.direction})",
            message=(
                f"Rule-based alert: Gate crossing ({event.direction}) could not be matched to an active "
                f"registered bus. Original OCR reading: '{plate_label}' "
                f"(confidence {event.original_ocr_confidence:.2f}). Manual verification required."
            ),
            is_rule_based=True,
            bus_id=None,
            camera_id=event.camera_id,
            event_id=event.id,
            status="OPEN",
        )
        db.add(alert)
        created_alerts.append(alert)
    elif event.review_status == "NEEDS_REVIEW":
        # Rule 2: Borderline OCR confidence on matched bus
        alert = Alert(
            rule_code="LOW_CONFIDENCE_OCR",
            severity="MEDIUM",
            title=f"Low-Confidence OCR Match ({event.direction})",
            message=(
                f"Rule-based alert: Plate '{event.original_ocr_text}' matched with low confidence "
                f"({event.original_ocr_confidence:.2f}). Please verify against plate evidence."
            ),
            is_rule_based=True,
            bus_id=event.bus_id,
            camera_id=event.camera_id,
            event_id=event.id,
            status="OPEN",
        )
        db.add(alert)
        created_alerts.append(alert)

    # Rule 3: Repeated or unusual consecutive movement for same bus
    if event.bus_id is not None:
        window_min = _get_int_setting(db, "repeated_movement_window_min", settings.REPEATED_MOVEMENT_WINDOW_MIN)
        event_time = _ensure_aware(event.occurred_at)
        window_start = event_time - timedelta(minutes=window_min)

        prior_events = (
            db.query(GateEvent)
            .filter(
                GateEvent.bus_id == event.bus_id,
                GateEvent.id != event.id,
                GateEvent.review_status != "DISMISSED",
                GateEvent.occurred_at <= event_time,
            )
            .order_by(desc(GateEvent.occurred_at), desc(GateEvent.id))
            .limit(5)
            .all()
        )
        if prior_events:
            latest_prior = prior_events[0]
            if latest_prior.direction == event.direction:
                alert = Alert(
                    rule_code="REPEATED_MOVEMENT",
                    severity="MEDIUM",
                    title=f"Consecutive Same-Direction Crossing ({event.direction})",
                    message=(
                        f"Rule-based alert: Bus recorded two consecutive {event.direction} events "
                        f"without an intervening opposite crossing (previous event #{latest_prior.id}). "
                        f"A gate crossing may have been missed."
                    ),
                    is_rule_based=True,
                    bus_id=event.bus_id,
                    camera_id=event.camera_id,
                    event_id=event.id,
                    status="OPEN",
                )
                db.add(alert)
                created_alerts.append(alert)
            else:
                recent_in_window = [
                    e for e in prior_events if _ensure_aware(e.occurred_at) >= window_start
                ]
                if len(recent_in_window) >= 2:
                    alert = Alert(
                        rule_code="REPEATED_MOVEMENT",
                        severity="LOW",
                        title="Rapid Back-and-Forth Gate Movement",
                        message=(
                            f"Rule-based alert: Bus recorded {len(recent_in_window) + 1} gate events "
                            f"within {window_min} minutes."
                        ),
                        is_rule_based=True,
                        bus_id=event.bus_id,
                        camera_id=event.camera_id,
                        event_id=event.id,
                        status="OPEN",
                    )
                    db.add(alert)
                    created_alerts.append(alert)

    # Rule 4: Unusual hours crossing
    start_h = _get_int_setting(db, "operating_hour_start", settings.OPERATING_HOUR_START)
    end_h = _get_int_setting(db, "operating_hour_end", settings.OPERATING_HOUR_END)
    local_hour = _ensure_aware(event.occurred_at).astimezone().hour
    outside_hours = (
        (local_hour < start_h or local_hour >= end_h)
        if start_h < end_h
        else (end_h <= local_hour < start_h)
    )
    if outside_hours:
        alert = Alert(
            rule_code="UNUSUAL_HOURS",
            severity="MEDIUM",
            title=f"After-Hours Gate Crossing ({event.direction})",
            message=(
                f"Rule-based alert: Crossing detected at hour {local_hour:02d}:00, outside configured "
                f"campus operating hours ({start_h:02d}:00–{end_h:02d}:00)."
            ),
            is_rule_based=True,
            bus_id=event.bus_id,
            camera_id=event.camera_id,
            event_id=event.id,
            status="OPEN",
        )
        db.add(alert)
        created_alerts.append(alert)

    db.flush()
    return created_alerts


def evaluate_missed_exits(db: Session, now: Optional[datetime] = None) -> list[Alert]:
    """Flag active buses whose latest non-dismissed event is ENTRY older than threshold hours."""
    current_time = now or datetime.now(timezone.utc)
    threshold_hours = _get_int_setting(db, "missed_exit_threshold_hours", settings.MISSED_EXIT_THRESHOLD_HOURS)
    cutoff = current_time - timedelta(hours=threshold_hours)

    created: list[Alert] = []
    active_buses = db.query(Bus).filter(Bus.is_active.is_(True)).all()
    for bus in active_buses:
        latest_event = (
            db.query(GateEvent)
            .filter(GateEvent.bus_id == bus.id, GateEvent.review_status != "DISMISSED")
            .order_by(desc(GateEvent.occurred_at), desc(GateEvent.id))
            .first()
        )
        if latest_event is None or latest_event.direction != "ENTRY":
            continue
        if _ensure_aware(latest_event.occurred_at) > cutoff:
            continue

        # Avoid duplicating an already OPEN missed-exit alert for the exact same ENTRY event
        existing = (
            db.query(Alert)
            .filter(
                Alert.rule_code == "POSSIBLE_MISSED_EXIT",
                Alert.bus_id == bus.id,
                Alert.event_id == latest_event.id,
                Alert.status.in_(["OPEN", "ACKNOWLEDGED"]),
            )
            .first()
        )
        if existing is not None:
            continue

        alert = Alert(
            rule_code="POSSIBLE_MISSED_EXIT",
            severity="MEDIUM",
            title=f"Possible Missed Exit — {bus.bus_code}",
            message=(
                f"Rule-based alert: Bus {bus.bus_code} ({bus.registration_number}) last recorded an ENTRY "
                f"more than {threshold_hours} hours ago with no subsequent EXIT event."
            ),
            is_rule_based=True,
            bus_id=bus.id,
            camera_id=latest_event.camera_id,
            event_id=latest_event.id,
            status="OPEN",
        )
        db.add(alert)
        created.append(alert)

    db.flush()
    return created
