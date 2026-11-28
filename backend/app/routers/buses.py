from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Bus, User
from app.schemas import BusCreate, BusOut, BusUpdate
from app.security import require_admin, require_operator_or_admin
from app.services.plate_utils import format_plate_display, normalize_plate
from app.services.presenters import bus_to_out, compute_bus_live_map


router = APIRouter(prefix="/api/buses", tags=["Bus Registry"])


@router.get("", response_model=list[BusOut])
def list_buses(
    search: Optional[str] = Query(default=None),
    is_active: Optional[bool] = Query(default=None),
    campus_status: Optional[str] = Query(default=None),
    _user: User = Depends(require_operator_or_admin),
    db: Session = Depends(get_db),
) -> list[BusOut]:
    query = db.query(Bus)
    if is_active is not None:
        query = query.filter(Bus.is_active.is_(is_active))
    buses = query.order_by(Bus.bus_code.asc()).all()
    live_map = compute_bus_live_map(db)

    out: list[BusOut] = []
    q_norm = normalize_plate(search) if search else ""
    q_lower = search.strip().lower() if search else ""

    for bus in buses:
        item = bus_to_out(bus, live_map.get(bus.id))
        if q_lower:
            matches_code = q_lower in bus.bus_code.lower()
            matches_route = q_lower in bus.route_name.lower()
            matches_plate = q_lower in bus.registration_number.lower() or (
                bool(q_norm) and q_norm in bus.normalized_plate
            )
            matches_driver = bool(bus.driver_name and q_lower in bus.driver_name.lower())
            if not (matches_code or matches_route or matches_plate or matches_driver):
                continue
        if campus_status and campus_status != "ALL" and item.current_status != campus_status:
            continue
        out.append(item)

    return out


@router.post("", response_model=BusOut, status_code=status.HTTP_201_CREATED)
def create_bus(
    payload: BusCreate,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> BusOut:
    norm_plate = normalize_plate(payload.registration_number)
    if len(norm_plate) < 4:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Registration number must contain at least 4 alphanumeric characters.",
        )

    dup_plate = db.query(Bus).filter(Bus.normalized_plate == norm_plate).first()
    if dup_plate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A bus with normalized registration '{norm_plate}' is already registered ({dup_plate.bus_code}).",
        )
    dup_code = db.query(Bus).filter(Bus.bus_code == payload.bus_code).first()
    if dup_code is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Bus ID '{payload.bus_code}' already exists.",
        )

    bus = Bus(
        bus_code=payload.bus_code,
        registration_number=format_plate_display(payload.registration_number),
        normalized_plate=norm_plate,
        route_name=payload.route_name.strip(),
        driver_name=payload.driver_name.strip() if payload.driver_name else None,
        capacity=payload.capacity,
        is_active=payload.is_active,
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(bus)
    try:
        db.commit()
        db.refresh(bus)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate bus ID or normalized registration number.",
        ) from exc

    return bus_to_out(bus)


@router.get("/{bus_id}", response_model=BusOut)
def get_bus(
    bus_id: int,
    _user: User = Depends(require_operator_or_admin),
    db: Session = Depends(get_db),
) -> BusOut:
    bus = db.get(Bus, bus_id)
    if bus is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bus not found.")
    live_map = compute_bus_live_map(db)
    return bus_to_out(bus, live_map.get(bus.id))


@router.patch("/{bus_id}", response_model=BusOut)
def update_bus(
    bus_id: int,
    payload: BusUpdate,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> BusOut:
    bus = db.get(Bus, bus_id)
    if bus is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bus not found.")

    if payload.bus_code is not None and payload.bus_code != bus.bus_code:
        existing_code = db.query(Bus).filter(Bus.bus_code == payload.bus_code, Bus.id != bus.id).first()
        if existing_code is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Bus ID '{payload.bus_code}' already exists.",
            )
        bus.bus_code = payload.bus_code

    if payload.registration_number is not None:
        norm = normalize_plate(payload.registration_number)
        if len(norm) < 4:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Registration number must contain at least 4 alphanumeric characters.",
            )
        existing_plate = db.query(Bus).filter(Bus.normalized_plate == norm, Bus.id != bus.id).first()
        if existing_plate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Registration '{norm}' is already assigned to {existing_plate.bus_code}.",
            )
        bus.registration_number = format_plate_display(payload.registration_number)
        bus.normalized_plate = norm

    if payload.route_name is not None:
        bus.route_name = payload.route_name.strip()
    if payload.driver_name is not None:
        bus.driver_name = payload.driver_name.strip() or None
    if payload.capacity is not None:
        bus.capacity = payload.capacity
    if payload.is_active is not None:
        bus.is_active = payload.is_active
    if payload.notes is not None:
        bus.notes = payload.notes.strip() or None

    try:
        db.commit()
        db.refresh(bus)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate bus ID or normalized registration number.",
        ) from exc

    live_map = compute_bus_live_map(db)
    return bus_to_out(bus, live_map.get(bus.id))


@router.post("/{bus_id}/deactivate", response_model=BusOut)
def deactivate_bus(
    bus_id: int,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> BusOut:
    bus = db.get(Bus, bus_id)
    if bus is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bus not found.")
    bus.is_active = False
    db.commit()
    db.refresh(bus)
    live_map = compute_bus_live_map(db)
    return bus_to_out(bus, live_map.get(bus.id))


@router.post("/{bus_id}/activate", response_model=BusOut)
def activate_bus(
    bus_id: int,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> BusOut:
    bus = db.get(Bus, bus_id)
    if bus is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bus not found.")
    bus.is_active = True
    db.commit()
    db.refresh(bus)
    live_map = compute_bus_live_map(db)
    return bus_to_out(bus, live_map.get(bus.id))
