from __future__ import annotations

import sys
from pathlib import Path

import torch
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import SystemSetting, User
from app.schemas import SettingsOut, SettingsUpdateRequest
from app.security import require_admin, require_operator_or_admin
from app.seed import clear_demo_seed_events, seed_demo_data
from app.services.video_processor import cleanup_expired_evidence


router = APIRouter(prefix="/api/settings", tags=["Settings & Diagnostics"])


def _get_val(db: Session, key: str, default: str) -> str:
    row = db.get(SystemSetting, key)
    return row.value if row is not None else default


def _set_val(db: Session, key: str, value: str) -> None:
    row = db.get(SystemSetting, key)
    if row is None:
        db.add(SystemSetting(key=key, value=value))
    else:
        row.value = value


def _build_diagnostics() -> dict:
    easyocr_dir = Path.home() / ".EasyOCR" / "model"
    easyocr_ready = easyocr_dir.exists() and any(easyocr_dir.glob("*.pth"))
    yolo_ready = settings.yolo_weights_path.exists() and settings.yolo_weights_path.is_file()
    db_backend = "sqlite" if settings.DATABASE_URL.startswith("sqlite") else "postgresql"

    return {
        "python_version": sys.version.split()[0],
        "torch_version": torch.__version__,
        "cuda_available": torch.cuda.is_available(),
        "database_backend": db_backend,
        "yolo_weights_present": yolo_ready,
        "yolo_weights_filename": settings.yolo_weights_path.name,
        "easyocr_weights_present": easyocr_ready,
        "synthetic_fixture_mode_available": True,
    }


@router.get("", response_model=SettingsOut)
def get_settings(
    _user: User = Depends(require_operator_or_admin),
    db: Session = Depends(get_db),
) -> SettingsOut:
    return SettingsOut(
        campus_name=_get_val(db, "campus_name", settings.CAMPUS_NAME),
        detection_conf_threshold=float(_get_val(db, "detection_conf_threshold", str(settings.DETECTION_CONF_THRESHOLD))),
        ocr_min_confidence=float(_get_val(db, "ocr_min_confidence", str(settings.OCR_MIN_CONFIDENCE))),
        duplicate_event_cooldown_sec=int(float(_get_val(db, "duplicate_event_cooldown_sec", str(settings.DUPLICATE_EVENT_COOLDOWN_SEC)))),
        line_hysteresis_margin=float(_get_val(db, "line_hysteresis_margin", str(settings.LINE_HYSTERESIS_MARGIN))),
        evidence_retention_days=int(float(_get_val(db, "evidence_retention_days", str(settings.EVIDENCE_RETENTION_DAYS)))),
        repeated_movement_window_min=int(float(_get_val(db, "repeated_movement_window_min", str(settings.REPEATED_MOVEMENT_WINDOW_MIN)))),
        missed_exit_threshold_hours=int(float(_get_val(db, "missed_exit_threshold_hours", str(settings.MISSED_EXIT_THRESHOLD_HOURS)))),
        operating_hour_start=int(float(_get_val(db, "operating_hour_start", str(settings.OPERATING_HOUR_START)))),
        operating_hour_end=int(float(_get_val(db, "operating_hour_end", str(settings.OPERATING_HOUR_END)))),
        diagnostics=_build_diagnostics(),
    )


@router.patch("", response_model=SettingsOut)
def update_settings(
    payload: SettingsUpdateRequest,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SettingsOut:
    mapping = {
        "campus_name": payload.campus_name,
        "detection_conf_threshold": payload.detection_conf_threshold,
        "ocr_min_confidence": payload.ocr_min_confidence,
        "duplicate_event_cooldown_sec": payload.duplicate_event_cooldown_sec,
        "line_hysteresis_margin": payload.line_hysteresis_margin,
        "evidence_retention_days": payload.evidence_retention_days,
        "repeated_movement_window_min": payload.repeated_movement_window_min,
        "missed_exit_threshold_hours": payload.missed_exit_threshold_hours,
        "operating_hour_start": payload.operating_hour_start,
        "operating_hour_end": payload.operating_hour_end,
    }
    for key, val in mapping.items():
        if val is not None:
            _set_val(db, key, str(val).strip() if isinstance(val, str) else str(val))
    db.commit()
    return get_settings(_admin, db)


@router.post("/cleanup-evidence")
def run_evidence_cleanup(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    retention_days = int(float(_get_val(db, "evidence_retention_days", str(settings.EVIDENCE_RETENTION_DAYS))))
    return cleanup_expired_evidence(db, retention_days)


@router.post("/seed-demo")
def trigger_seed_demo(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    return seed_demo_data(db)


@router.post("/clear-demo")
def trigger_clear_demo(
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    removed = clear_demo_seed_events(db)
    return {"demo_events_removed": removed}
