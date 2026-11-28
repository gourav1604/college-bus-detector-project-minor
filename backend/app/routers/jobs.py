from __future__ import annotations

import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Camera, User, VideoJob
from app.schemas import JobOut, JobStartRequest
from app.security import mask_rtsp_url, require_operator_or_admin, validate_rtsp_url
from app.services.presenters import job_to_out
from app.services.video_processor import job_manager


router = APIRouter(prefix="/api/jobs", tags=["Video Processing Jobs"])


@router.get("", response_model=list[JobOut])
def list_jobs(
    camera_id: Optional[int] = Query(default=None),
    limit: int = Query(default=30, ge=1, le=200),
    _user: User = Depends(require_operator_or_admin),
    db: Session = Depends(get_db),
) -> list[JobOut]:
    q = db.query(VideoJob)
    if camera_id is not None:
        q = q.filter(VideoJob.camera_id == camera_id)
    jobs = q.order_by(desc(VideoJob.created_at), desc(VideoJob.id)).limit(limit).all()
    return [job_to_out(j) for j in jobs]


@router.post("", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED)
def start_video_job(
    payload: JobStartRequest,
    user: User = Depends(require_operator_or_admin),
    db: Session = Depends(get_db),
) -> JobOut:
    camera = db.get(Camera, payload.camera_id)
    if camera is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found.")
    if not camera.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Camera is deactivated.")

    if payload.rtsp_url:
        try:
            source_path = validate_rtsp_url(payload.rtsp_url)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        source_type = "RTSP"
        source_label = mask_rtsp_url(source_path) or "rtsp://stream"
    else:
        if not camera.source_uri:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Camera has no uploaded video, sample clip, or RTSP stream configured.",
            )
        source_path = camera.source_uri
        if camera.source_type == "RTSP":
            source_type = "RTSP"
            source_label = mask_rtsp_url(source_path) or "rtsp://stream"
        elif camera.source_type == "SYNTHETIC_DEMO":
            source_type = "SYNTHETIC_FIXTURE"
            source_label = Path(source_path).name
        else:
            source_type = "UPLOADED_VIDEO"
            source_label = Path(source_path).name

    job = VideoJob(
        job_uuid=str(uuid.uuid4()),
        camera_id=camera.id,
        created_by_user_id=user.id,
        source_type=source_type,
        source_label=source_label,
        source_path=source_path,
        pipeline_mode=payload.pipeline_mode,
        status="PENDING",
        progress_pct=0.0,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    job_manager.submit_job(job.id, max_frames=payload.max_frames)
    return job_to_out(job)


@router.get("/{job_id}", response_model=JobOut)
def get_job(
    job_id: int,
    _user: User = Depends(require_operator_or_admin),
    db: Session = Depends(get_db),
) -> JobOut:
    job = db.get(VideoJob, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video processing job not found.")
    return job_to_out(job)


@router.post("/{job_id}/cancel", response_model=JobOut)
def cancel_job(
    job_id: int,
    _user: User = Depends(require_operator_or_admin),
    db: Session = Depends(get_db),
) -> JobOut:
    job = db.get(VideoJob, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video processing job not found.")

    if job.status in ("COMPLETED", "FAILED", "CANCELLED"):
        return job_to_out(job)

    job.cancel_requested = True
    if job.status == "PENDING":
        job.status = "CANCELLED"
    db.commit()
    job_manager.request_cancel(job.job_uuid)
    db.refresh(job)
    return job_to_out(job)
