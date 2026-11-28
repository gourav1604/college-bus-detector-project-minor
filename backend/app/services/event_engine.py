from __future__ import annotations

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Bus, Camera, GateEvent
from app.services.alerts_engine import evaluate_event_rules
from app.services.geometry import (
    DirectionType,
    VirtualLineConfig,
    ZoneType,
    determine_crossing_direction,
)
from app.services.ocr import OCRReading, PlateReader, compute_sharpness, extract_plate_roi
from app.services.plate_utils import match_plate_to_registry, normalize_plate
from app.services.tracker import TrackedObject


@dataclass
class PlateObservation:
    reading: OCRReading
    sharpness: float
    frame_bgr: np.ndarray
    plate_crop_bgr: np.ndarray


@dataclass
class TrackState:
    track_id: int
    stable_zone: Optional[ZoneType] = None
    stable_point: Optional[Tuple[float, float]] = None
    last_point: Optional[Tuple[float, float]] = None
    last_emitted_direction: Optional[DirectionType] = None
    last_emitted_time_sec: float = -1e9
    observations: List[PlateObservation] = field(default_factory=list)
    max_observations: int = 7

    def add_observation(self, obs: PlateObservation) -> None:
        self.observations.append(obs)
        # Maintain a recent sliding window so stale pre-turnaround frames cannot override current plates
        if len(self.observations) > self.max_observations:
            self.observations = self.observations[-self.max_observations :]

    def aggregate_best_ocr(self) -> Tuple[OCRReading, Optional[np.ndarray], Optional[np.ndarray]]:
        if not self.observations:
            return OCRReading("", "", 0.0, "none"), None, None

        votes: Dict[str, float] = defaultdict(float)
        best_obs_by_norm: Dict[str, PlateObservation] = {}
        for obs in self.observations:
            key = obs.reading.normalized_text or "__EMPTY__"
            weight = max(0.05, obs.reading.confidence) * (1.0 + min(obs.sharpness, 400.0) / 1000.0)
            votes[key] += weight
            prev_best = best_obs_by_norm.get(key)
            if prev_best is None or obs.reading.confidence > prev_best.reading.confidence:
                best_obs_by_norm[key] = obs

        # Prefer non-empty candidates when they hold meaningful vote weight
        non_empty_keys = [k for k in votes if k != "__EMPTY__"]
        winner_key = max(non_empty_keys, key=lambda k: votes[k]) if non_empty_keys else "__EMPTY__"
        best_obs = best_obs_by_norm[winner_key]
        return best_obs.reading, best_obs.frame_bgr, best_obs.plate_crop_bgr


@dataclass
class RecentCrossingRecord:
    direction: DirectionType
    normalized_plate: str
    point: Tuple[float, float]
    time_sec: float
    event_id: Optional[int]


class CrossingEventEngine:
    """Stateful crossing, OCR aggregation, duplicate-suppression, and DB persistence engine."""

    def __init__(
        self,
        camera: Camera,
        line_config: VirtualLineConfig,
        plate_reader: Optional[PlateReader],
        ocr_min_confidence: float = 0.55,
        cooldown_sec: int = 30,
        data_source: str = "VIDEO_PIPELINE",
        evidence_dir: Optional[Path] = None,
        job_id: Optional[int] = None,
    ) -> None:
        self.camera = camera
        self.line = line_config
        self.plate_reader = plate_reader
        self.ocr_min_confidence = ocr_min_confidence
        self.cooldown_sec = cooldown_sec
        self.data_source = data_source
        self.evidence_dir = evidence_dir or settings.evidence_path
        self.job_id = job_id

        self.tracks: Dict[int, TrackState] = {}
        self.recent_crossings: List[RecentCrossingRecord] = []
        self.suppressed_duplicates_total: int = 0
        self.last_crossing_banner: Optional[dict] = None

    def process_frame_tracks(
        self,
        frame_bgr: np.ndarray,
        tracked_objects: List[TrackedObject],
        frame_number: int,
        video_time_sec: float,
        db: Optional[Session] = None,
        base_timestamp: Optional[datetime] = None,
    ) -> List[GateEvent]:
        """Update track histories with new detections, perform OCR & crossing checks, and persist events."""
        fh, fw = frame_bgr.shape[:2]
        emitted_events: List[GateEvent] = []
        active_buses_cache: Optional[List[Tuple[int, str, str, str]]] = None

        for obj in tracked_objects:
            state = self.tracks.setdefault(obj.track_id, TrackState(track_id=obj.track_id))

            # Collect plate OCR sample on every few frames or when bbox is well visible
            if self.plate_reader is not None and (len(state.observations) < 3 or frame_number % 3 == 0):
                crop = extract_plate_roi(frame_bgr, (obj.x1, obj.y1, obj.x2, obj.y2))
                if crop.size > 0:
                    reading = self.plate_reader.read_plate(crop)
                    sharpness = compute_sharpness(crop)
                    state.add_observation(
                        PlateObservation(
                            reading=reading,
                            sharpness=sharpness,
                            frame_bgr=frame_bgr.copy(),
                            plate_crop_bgr=crop.copy(),
                        )
                    )

            bx, by = obj.bottom_center
            nx = max(0.0, min(1.0, bx / float(max(fw, 1))))
            ny = max(0.0, min(1.0, by / float(max(fh, 1))))
            curr_point = (nx, ny)
            curr_zone = self.line.classify_zone(nx, ny)

            direction = determine_crossing_direction(
                prev_stable_zone=state.stable_zone,
                current_zone=curr_zone,
                prev_point=state.stable_point,
                curr_point=curr_point,
                line=self.line,
            )

            if direction is not None:
                best_reading, ev_frame, ev_crop = state.aggregate_best_ocr()
                if ev_frame is None:
                    ev_frame = frame_bgr.copy()
                if ev_crop is None:
                    ev_crop = extract_plate_roi(frame_bgr, (obj.x1, obj.y1, obj.x2, obj.y2))

                if db is not None and active_buses_cache is None:
                    active_buses_cache = [
                        (b.id, b.bus_code, b.registration_number, b.normalized_plate)
                        for b in db.query(Bus).filter(Bus.is_active.is_(True)).all()
                    ]

                norm_plate = best_reading.normalized_text
                if self._is_duplicate_crossing(state, direction, norm_plate, curr_point, video_time_sec, db):
                    self.suppressed_duplicates_total += 1
                    state.stable_zone = curr_zone
                    state.stable_point = curr_point
                    state.last_point = curr_point
                    continue

                occurred_at = (base_timestamp or datetime.now(timezone.utc)) + timedelta(seconds=video_time_sec)
                matched = None
                if active_buses_cache is not None and best_reading.confidence >= self.ocr_min_confidence and norm_plate:
                    matched = match_plate_to_registry(best_reading.raw_text or norm_plate, active_buses_cache)

                if db is not None:
                    event = self._persist_event(
                        db=db,
                        obj=obj,
                        direction=direction,
                        occurred_at=occurred_at,
                        frame_number=frame_number,
                        reading=best_reading,
                        matched=matched,
                        ev_frame=ev_frame,
                        ev_crop=ev_crop,
                    )
                    if event is not None:
                        emitted_events.append(event)
                        self.recent_crossings.append(
                            RecentCrossingRecord(
                                direction=direction,
                                normalized_plate=norm_plate,
                                point=curr_point,
                                time_sec=video_time_sec,
                                event_id=event.id,
                            )
                        )
                        self.last_crossing_banner = {
                            "direction": direction,
                            "track_id": obj.track_id,
                            "bus_code": matched.bus_code if matched and matched.bus_code else "UNKNOWN",
                            "plate": event.resolved_plate_text or "UNREADABLE",
                            "frame_number": frame_number,
                        }
                else:
                    # Pure in-memory validation mode (when testing without DB)
                    self.recent_crossings.append(
                        RecentCrossingRecord(
                            direction=direction,
                            normalized_plate=norm_plate,
                            point=curr_point,
                            time_sec=video_time_sec,
                            event_id=None,
                        )
                    )

                state.last_emitted_direction = direction
                state.last_emitted_time_sec = video_time_sec
                state.observations.clear()

            if curr_zone != "DEADBAND":
                state.stable_zone = curr_zone
                state.stable_point = curr_point
            state.last_point = curr_point

        return emitted_events

    def _is_duplicate_crossing(
        self,
        state: TrackState,
        direction: DirectionType,
        normalized_plate: str,
        curr_point: Tuple[float, float],
        video_time_sec: float,
        db: Optional[Session],
    ) -> bool:
        # 1. Same track cannot repeat the same direction within cooldown
        if (
            state.last_emitted_direction == direction
            and (video_time_sec - state.last_emitted_time_sec) < self.cooldown_sec
        ):
            return True

        # 2. Recovering from tracking loss where ByteTrack assigns a new track_id for the same vehicle
        for rec in reversed(self.recent_crossings):
            dt = video_time_sec - rec.time_sec
            if dt > self.cooldown_sec:
                break
            if rec.direction != direction:
                continue

            if normalized_plate and rec.normalized_plate == normalized_plate:
                self._increment_suppressed_db(db, rec.event_id)
                return True

            # Unreadable or partial plate fallback: spatial proximity within 3.5 seconds
            if dt <= 3.5:
                spatial_dist = ((curr_point[0] - rec.point[0]) ** 2 + (curr_point[1] - rec.point[1]) ** 2) ** 0.5
                if spatial_dist < 0.14:
                    self._increment_suppressed_db(db, rec.event_id)
                    return True

        return False

    @staticmethod
    def _increment_suppressed_db(db: Optional[Session], event_id: Optional[int]) -> None:
        if db is None or event_id is None:
            return
        ev = db.get(GateEvent, event_id)
        if ev is not None:
            ev.duplicate_suppressed_count += 1
            db.flush()

    def _persist_event(
        self,
        db: Session,
        obj: TrackedObject,
        direction: DirectionType,
        occurred_at: datetime,
        frame_number: int,
        reading: OCRReading,
        matched,
        ev_frame: np.ndarray,
        ev_crop: np.ndarray,
    ) -> Optional[GateEvent]:
        event_uuid = str(uuid.uuid4())
        self.evidence_dir.mkdir(parents=True, exist_ok=True)

        annotated = ev_frame.copy()
        fh, fw = annotated.shape[:2]
        p1 = (int(self.line.x1 * fw), int(self.line.y1 * fh))
        p2 = (int(self.line.x2 * fw), int(self.line.y2 * fh))
        cv2.line(annotated, p1, p2, (20, 184, 166), 3)
        cv2.rectangle(annotated, (int(obj.x1), int(obj.y1)), (int(obj.x2), int(obj.y2)), (16, 185, 129), 3)
        badge = f"T-{obj.track_id} {direction}"
        if matched and matched.bus_code:
            badge += f" | {matched.bus_code}"
        cv2.putText(
            annotated,
            badge,
            (max(8, int(obj.x1)), max(26, int(obj.y1) - 10)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )

        frame_rel = f"frame_{event_uuid}.jpg"
        plate_rel = f"plate_{event_uuid}.jpg"
        cv2.imwrite(str(self.evidence_dir / frame_rel), annotated, [cv2.IMWRITE_JPEG_QUALITY, 88])
        if ev_crop is not None and ev_crop.size > 0:
            cv2.imwrite(str(self.evidence_dir / plate_rel), ev_crop, [cv2.IMWRITE_JPEG_QUALITY, 92])
        else:
            plate_rel = None  # type: ignore[assignment]

        if matched is not None and matched.bus_id is not None:
            bus_id = matched.bus_id
            resolved_plate = matched.registered_plate
            match_method = matched.match_method
            review_status = "AUTO_VERIFIED" if reading.confidence >= 0.70 else "NEEDS_REVIEW"
        else:
            bus_id = None
            resolved_plate = reading.raw_text or None
            match_method = "UNMATCHED"
            review_status = "UNKNOWN_NEEDS_REVIEW"

        ev = GateEvent(
            event_uuid=event_uuid,
            camera_id=self.camera.id,
            job_id=self.job_id,
            bus_id=bus_id,
            direction=direction,
            occurred_at=occurred_at,
            temp_track_id=obj.track_id,
            frame_number=frame_number,
            original_ocr_text=reading.raw_text or None,
            original_ocr_normalized=reading.normalized_text or None,
            original_ocr_confidence=reading.confidence,
            resolved_plate_text=resolved_plate,
            match_method=match_method,
            review_status=review_status,
            data_source=self.data_source,
            frame_evidence_path=frame_rel,
            plate_evidence_path=plate_rel,
        )
        try:
            db.add(ev)
            db.flush()
            evaluate_event_rules(db, ev)
            db.commit()
            db.refresh(ev)
            return ev
        except IntegrityError:
            db.rollback()
            return None
