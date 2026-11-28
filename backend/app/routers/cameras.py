from __future__ import annotations

import uuid
from pathlib import Path

import cv2
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Camera, User
from app.schemas import (
    CameraCalibration,
    CameraCreate,
    CameraOut,
    CameraUpdate,
    RtspTestRequest,
    RtspTestResponse,
)
from app.security import (
    mask_rtsp_url,
    require_admin,
    require_operator_or_admin,
    validate_rtsp_url,
)
from app.services.fixture_generator import SyntheticBusMovement, generate_synthetic_gate_video
from app.services.geometry import VirtualLineConfig
from app.services.presenters import camera_to_out
from app.services.video_processor import capture_source_preview, test_rtsp_connection


router = APIRouter(prefix="/api/cameras", tags=["Cameras"])

_ALLOWED_VIDEO_EXTS = {".mp4", ".avi", ".mov", ".mkv"}


def _validate_calibration(
    x1: float, y1: float, x2: float, y2: float, rx: float, ry: float, margin: float
) -> None:
    try:
        VirtualLineConfig(
            x1=x1,
            y1=y1,
            x2=x2,
            y2=y2,
            inside_ref_x=rx,
            inside_ref_y=ry,
            hysteresis_margin=margin,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.get("", response_model=list[CameraOut])
def list_cameras(
    _user: User = Depends(require_operator_or_admin),
    db: Session = Depends(get_db),
) -> list[CameraOut]:
    cameras = db.query(Camera).order_by(Camera.camera_code.asc()).all()
    return [camera_to_out(c) for c in cameras]


@router.post("", response_model=CameraOut, status_code=status.HTTP_201_CREATED)
def create_camera(
    payload: CameraCreate,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> CameraOut:
    _validate_calibration(
        payload.line_x1,
        payload.line_y1,
        payload.line_x2,
        payload.line_y2,
        payload.inside_ref_x,
        payload.inside_ref_y,
        payload.hysteresis_margin,
    )

    source_uri = payload.source_uri
    if payload.source_type == "RTSP":
        if not source_uri:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="RTSP stream URL is required when source_type is RTSP.",
            )
        try:
            source_uri = validate_rtsp_url(source_uri)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    camera = Camera(
        camera_code=payload.camera_code,
        name=payload.name.strip(),
        gate_location=payload.gate_location.strip(),
        source_type=payload.source_type,
        source_uri=source_uri,
        line_x1=payload.line_x1,
        line_y1=payload.line_y1,
        line_x2=payload.line_x2,
        line_y2=payload.line_y2,
        inside_ref_x=payload.inside_ref_x,
        inside_ref_y=payload.inside_ref_y,
        hysteresis_margin=payload.hysteresis_margin,
        is_active=payload.is_active,
        status="READY",
    )
    db.add(camera)
    try:
        db.commit()
        db.refresh(camera)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Camera code '{payload.camera_code}' already exists.",
        ) from exc
    return camera_to_out(camera)


@router.patch("/{camera_id}", response_model=CameraOut)
def update_camera(
    camera_id: int,
    payload: CameraUpdate,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> CameraOut:
    camera = db.get(Camera, camera_id)
    if camera is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found.")

    if payload.name is not None:
        camera.name = payload.name.strip()
    if payload.gate_location is not None:
        camera.gate_location = payload.gate_location.strip()
    if payload.source_type is not None:
        camera.source_type = payload.source_type
    if payload.source_uri is not None:
        if camera.source_type == "RTSP":
            try:
                camera.source_uri = validate_rtsp_url(payload.source_uri)
            except ValueError as exc:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        else:
            camera.source_uri = payload.source_uri
    if payload.is_active is not None:
        camera.is_active = payload.is_active

    nx1 = payload.line_x1 if payload.line_x1 is not None else camera.line_x1
    ny1 = payload.line_y1 if payload.line_y1 is not None else camera.line_y1
    nx2 = payload.line_x2 if payload.line_x2 is not None else camera.line_x2
    ny2 = payload.line_y2 if payload.line_y2 is not None else camera.line_y2
    rx = payload.inside_ref_x if payload.inside_ref_x is not None else camera.inside_ref_x
    ry = payload.inside_ref_y if payload.inside_ref_y is not None else camera.inside_ref_y
    margin = payload.hysteresis_margin if payload.hysteresis_margin is not None else camera.hysteresis_margin

    _validate_calibration(nx1, ny1, nx2, ny2, rx, ry, margin)
    camera.line_x1 = nx1
    camera.line_y1 = ny1
    camera.line_x2 = nx2
    camera.line_y2 = ny2
    camera.inside_ref_x = rx
    camera.inside_ref_y = ry
    camera.hysteresis_margin = margin

    db.commit()
    db.refresh(camera)
    return camera_to_out(camera)


@router.put("/{camera_id}/calibration", response_model=CameraOut)
def update_calibration(
    camera_id: int,
    payload: CameraCalibration,
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> CameraOut:
    camera = db.get(Camera, camera_id)
    if camera is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found.")

    _validate_calibration(
        payload.line_x1,
        payload.line_y1,
        payload.line_x2,
        payload.line_y2,
        payload.inside_ref_x,
        payload.inside_ref_y,
        payload.hysteresis_margin,
    )
    camera.line_x1 = payload.line_x1
    camera.line_y1 = payload.line_y1
    camera.line_x2 = payload.line_x2
    camera.line_y2 = payload.line_y2
    camera.inside_ref_x = payload.inside_ref_x
    camera.inside_ref_y = payload.inside_ref_y
    camera.hysteresis_margin = payload.hysteresis_margin
    db.commit()
    db.refresh(camera)
    return camera_to_out(camera)


@router.post("/{camera_id}/upload-video", response_model=CameraOut)
async def upload_camera_video(
    camera_id: int,
    file: UploadFile = File(...),
    _user: User = Depends(require_operator_or_admin),
    db: Session = Depends(get_db),
) -> CameraOut:
    camera = db.get(Camera, camera_id)
    if camera is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found.")

    filename = Path(file.filename or "upload.mp4").name
    ext = Path(filename).suffix.lower()
    if ext not in _ALLOWED_VIDEO_EXTS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported video format '{ext}'. Allowed formats: {', '.join(sorted(_ALLOWED_VIDEO_EXTS))}.",
        )

    settings.uploads_path.mkdir(parents=True, exist_ok=True)
    safe_name = f"{camera.camera_code.lower()}_{uuid.uuid4().hex[:10]}{ext}"
    dest_path = settings.uploads_path / safe_name

    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    total_written = 0
    try:
        with dest_path.open("wb") as out_f:
            while chunk := await file.read(1024 * 1024):
                total_written += len(chunk)
                if total_written > max_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"Uploaded video exceeds maximum limit of {settings.MAX_UPLOAD_MB} MB.",
                    )
                out_f.write(chunk)
    except HTTPException:
        dest_path.unlink(missing_ok=True)
        raise

    if total_written == 0:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded video file is empty.")

    # Validate video readability using OpenCV before accepting
    cap = cv2.VideoCapture(str(dest_path))
    ok_open = cap.isOpened()
    ok_frame, _ = cap.read() if ok_open else (False, None)
    cap.release()
    if not ok_open or not ok_frame:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file could not be decoded as a valid video stream.",
        )

    camera.source_type = "RECORDED_VIDEO"
    camera.source_uri = str(dest_path)
    preview_rel = capture_source_preview(str(dest_path), camera.camera_code)
    if preview_rel:
        camera.last_preview_path = preview_rel
    camera.status = "READY"
    db.commit()
    db.refresh(camera)
    return camera_to_out(camera)


@router.post("/{camera_id}/load-sample-video", response_model=CameraOut)
def load_sample_demo_video(
    camera_id: int,
    _user: User = Depends(require_operator_or_admin),
    db: Session = Depends(get_db),
) -> CameraOut:
    """Generate and attach a deterministic synthetic gate demo MP4 clip to this camera."""
    camera = db.get(Camera, camera_id)
    if camera is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found.")

    settings.samples_path.mkdir(parents=True, exist_ok=True)
    sample_path = settings.samples_path / f"{camera.camera_code.lower()}_sample_gate.mp4"
    generate_synthetic_gate_video(
        output_path=sample_path,
        movements=[
            SyntheticBusMovement("MP04 AB 1234", start_frame=6, end_frame=44, start_y=0.22, end_y=0.88, x_center=0.46),
            SyntheticBusMovement("MP04 CB 2468", start_frame=80, end_frame=118, start_y=0.88, end_y=0.22, x_center=0.56),
            SyntheticBusMovement("MP04 ZZ 9999", start_frame=154, end_frame=192, start_y=0.22, end_y=0.88, x_center=0.46, blur_plate=True),
        ],
        total_frames=200,
        fps=15.0,
        line_y=camera.line_y1,
    )

    camera.source_type = "SYNTHETIC_DEMO"
    camera.source_uri = str(sample_path)
    preview_rel = capture_source_preview(str(sample_path), camera.camera_code)
    if preview_rel:
        camera.last_preview_path = preview_rel
    camera.status = "READY"
    db.commit()
    db.refresh(camera)
    return camera_to_out(camera)


@router.post("/{camera_id}/test-rtsp", response_model=RtspTestResponse)
def test_camera_rtsp(
    camera_id: int,
    payload: RtspTestRequest,
    _user: User = Depends(require_operator_or_admin),
    db: Session = Depends(get_db),
) -> RtspTestResponse:
    camera = db.get(Camera, camera_id)
    if camera is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found.")

    raw_url = payload.rtsp_url or (camera.source_uri if camera.source_type == "RTSP" else None)
    if not raw_url:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No RTSP URL provided or configured on this camera.",
        )
    try:
        validated = validate_rtsp_url(raw_url)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    reachable, msg = test_rtsp_connection(validated)
    camera.status = "ONLINE" if reachable else "OFFLINE"
    db.commit()

    return RtspTestResponse(
        reachable=reachable,
        masked_url=mask_rtsp_url(validated),
        message=msg,
    )
