from __future__ import annotations

import numpy as np
from fastapi.testclient import TestClient

from app.models import Camera
from app.services.event_engine import CrossingEventEngine
from app.services.geometry import VirtualLineConfig
from app.services.ocr import OCRReading
from app.services.plate_utils import match_plate_to_registry, normalize_plate
from app.services.tracker import TrackedObject


def test_plate_normalization_and_fuzzy_matching():
    assert normalize_plate(" mp-04 ab 1234 ") == "MP04AB1234"
    assert normalize_plate("KA.01/G-4422") == "KA01G4422"

    registry = [
        (1, "BUS-001", "MP04 AB 1234", "MP04AB1234"),
        (2, "BUS-002", "MP04 CB 2468", "MP04CB2468"),
    ]

    # Exact match
    exact = match_plate_to_registry("mp04-ab 1234", registry)
    assert exact.bus_id == 1
    assert exact.match_method == "EXACT"

    # Common OCR ambiguity (O<->0, B<->8)
    fuzzy = match_plate_to_registry("MPO4 A8 1234", registry)
    assert fuzzy.bus_id == 1
    assert fuzzy.match_method == "OCR_FUZZY"

    # Completely unknown plate must remain UNMATCHED (never guess!)
    unknown = match_plate_to_registry("MH12 XY 9988", registry)
    assert unknown.bus_id is None
    assert unknown.match_method == "UNMATCHED"


class _FixedOCR:
    def __init__(self, raw: str, conf: float):
        self.raw = raw
        self.conf = conf

    def read_plate(self, _crop):
        return OCRReading(self.raw, normalize_plate(self.raw), self.conf, "stub")


def test_low_confidence_unknown_and_manual_review_audit_trail(
    client: TestClient, test_env, admin_headers: dict, operator_headers: dict
):
    # Register bus & camera via API
    bus_resp = client.post(
        "/api/buses",
        headers=admin_headers,
        json={
            "bus_code": "BUS-001",
            "registration_number": "MP04 AB 1234",
            "route_name": "Route 1",
        },
    )
    assert bus_resp.status_code == 201
    bus_id = bus_resp.json()["id"]

    cam_resp = client.post(
        "/api/cameras",
        headers=admin_headers,
        json={"camera_code": "CAM-1", "name": "Gate 1", "gate_location": "Main"},
    )
    assert cam_resp.status_code == 201
    cam_id = cam_resp.json()["id"]

    SessionLocal = test_env["SessionLocal"]
    db = SessionLocal()
    try:
        cam = db.get(Camera, cam_id)
        frame = np.zeros((500, 800, 3), dtype=np.uint8)
        line = VirtualLineConfig(0.10, 0.55, 0.90, 0.55, 0.50, 0.85, 0.025)

        # 1) Borderline low-confidence OCR (< 0.70, >= 0.55) -> matched with NEEDS_REVIEW
        eng_low = CrossingEventEngine(cam, line, _FixedOCR("MP04 AB 1234", 0.61), ocr_min_confidence=0.55)
        low_events = []
        for idx, yn in enumerate([0.25, 0.78]):
            obj = TrackedObject(track_id=1, x1=280, y1=yn * 500 - 120, x2=520, y2=yn * 500, conf=0.9)
            low_events.extend(eng_low.process_frame_tracks(frame, [obj], idx, idx * 0.5, db=db))
        assert len(low_events) == 1
        assert low_events[0].review_status == "NEEDS_REVIEW"
        assert low_events[0].bus_id == bus_id

        # 2) Unreadable / below min confidence (0.28) -> UNKNOWN_NEEDS_REVIEW, bus_id is None
        eng_unk = CrossingEventEngine(cam, line, _FixedOCR("MP?? 9X", 0.28), ocr_min_confidence=0.55)
        unk_events = []
        for idx, yn in enumerate([0.25, 0.78]):
            obj = TrackedObject(track_id=2, x1=280, y1=yn * 500 - 120, x2=520, y2=yn * 500, conf=0.9)
            unk_events.extend(eng_unk.process_frame_tracks(frame, [obj], 10 + idx, 40.0 + idx * 0.5, db=db))
        assert len(unk_events) == 1
        unk_ev_id = unk_events[0].id
        assert unk_events[0].bus_id is None
        assert unk_events[0].review_status == "UNKNOWN_NEEDS_REVIEW"
    finally:
        db.close()

    # Verify unknown event created rule-based UNKNOWN_VEHICLE alert
    alerts_before = client.get("/api/alerts?rule_code=UNKNOWN_VEHICLE", headers=operator_headers).json()
    assert len(alerts_before) == 1
    assert alerts_before[0]["is_rule_based"] is True
    assert alerts_before[0]["status"] == "OPEN"

    # Operator reviews and corrects unknown event -> must NOT overwrite original OCR fields!
    rev_resp = client.post(
        f"/api/events/{unk_ev_id}/review",
        headers=operator_headers,
        json={
            "action": "CORRECT_BUS",
            "bus_id": bus_id,
            "note": "Verified plate visually from gate frame",
        },
    )
    assert rev_resp.status_code == 200
    updated = rev_resp.json()
    assert updated["bus_id"] == bus_id
    assert updated["bus_code"] == "BUS-001"
    assert updated["resolved_plate_text"] == "MP04 AB 1234"
    assert updated["review_status"] == "MANUALLY_CORRECTED"
    # Immutable original OCR fields preserved!
    assert updated["original_ocr_text"] == "MP?? 9X"
    assert updated["original_ocr_confidence"] == 0.28
    assert len(updated["audit_logs"]) == 1
    assert updated["audit_logs"][0]["actor_username"] == "operator"
    assert updated["audit_logs"][0]["action"] == "CORRECT_BUS"

    # Linked UNKNOWN_VEHICLE alert should now be RESOLVED
    alerts_after = client.get("/api/alerts?rule_code=UNKNOWN_VEHICLE", headers=operator_headers).json()
    assert alerts_after[0]["status"] == "RESOLVED"
