from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Alert, User
from app.schemas import AlertOut, AlertUpdateRequest
from app.security import require_operator_or_admin
from app.services.alerts_engine import evaluate_missed_exits
from app.services.presenters import alert_to_out


router = APIRouter(prefix="/api/alerts", tags=["Rule-Based Alerts"])


@router.get("", response_model=list[AlertOut])
def list_alerts(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    rule_code: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    _user: User = Depends(require_operator_or_admin),
    db: Session = Depends(get_db),
) -> list[AlertOut]:
    q = db.query(Alert)
    if status_filter and status_filter != "ALL":
        q = q.filter(Alert.status == status_filter)
    if rule_code and rule_code != "ALL":
        q = q.filter(Alert.rule_code == rule_code)
    if severity and severity != "ALL":
        q = q.filter(Alert.severity == severity)
    alerts = q.order_by(desc(Alert.created_at), desc(Alert.id)).limit(200).all()
    return [alert_to_out(a, db) for a in alerts]


@router.post("/evaluate-missed-exits", response_model=list[AlertOut])
def run_missed_exit_check(
    _user: User = Depends(require_operator_or_admin),
    db: Session = Depends(get_db),
) -> list[AlertOut]:
    created = evaluate_missed_exits(db)
    db.commit()
    return [alert_to_out(a, db) for a in created]


@router.patch("/{alert_id}", response_model=AlertOut)
def update_alert_status(
    alert_id: int,
    payload: AlertUpdateRequest,
    user: User = Depends(require_operator_or_admin),
    db: Session = Depends(get_db),
) -> AlertOut:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found.")

    alert.status = payload.status
    alert.acknowledged_by = user.username
    if payload.resolution_note is not None:
        alert.resolution_note = payload.resolution_note.strip() or None
    db.commit()
    db.refresh(alert)
    return alert_to_out(alert, db)
