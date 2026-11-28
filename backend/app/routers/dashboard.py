from __future__ import annotations

from datetime import datetime, time, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.database import get_db
from app.models import Alert, Bus, Camera, GateEvent, SystemSetting, User
from app.schemas import DashboardOverviewOut, HourlyBucket
from app.security import require_operator_or_admin
from app.services.presenters import (
    bus_to_out,
    camera_to_out,
    compute_bus_live_map,
    event_to_out,
)


router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/overview", response_model=DashboardOverviewOut)
def get_dashboard_overview(
    _user: User = Depends(require_operator_or_admin),
    db: Session = Depends(get_db),
) -> DashboardOverviewOut:
    campus_row = db.get(SystemSetting, "campus_name")
    campus_name = campus_row.value if campus_row else settings.CAMPUS_NAME

    now_local = datetime.now().astimezone()
    start_of_today_local = datetime.combine(now_local.date(), time.min, tzinfo=now_local.tzinfo)
    start_of_today_utc = start_of_today_local.astimezone(timezone.utc)

    active_events = (
        db.query(GateEvent)
        .options(joinedload(GateEvent.bus), joinedload(GateEvent.camera), joinedload(GateEvent.audit_logs))
        .filter(GateEvent.review_status != "DISMISSED")
        .order_by(desc(GateEvent.occurred_at), desc(GateEvent.id))
        .all()
    )

    today_entries = 0
    today_exits = 0
    demo_events_count = 0
    real_events_count = 0

    buckets_map = {h: {"entries": 0, "exits": 0} for h in range(24)}
    for ev in active_events:
        if ev.data_source == "DEMO_SEED":
            demo_events_count += 1
        else:
            real_events_count += 1

        occ = ev.occurred_at if ev.occurred_at.tzinfo else ev.occurred_at.replace(tzinfo=timezone.utc)
        if occ >= start_of_today_utc:
            local_hr = occ.astimezone(now_local.tzinfo).hour
            if ev.direction == "ENTRY":
                today_entries += 1
                buckets_map[local_hr]["entries"] += 1
            elif ev.direction == "EXIT":
                today_exits += 1
                buckets_map[local_hr]["exits"] += 1

    # Display 06:00 -> 21:00 plus any hours with activity outside that range
    display_hours = sorted(
        {h for h in range(6, 22)}
        | {h for h, counts in buckets_map.items() if counts["entries"] > 0 or counts["exits"] > 0}
    )
    hourly_chart = [
        HourlyBucket(label=f"{h:02d}:00", entries=buckets_map[h]["entries"], exits=buckets_map[h]["exits"])
        for h in display_hours
    ]

    active_buses = db.query(Bus).filter(Bus.is_active.is_(True)).order_by(Bus.bus_code.asc()).all()
    live_map = compute_bus_live_map(db)
    bus_statuses = [bus_to_out(b, live_map.get(b.id)) for b in active_buses]

    buses_inside = sum(1 for b in bus_statuses if b.current_status == "INSIDE")
    buses_outside = sum(1 for b in bus_statuses if b.current_status == "OUTSIDE")
    buses_unknown = sum(1 for b in bus_statuses if b.current_status == "UNKNOWN")

    pending_review_count = sum(
        1 for ev in active_events if ev.review_status in ("UNKNOWN_NEEDS_REVIEW", "NEEDS_REVIEW")
    )
    open_alerts_count = db.query(Alert).filter(Alert.status == "OPEN").count()

    cameras = [camera_to_out(c) for c in db.query(Camera).order_by(Camera.camera_code.asc()).all()]
    recent_events = [event_to_out(ev, include_audit=False) for ev in active_events[:10]]

    return DashboardOverviewOut(
        campus_name=campus_name,
        today_entries=today_entries,
        today_exits=today_exits,
        total_active_buses=len(active_buses),
        buses_inside=buses_inside,
        buses_outside=buses_outside,
        buses_unknown=buses_unknown,
        pending_review_count=pending_review_count,
        open_alerts_count=open_alerts_count,
        demo_records_present=demo_events_count > 0,
        demo_events_count=demo_events_count,
        real_events_count=real_events_count,
        hourly_chart=hourly_chart,
        recent_events=recent_events,
        bus_statuses=bus_statuses,
        cameras=cameras,
    )
