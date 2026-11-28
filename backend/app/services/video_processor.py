from __future__ import annotations

import json
import os
import socket
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, Optional
from urllib.parse import urlparse

import cv2
import numpy as np
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.database import SessionLocal
from app.models import Camera, GateEvent, SystemSetting, VideoJob
from app.security import mask_rtsp_url
from app.services.detector import FixtureBusDetector, ModelWeightsMissingError, YOLO11BusDetector
from app.services.event_engine import CrossingEventEngine
from app.services.geometry import VirtualLineConfig
from app.services.ocr import EasyOCRPlateReader, FixtureTemplatePlateReader, OCRWeightsMissingError
from app.services.tracker import BusTracker


class VideoJobManager:
    """Manages asynchronous background video-processing jobs with cancellation and progress telemetry."""

    def __init__(self, max_workers: int = 2) -> None:
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="bus-cv")
        self._lock = threading.Lock()
        self._cancel_flags: Dict[str, threading.Event] = {}

    def submit_job(
        self,
        job_id: int,
        session_factory: Optional[sessionmaker[Session]] = None,
        max_frames: Optional[int] = None,
    ) -> None:
        from app import database as db_module

        sf = session_factory or db_module.SessionLocal
        with self._lock:
            cancel_ev = threading.Event()
            # Retrieve uuid synchronously to register cancellation event
            db = sf()
            try:
                job = db.get(VideoJob, job_id)
                if job is None:
                    return
                self._cancel_flags[job.job_uuid] = cancel_ev
            finally:
                db.close()

        self._executor.submit(self._run_job_safe, job_id, sf, cancel_ev, max_frames)

    def request_cancel(self, job_uuid: str) -> None:
        with self._lock:
            ev = self._cancel_flags.get(job_uuid)
            if ev is not None:
                ev.set()

    def _run_job_safe(
        self,
        job_id: int,
        session_factory: sessionmaker[Session],
        cancel_ev: threading.Event,
        max_frames: Optional[int],
    ) -> None:
        db = session_factory()
        job_uuid = ""
        camera_id: Optional[int] = None
        try:
            job = db.get(VideoJob, job_id)
            if job is None:
                return
            job_uuid = job.job_uuid
            camera_id = job.camera_id
            camera = db.get(Camera, job.camera_id)
            if camera is None:
                raise RuntimeError("Associated camera record no longer exists.")

            job.status = "RUNNING"
            job.started_at = datetime.now(timezone.utc)
            camera.status = "PROCESSING"
            db.commit()

            self._process_video(db, job, camera, cancel_ev, max_frames)

        except (ModelWeightsMissingError, OCRWeightsMissingError) as exc:
            self._fail_job(db, job_id, camera_id, str(exc), camera_status="READY")
        except Exception as exc:
            # Never leak credentials in error strings
            safe_msg = str(exc)
            if job_id:
                job_obj = db.get(VideoJob, job_id)
                if job_obj and job_obj.source_type == "RTSP":
                    safe_msg = safe_msg.replace(job_obj.source_path, mask_rtsp_url(job_obj.source_path) or "rtsp://***")
            cam_status = "OFFLINE" if ("RTSP" in safe_msg or "stream" in safe_msg.lower()) else "ERROR"
            self._fail_job(db, job_id, camera_id, safe_msg, camera_status=cam_status)
        finally:
            if job_uuid:
                with self._lock:
                    self._cancel_flags.pop(job_uuid, None)
            db.close()

    @staticmethod
    def _fail_job(
        db: Session,
        job_id: int,
        camera_id: Optional[int],
        message: str,
        camera_status: str = "ERROR",
    ) -> None:
        db.rollback()
        job = db.get(VideoJob, job_id)
        if job is not None:
            job.status = "FAILED"
            job.error_message = message
            job.completed_at = datetime.now(timezone.utc)
        if camera_id is not None:
            cam = db.get(Camera, camera_id)
            if cam is not None:
                cam.status = camera_status
        db.commit()

    def _build_pipeline(self, db: Session, pipeline_mode: str):
        det_conf = _read_float_setting(db, "detection_conf_threshold", settings.DETECTION_CONF_THRESHOLD)
        ocr_min = _read_float_setting(db, "ocr_min_confidence", settings.OCR_MIN_CONFIDENCE)
        cooldown = int(_read_float_setting(db, "duplicate_event_cooldown_sec", float(settings.DUPLICATE_EVENT_COOLDOWN_SEC)))

        if pipeline_mode == "synthetic_fixture":
            detector = FixtureBusDetector()
            ocr_reader = FixtureTemplatePlateReader()
            data_source = "SYNTHETIC_FIXTURE"
        else:
            # Both 'yolo_easyocr' and 'auto' require genuine YOLO11 + EasyOCR weights
            detector = YOLO11BusDetector(settings.yolo_weights_path, conf_threshold=det_conf)
            ocr_reader = EasyOCRPlateReader(allow_download=False)
            data_source = "VIDEO_PIPELINE"

        tracker = BusTracker(
            track_high_thresh=det_conf,
            new_track_thresh=det_conf,
            track_buffer=settings.TRACK_BUFFER_FRAMES,
        )
        return detector, tracker, ocr_reader, ocr_min, cooldown, data_source

    def _process_video(
        self,
        db: Session,
        job: VideoJob,
        camera: Camera,
        cancel_ev: threading.Event,
        max_frames: Optional[int],
    ) -> None:
        detector, tracker, ocr_reader, ocr_min, cooldown, data_source = self._build_pipeline(db, job.pipeline_mode)

        source_path = job.source_path
        if job.source_type != "RTSP" and not Path(source_path).exists():
            raise FileNotFoundError(f"Video file '{job.source_label}' does not exist on disk.")

        if job.source_type == "RTSP":
            _verify_rtsp_tcp_reachable(source_path)
            os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp|stimeout;4000000")

        cap = _open_video_capture(source_path, is_rtsp=(job.source_type == "RTSP"))
        if not cap.isOpened():
            if job.source_type == "RTSP":
                raise ConnectionError(
                    f"Unable to connect to RTSP stream '{mask_rtsp_url(source_path)}'. "
                    "Verify camera network reachability, port, and stream path."
                )
            raise ValueError(
                f"Uploaded video '{job.source_label}' could not be decoded by OpenCV. "
                "Verify the file is a valid MP4/AVI/MOV video."
            )

        try:
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
            if fps <= 0.1 or fps > 120.0:
                fps = 15.0
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            if job.source_type == "RTSP" or total_frames <= 0:
                total_frames = max_frames or 450

            job.total_frames = total_frames
            db.commit()

            margin = camera.hysteresis_margin or _read_float_setting(
                db, "line_hysteresis_margin", settings.LINE_HYSTERESIS_MARGIN
            )
            line_cfg = VirtualLineConfig(
                x1=camera.line_x1,
                y1=camera.line_y1,
                x2=camera.line_x2,
                y2=camera.line_y2,
                inside_ref_x=camera.inside_ref_x,
                inside_ref_y=camera.inside_ref_y,
                hysteresis_margin=margin,
            )

            engine = CrossingEventEngine(
                camera=camera,
                line_config=line_cfg,
                plate_reader=ocr_reader,
                ocr_min_confidence=ocr_min,
                cooldown_sec=cooldown,
                data_source=data_source,
                evidence_dir=settings.evidence_path,
                job_id=job.id,
            )

            jobs_ev_dir = settings.evidence_path / "jobs"
            jobs_ev_dir.mkdir(parents=True, exist_ok=True)
            live_frame_rel = f"jobs/job_{job.job_uuid}_live.jpg"
            live_frame_abs = settings.evidence_path / live_frame_rel

            frame_stride = 1 if job.pipeline_mode == "synthetic_fixture" else max(1, settings.FRAME_STRIDE)
            frame_idx = 0
            processed_count = 0
            detections_total = 0
            events_total = 0
            start_wall = time.perf_counter()
            base_ts = datetime.now(timezone.utc)
            last_persist_wall = start_wall

            while True:
                db.refresh(job)
                if cancel_ev.is_set() or job.cancel_requested:
                    job.status = "CANCELLED"
                    job.completed_at = datetime.now(timezone.utc)
                    camera.status = "READY"
                    db.commit()
                    return

                ok, frame = cap.read()
                if not ok or frame is None:
                    if frame_idx == 0:
                        if job.source_type == "RTSP":
                            raise ConnectionError(
                                f"RTSP stream '{mask_rtsp_url(source_path)}' opened but yielded no video frames."
                            )
                        raise ValueError(f"Video file '{job.source_label}' contains zero readable frames.")
                    break

                if max_frames is not None and frame_idx >= max_frames:
                    break

                if frame_idx % frame_stride == 0:
                    boxes = detector.detect(frame)
                    detections_total += len(boxes)
                    tracked = tracker.update(boxes, frame)
                    new_events = engine.process_frame_tracks(
                        frame_bgr=frame,
                        tracked_objects=tracked,
                        frame_number=frame_idx,
                        video_time_sec=frame_idx / fps,
                        db=db,
                        base_timestamp=base_ts,
                    )
                    events_total += len(new_events)
                    processed_count += 1

                    # Render live annotated frame & telemetry every few processed frames
                    now_wall = time.perf_counter()
                    if processed_count == 1 or (now_wall - last_persist_wall) >= 0.25 or len(new_events) > 0:
                        annotated = _render_live_overlay(frame, tracked, line_cfg, engine.last_crossing_banner)
                        cv2.imwrite(str(live_frame_abs), annotated, [cv2.IMWRITE_JPEG_QUALITY, 82])
                        camera.last_preview_path = live_frame_rel

                        fh, fw = frame.shape[:2]
                        telemetry = {
                            "frame_number": frame_idx,
                            "detector_mode": detector.mode_label,
                            "active_tracks": [
                                {
                                    "track_id": t.track_id,
                                    "x1": round(t.x1 / max(fw, 1), 4),
                                    "y1": round(t.y1 / max(fh, 1), 4),
                                    "x2": round(t.x2 / max(fw, 1), 4),
                                    "y2": round(t.y2 / max(fh, 1), 4),
                                    "conf": round(t.conf, 2),
                                }
                                for t in tracked
                            ],
                            "last_crossing": engine.last_crossing_banner,
                            "suppressed_duplicates": engine.suppressed_duplicates_total,
                        }

                        elapsed = max(0.01, now_wall - start_wall)
                        job.processed_frames = frame_idx + 1
                        job.progress_pct = min(99.0, ((frame_idx + 1) / float(max(total_frames, 1))) * 100.0)
                        job.processing_fps = processed_count / elapsed
                        job.detections_count = detections_total
                        job.events_created_count = events_total
                        job.latest_frame_path = live_frame_rel
                        job.live_telemetry_json = json.dumps(telemetry)
                        db.commit()
                        last_persist_wall = now_wall

                frame_idx += 1

            elapsed = max(0.01, time.perf_counter() - start_wall)
            job.status = "COMPLETED"
            job.progress_pct = 100.0
            job.total_frames = max(job.total_frames, frame_idx)
            job.processed_frames = frame_idx
            job.processing_fps = processed_count / elapsed
            job.detections_count = detections_total
            job.events_created_count = events_total
            job.completed_at = datetime.now(timezone.utc)
            camera.status = "ONLINE" if job.source_type == "RTSP" else "READY"
            db.commit()
        finally:
            cap.release()


def _render_live_overlay(frame_bgr: np.ndarray, tracked, line_cfg: VirtualLineConfig, last_banner: Optional[dict]) -> np.ndarray:
    img = frame_bgr.copy()
    fh, fw = img.shape[:2]
    p1 = (int(line_cfg.x1 * fw), int(line_cfg.y1 * fh))
    p2 = (int(line_cfg.x2 * fw), int(line_cfg.y2 * fh))
    cv2.line(img, p1, p2, (20, 184, 166), 3)

    # Inside ref indicator
    rx, ry = int(line_cfg.inside_ref_x * fw), int(line_cfg.inside_ref_y * fh)
    cv2.circle(img, (rx, ry), 6, (16, 185, 129), -1)
    cv2.putText(img, "INSIDE ZONE", (max(8, rx - 55), max(22, ry - 12)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (16, 185, 129), 2)

    for t in tracked:
        x1, y1, x2, y2 = int(t.x1), int(t.y1), int(t.x2), int(t.y2)
        cv2.rectangle(img, (x1, y1), (x2, y2), (56, 189, 248), 2)
        cv2.putText(
            img,
            f"ID:{t.track_id} ({t.conf:.2f})",
            (max(4, x1), max(20, y1 - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (56, 189, 248),
            2,
            cv2.LINE_AA,
        )

    if last_banner:
        label = f"LAST: {last_banner.get('direction')} | {last_banner.get('bus_code')} ({last_banner.get('plate')})"
        cv2.rectangle(img, (10, 10), (min(fw - 10, 520), 42), (15, 23, 42), -1)
        cv2.putText(img, label, (18, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.58, (20, 184, 166), 2, cv2.LINE_AA)

    return img


def _read_float_setting(db: Session, key: str, default: float) -> float:
    row = db.get(SystemSetting, key)
    if row is None:
        return default
    try:
        return float(row.value)
    except ValueError:
        return default


def capture_source_preview(source_uri: str, camera_code: str) -> Optional[str]:
    """Capture frame 0 from an uploaded video or RTSP source as camera calibration snapshot."""
    cap = cv2.VideoCapture(source_uri)
    if not cap.isOpened():
        return None
    try:
        ok, frame = cap.read()
        if not ok or frame is None:
            return None
        previews_dir = settings.evidence_path / "previews"
        previews_dir.mkdir(parents=True, exist_ok=True)
        rel_path = f"previews/{camera_code.lower()}_{uuid.uuid4().hex[:8]}.jpg"
        cv2.imwrite(str(settings.evidence_path / rel_path), frame, [cv2.IMWRITE_JPEG_QUALITY, 86])
        return rel_path
    finally:
        cap.release()


def _verify_rtsp_tcp_reachable(rtsp_url: str, timeout_sec: float = 2.5) -> None:
    parsed = urlparse(rtsp_url)
    host = parsed.hostname
    port = parsed.port or (322 if parsed.scheme.lower() == "rtsps" else 554)
    if not host:
        raise ConnectionError("Invalid RTSP URL: missing camera host.")
    try:
        with socket.create_connection((host, port), timeout=timeout_sec):
            return
    except OSError as exc:
        raise ConnectionError(
            f"Unable to connect to RTSP stream '{mask_rtsp_url(rtsp_url)}': host {host}:{port} is unreachable."
        ) from exc


def _open_video_capture(source_path: str, is_rtsp: bool = False) -> cv2.VideoCapture:
    if is_rtsp:
        try:
            return cv2.VideoCapture(
                source_path,
                cv2.CAP_FFMPEG,
                [
                    cv2.CAP_PROP_OPEN_TIMEOUT_MSEC,
                    4000,
                    cv2.CAP_PROP_READ_TIMEOUT_MSEC,
                    4000,
                ],
            )
        except Exception:
            return cv2.VideoCapture(source_path)
    return cv2.VideoCapture(source_path)


def test_rtsp_connection(rtsp_url: str) -> tuple[bool, str]:
    """Test whether an RTSP camera stream responds with at least one decodable frame."""
    try:
        _verify_rtsp_tcp_reachable(rtsp_url)
    except ConnectionError as exc:
        return False, str(exc)

    os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp|stimeout;4000000")
    cap = _open_video_capture(rtsp_url, is_rtsp=True)
    if not cap.isOpened():
        return False, "Stream unreachable or failed RTSP handshake."
    try:
        ok, frame = cap.read()
        if not ok or frame is None:
            return False, "Connected to RTSP socket, but no video frames were decoded."
        h, w = frame.shape[:2]
        return True, f"Stream online ({w}x{h} frame decoded successfully)."
    finally:
        cap.release()


def cleanup_expired_evidence(db: Session, retention_days: int) -> dict[str, int]:
    """Delete evidence image files older than retention_days while preserving database audit history."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    cutoff_ts = cutoff.timestamp()
    removed_files = 0

    for sub_dir in [settings.evidence_path, settings.evidence_path / "jobs"]:
        if not sub_dir.exists():
            continue
        for item in sub_dir.iterdir():
            if not item.is_file() or item.name.startswith("."):
                continue
            if item.stat().st_mtime < cutoff_ts:
                try:
                    item.unlink()
                    removed_files += 1
                except OSError:
                    pass

    old_events = db.query(GateEvent).filter(GateEvent.occurred_at < cutoff).all()
    cleared_refs = 0
    for ev in old_events:
        if ev.frame_evidence_path and not (settings.evidence_path / ev.frame_evidence_path).exists():
            ev.frame_evidence_path = None
            cleared_refs += 1
        if ev.plate_evidence_path and not (settings.evidence_path / ev.plate_evidence_path).exists():
            ev.plate_evidence_path = None
            cleared_refs += 1
    db.commit()
    return {"deleted_files": removed_files, "cleared_event_refs": cleared_refs}


job_manager = VideoJobManager()
