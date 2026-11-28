from __future__ import annotations

import csv
import io
import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.models import Bus, Camera, GateEvent
from app.services.alerts_engine import evaluate_event_rules, evaluate_missed_exits


def test_alerts_dashboard_filtering_csv_export_and_rtsp_masking(
    client: TestClient, test_env, admin_headers: dict, operator_headers: dict
):
    # Create bus & RTSP camera with credentials
    bus = client.post(
        "/api/buses",
        headers=admin_headers,
        json={"bus_code": "BUS-007", "registration_number": "MP04 XY 7777", "route_name": "Route 7"},
    ).json()
    cam = client.post(
        "/api/cameras",
        headers=admin_headers,
        json={
            "camera_code": "CAM-RTSP",
            "name": "West Gate RTSP",
            "gate_location": "West Gate",
            "source_type": "RTSP",
            "source_uri": "rtsp://admin:TopSecretPwd@192.168.1.50:554/stream1",
        },
    ).json()

    # Verify RTSP credentials are NEVER exposed in camera API output
    assert "TopSecretPwd" not in str(cam)
    assert cam["masked_source_uri"] == "rtsp://admin:****@192.168.1.50:554/stream1"

    SessionLocal = test_env["SessionLocal"]
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        # Old ENTRY (> 26 hours ago = strictly yesterday) -> triggers POSSIBLE_MISSED_EXIT when evaluated
        ev1 = GateEvent(
            event_uuid=str(uuid.uuid4()),
            camera_id=cam["id"],
            bus_id=bus["id"],
            direction="ENTRY",
            occurred_at=now - timedelta(hours=26),
            original_ocr_text="MP04 XY 7777",
            original_ocr_normalized="MP04XY7777",
            original_ocr_confidence=0.95,
            resolved_plate_text="MP04 XY 7777",
            match_method="EXACT",
            review_status="AUTO_VERIFIED",
            data_source="VIDEO_PIPELINE",
        )
        db.add(ev1)
        db.flush()
        evaluate_missed_exits(db, now=now)

        # Second consecutive ENTRY today -> triggers REPEATED_MOVEMENT
        ev2 = GateEvent(
            event_uuid=str(uuid.uuid4()),
            camera_id=cam["id"],
            bus_id=bus["id"],
            direction="ENTRY",
            occurred_at=now - timedelta(minutes=5),
            original_ocr_text="MP04 XY 7777",
            original_ocr_normalized="MP04XY7777",
            original_ocr_confidence=0.91,
            resolved_plate_text="MP04 XY 7777",
            match_method="EXACT",
            review_status="AUTO_VERIFIED",
            data_source="VIDEO_PIPELINE",
        )
        db.add(ev2)
        db.flush()
        evaluate_event_rules(db, ev2)
        db.commit()
    finally:
        db.close()

    # Dashboard KPIs reflect real DB state
    dash = client.get("/api/dashboard/overview", headers=operator_headers).json()
    assert dash["today_entries"] == 1
    assert dash["today_exits"] == 0
    assert dash["buses_inside"] == 1
    assert dash["open_alerts_count"] >= 2

    # Alerts explicitly labeled rule-based
    alerts = client.get("/api/alerts?status=OPEN", headers=operator_headers).json()
    rule_codes = {a["rule_code"] for a in alerts}
    assert "REPEATED_MOVEMENT" in rule_codes
    assert "POSSIBLE_MISSED_EXIT" in rule_codes
    assert all(a["is_rule_based"] is True for a in alerts)

    # Acknowledge alert
    ack = client.patch(
        f"/api/alerts/{alerts[0]['id']}",
        headers=operator_headers,
        json={"status": "ACKNOWLEDGED", "resolution_note": "Checked with gate guard"},
    )
    assert ack.status_code == 200
    assert ack.json()["status"] == "ACKNOWLEDGED"

    # Event filtering + CSV export
    csv_resp = client.get(
        f"/api/events/export.csv?bus_id={bus['id']}&direction=ENTRY",
        headers=operator_headers,
    )
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]

    rows = list(csv.reader(io.StringIO(csv_resp.content.decode("utf-8-sig"))))
    assert rows[0][0] == "event_id"
    assert len(rows) == 3  # header + 2 ENTRY events

    # Seed demo & clear demo endpoint checks
    seed_resp = client.post("/api/settings/seed-demo", headers=admin_headers)
    assert seed_resp.status_code == 200
    assert seed_resp.json()["demo_events_created"] > 0

    clear_resp = client.post("/api/settings/clear-demo", headers=admin_headers)
    assert clear_resp.status_code == 200
    assert clear_resp.json()["demo_events_removed"] > 0

    # Evidence cleanup endpoint
    cleanup = client.post("/api/settings/cleanup-evidence", headers=admin_headers)
    assert cleanup.status_code == 200
