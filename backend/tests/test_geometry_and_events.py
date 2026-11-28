from __future__ import annotations

import numpy as np

from app.models import Bus, Camera
from app.services.event_engine import CrossingEventEngine
from app.services.geometry import VirtualLineConfig
from app.services.ocr import OCRReading
from app.services.plate_utils import normalize_plate
from app.services.tracker import BusTracker, DetectionBox, TrackedObject


class _StaticReader:
    def __init__(self, plate: str, conf: float = 0.92):
        self.plate = plate
        self.conf = conf

    def read_plate(self, _crop):
        return OCRReading(self.plate, normalize_plate(self.plate), self.conf, "stub")


def _make_camera_and_bus(db):
    cam = Camera(
        camera_code="CAM-TEST",
        name="Main Gate",
        gate_location="North Gate",
        source_type="RECORDED_VIDEO",
        line_x1=0.10,
        line_y1=0.55,
        line_x2=0.90,
        line_y2=0.55,
        inside_ref_x=0.50,
        inside_ref_y=0.85,
        hysteresis_margin=0.025,
    )
    bus = Bus(
        bus_code="BUS-001",
        registration_number="MP04 AB 1234",
        normalized_plate="MP04AB1234",
        route_name="Route 1",
        is_active=True,
    )
    db.add_all([cam, bus])
    db.commit()
    db.refresh(cam)
    db.refresh(bus)
    return cam, bus


def test_virtual_line_crossing_both_directions_and_angled_zone(test_env):
    SessionLocal = test_env["SessionLocal"]
    db = SessionLocal()
    try:
        cam, _bus = _make_camera_and_bus(db)
        frame = np.zeros((500, 800, 3), dtype=np.uint8)

        # Test OUTSIDE -> INSIDE = ENTRY
        line = VirtualLineConfig(0.10, 0.55, 0.90, 0.55, 0.50, 0.85, 0.025)
        eng_entry = CrossingEventEngine(cam, line, _StaticReader("MP04 AB 1234"))
        ys_entry = [0.25, 0.35, 0.45, 0.55, 0.65, 0.78]
        ev_entry = []
        for idx, yn in enumerate(ys_entry):
            y2 = yn * 500
            obj = TrackedObject(track_id=1, x1=300, y1=y2 - 120, x2=500, y2=y2, conf=0.9)
            ev_entry.extend(eng_entry.process_frame_tracks(frame, [obj], idx, idx * 0.2, db=db))
        assert len(ev_entry) == 1
        assert ev_entry[0].direction == "ENTRY"

        # Test INSIDE -> OUTSIDE = EXIT
        eng_exit = CrossingEventEngine(cam, line, _StaticReader("MP04 AB 1234"))
        ys_exit = [0.80, 0.70, 0.56, 0.44, 0.32]
        ev_exit = []
        for idx, yn in enumerate(ys_exit):
            y2 = yn * 500
            obj = TrackedObject(track_id=2, x1=300, y1=y2 - 120, x2=500, y2=y2, conf=0.9)
            ev_exit.extend(eng_exit.process_frame_tracks(frame, [obj], 100 + idx, 50.0 + idx * 0.2, db=db))
        assert len(ev_exit) == 1
        assert ev_exit[0].direction == "EXIT"

        # Test angled diagonal virtual line with flipped inside reference (top-left is INSIDE)
        diag_line = VirtualLineConfig(0.20, 0.80, 0.80, 0.20, 0.15, 0.15, 0.025)
        assert diag_line.classify_zone(0.15, 0.15) == "INSIDE"
        assert diag_line.classify_zone(0.85, 0.85) == "OUTSIDE"
    finally:
        db.close()


def test_no_crossing_and_jitter_suppression(test_env):
    SessionLocal = test_env["SessionLocal"]
    db = SessionLocal()
    try:
        cam, _bus = _make_camera_and_bus(db)
        frame = np.zeros((500, 800, 3), dtype=np.uint8)
        line = VirtualLineConfig(0.10, 0.55, 0.90, 0.55, 0.50, 0.85, 0.03)
        eng = CrossingEventEngine(cam, line, _StaticReader("MP04 AB 1234"))

        # 1. Bus approaches in OUTSIDE zone, stops before line, reverses back OUTSIDE -> 0 events
        for idx, yn in enumerate([0.22, 0.30, 0.42, 0.49, 0.43, 0.31]):
            obj = TrackedObject(track_id=10, x1=300, y1=yn * 500 - 100, x2=500, y2=yn * 500, conf=0.9)
            events = eng.process_frame_tracks(frame, [obj], idx, idx * 0.2, db=db)
            assert events == []

        # 2. Bus oscillates tightly right on the line (inside +/- 0.03 deadband: 0.53..0.57) -> 0 events
        for idx, yn in enumerate([0.53, 0.57, 0.54, 0.56, 0.535, 0.565]):
            obj = TrackedObject(track_id=11, x1=300, y1=yn * 500 - 100, x2=500, y2=yn * 500, conf=0.9)
            events = eng.process_frame_tracks(frame, [obj], 20 + idx, 5.0 + idx * 0.2, db=db)
            assert events == []
    finally:
        db.close()


def test_duplicate_suppression_and_tracking_interruption_recovery(test_env):
    SessionLocal = test_env["SessionLocal"]
    db = SessionLocal()
    try:
        cam, _bus = _make_camera_and_bus(db)
        frame = np.zeros((500, 800, 3), dtype=np.uint8)
        line = VirtualLineConfig(0.10, 0.55, 0.90, 0.55, 0.50, 0.85, 0.025)

        # Part A: ByteTrack handles temporary tracking interruption (5 dropped frames mid-crossing)
        tracker = BusTracker(track_high_thresh=0.35, new_track_thresh=0.35, track_buffer=30)
        eng = CrossingEventEngine(cam, line, _StaticReader("MP04 AB 1234"), cooldown_sec=30)

        emitted = []
        y_positions = [0.25, 0.32, 0.40, 0.46, None, None, None, None, None, 0.62, 0.72, 0.82]
        for idx, yn in enumerate(y_positions):
            dets = (
                [DetectionBox(x1=290, y1=yn * 500 - 120, x2=510, y2=yn * 500, conf=0.92)]
                if yn is not None
                else []
            )
            tracks = tracker.update(dets, frame)
            emitted.extend(eng.process_frame_tracks(frame, tracks, idx, idx * 0.2, db=db))

        assert len(emitted) == 1
        assert emitted[0].direction == "ENTRY"

        # Part B: Simulate severe tracking loss where a NEW track_id crosses same direction within cooldown
        # Should be suppressed as duplicate for the same plate + direction
        new_track_ys = [0.40, 0.65]
        suppressed_events = []
        for idx, yn in enumerate(new_track_ys):
            obj = TrackedObject(track_id=999, x1=295, y1=yn * 500 - 120, x2=505, y2=yn * 500, conf=0.91)
            suppressed_events.extend(eng.process_frame_tracks(frame, [obj], 50 + idx, 5.0 + idx * 0.2, db=db))

        assert suppressed_events == []
        assert eng.suppressed_duplicates_total >= 1
        db.refresh(emitted[0])
        assert emitted[0].duplicate_suppressed_count >= 1
    finally:
        db.close()
