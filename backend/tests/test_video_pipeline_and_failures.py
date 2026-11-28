from __future__ import annotations

import json
import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.services.fixture_generator import SyntheticBusMovement, generate_synthetic_gate_video


def _poll_job_until_done(client: TestClient, headers: dict, job_id: int, timeout_sec: float = 25.0) -> dict:
    deadline = time.time() + timeout_sec
    last_data = {}
    while time.time() < deadline:
        resp = client.get(f"/api/jobs/{job_id}", headers=headers)
        assert resp.status_code == 200
        last_data = resp.json()
        if last_data["status"] in ("COMPLETED", "FAILED", "CANCELLED"):
            return last_data
        time.sleep(0.25)
    raise AssertionError(f"Job {job_id} did not finish within {timeout_sec}s; last state: {last_data}")


def test_deterministic_video_upload_pipeline_and_expected_fixture(
    client: TestClient, test_env, admin_headers: dict, operator_headers: dict
):
    fixtures_file = Path(__file__).resolve().parent / "fixtures" / "expected_events.json"
    expected_spec = json.loads(fixtures_file.read_text(encoding="utf-8"))

    # 1. Register expected buses
    b1 = client.post(
        "/api/buses",
        headers=admin_headers,
        json={"bus_code": "BUS-001", "registration_number": "MP04 AB 1234", "route_name": "Route 1"},
    )
    b2 = client.post(
        "/api/buses",
        headers=admin_headers,
        json={"bus_code": "BUS-002", "registration_number": "MP04 CB 2468", "route_name": "Route 2"},
    )
    assert b1.status_code == 201 and b2.status_code == 201

    # 2. Register camera
    cam = client.post(
        "/api/cameras",
        headers=admin_headers,
        json={
            "camera_code": "CAM-GATE-01",
            "name": "Main Gate Camera",
            "gate_location": "Main Gate",
            "line_x1": 0.10,
            "line_y1": 0.55,
            "line_x2": 0.90,
            "line_y2": 0.55,
            "inside_ref_x": 0.50,
            "inside_ref_y": 0.85,
        },
    ).json()
    cam_id = cam["id"]

    # 3. Generate deterministic MP4 fixture matching expected_events.json (+ a non-crossing jittering bus!)
    clip_path = test_env["tmp_path"] / "fixture_gate.mp4"
    generate_synthetic_gate_video(
        output_path=clip_path,
        total_frames=265,
        fps=15.0,
        movements=[
            SyntheticBusMovement("MP04 AB 1234", start_frame=6, end_frame=44, start_y=0.22, end_y=0.88, x_center=0.46),
            SyntheticBusMovement("MP04 CB 2468", start_frame=80, end_frame=118, start_y=0.88, end_y=0.22, x_center=0.56),
            SyntheticBusMovement("MP04 ZZ 9999", start_frame=154, end_frame=192, start_y=0.22, end_y=0.88, x_center=0.46, blur_plate=True),
            # Non-crossing bus oscillating in OUTSIDE zone
            SyntheticBusMovement("MP04 AB 1234", start_frame=226, end_frame=260, start_y=0.35, end_y=0.38, x_center=0.56, jitter_amplitude=0.02),
        ],
    )

    # 4. Upload video via API
    with clip_path.open("rb") as f:
        up_resp = client.post(
            f"/api/cameras/{cam_id}/upload-video",
            headers=operator_headers,
            files={"file": ("fixture_gate.mp4", f, "video/mp4")},
        )
    assert up_resp.status_code == 200
    assert up_resp.json()["preview_url"] is not None

    # 5. Start synthetic_fixture CV job & wait for completion
    job_resp = client.post(
        "/api/jobs",
        headers=operator_headers,
        json={"camera_id": cam_id, "pipeline_mode": "synthetic_fixture"},
    )
    assert job_resp.status_code == 202
    job_id = job_resp.json()["id"]

    final_job = _poll_job_until_done(client, operator_headers, job_id)
    assert final_job["status"] == "COMPLETED", final_job.get("error_message")
    assert final_job["progress_pct"] == 100.0
    assert final_job["processing_fps"] > 0
    assert final_job["events_created_count"] == len(expected_spec["expected_events"])
    assert final_job["latest_frame_url"] is not None

    # 6. Verify persisted events match expected_events.json chronologically
    events_resp = client.get(f"/api/events?camera_id={cam_id}", headers=operator_headers)
    assert events_resp.status_code == 200
    events_chronological = list(reversed(events_resp.json()))
    assert len(events_chronological) == len(expected_spec["expected_events"])

    for got, exp in zip(events_chronological, expected_spec["expected_events"]):
        assert got["direction"] == exp["direction"]
        assert got["bus_code"] == exp["expected_bus_code"]
        assert got["review_status"] == exp["expected_review_status"]
        assert got["temp_track_id"] is not None
        assert got["frame_evidence_url"] is not None
        # Evidence image must be retrievable via static route
        ev_img = client.get(got["frame_evidence_url"])
        assert ev_img.status_code == 200


def test_failure_cases_invalid_video_missing_weights_bad_rtsp_and_cancel(
    client: TestClient, test_env, admin_headers: dict, operator_headers: dict
):
    cam = client.post(
        "/api/cameras",
        headers=admin_headers,
        json={"camera_code": "CAM-FAIL", "name": "Fail Test Gate", "gate_location": "Side Gate"},
    ).json()
    cam_id = cam["id"]

    # 1. Invalid video upload rejected cleanly
    bad_upload = client.post(
        f"/api/cameras/{cam_id}/upload-video",
        headers=operator_headers,
        files={"file": ("not_a_video.mp4", b"this is plain text not mp4 bytes", "video/mp4")},
    )
    assert bad_upload.status_code == 400

    bad_ext = client.post(
        f"/api/cameras/{cam_id}/upload-video",
        headers=operator_headers,
        files={"file": ("script.exe", b"MZ...", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    # 2. Invalid / non-rtsp URL rejected; valid unavailable RTSP fails job AND masks password!
    bad_rtsp_cam = client.post(
        "/api/cameras",
        headers=admin_headers,
        json={
            "camera_code": "CAM-BADURL",
            "name": "Bad Scheme",
            "gate_location": "Gate",
            "source_type": "RTSP",
            "source_uri": "http://example.com/not-rtsp",
        },
    )
    assert bad_rtsp_cam.status_code == 422

    rtsp_job = client.post(
        "/api/jobs",
        headers=operator_headers,
        json={
            "camera_id": cam_id,
            "pipeline_mode": "synthetic_fixture",
            "rtsp_url": "rtsp://guarduser:SuperSecretPass99@127.0.0.1:59999/h264",
            "max_frames": 20,
        },
    )
    assert rtsp_job.status_code == 202
    assert "SuperSecretPass99" not in rtsp_job.json()["source_label"]
    assert "****" in rtsp_job.json()["source_label"]

    rtsp_final = _poll_job_until_done(client, operator_headers, rtsp_job.json()["id"])
    assert rtsp_final["status"] == "FAILED"
    assert "SuperSecretPass99" not in (rtsp_final["error_message"] or "")

    # 3. Missing YOLO model weights in yolo_easyocr mode fails explicitly
    load_sample = client.post(f"/api/cameras/{cam_id}/load-sample-video", headers=operator_headers)
    assert load_sample.status_code == 200

    yolo_job = client.post(
        "/api/jobs",
        headers=operator_headers,
        json={"camera_id": cam_id, "pipeline_mode": "yolo_easyocr"},
    )
    assert yolo_job.status_code == 202
    yolo_final = _poll_job_until_done(client, operator_headers, yolo_job.json()["id"])
    assert yolo_final["status"] == "FAILED"
    assert "YOLO11 weights not found" in (yolo_final["error_message"] or "")

    # 4. Cancellation test: start long synthetic clip and cancel it
    long_clip = test_env["tmp_path"] / "long_clip.mp4"
    generate_synthetic_gate_video(
        long_clip,
        movements=[SyntheticBusMovement("MP04 AB 1234", 5, 290, 0.2, 0.85)],
        total_frames=300,
    )
    with long_clip.open("rb") as f:
        assert (
            client.post(
                f"/api/cameras/{cam_id}/upload-video",
                headers=operator_headers,
                files={"file": ("long_clip.mp4", f, "video/mp4")},
            ).status_code
            == 200
        )
    cancel_job_resp = client.post(
        "/api/jobs",
        headers=operator_headers,
        json={"camera_id": cam_id, "pipeline_mode": "synthetic_fixture"},
    )
    jid = cancel_job_resp.json()["id"]
    cancel_res = client.post(f"/api/jobs/{jid}/cancel", headers=operator_headers)
    assert cancel_res.status_code == 200
    done = _poll_job_until_done(client, operator_headers, jid)
    assert done["status"] in ("CANCELLED", "COMPLETED")


def test_database_error_handled_safely(client: TestClient, operator_headers: dict):
    from sqlalchemy.exc import OperationalError
    from app.database import get_db
    from app.main import app

    orig_override = app.dependency_overrides[get_db]

    class _BrokenSession:
        def get(self, *_args, **_kwargs):
            raise OperationalError("SELECT 1", {}, Exception("simulated disk I/O failure"))

        def query(self, *_args, **_kwargs):
            raise OperationalError("SELECT 1", {}, Exception("simulated disk I/O failure"))

        def close(self):
            pass

    def _broken_db():
        yield _BrokenSession()

    # Keep auth working by checking a fresh request only after auth dependency or passing broken DB on endpoint
    app.dependency_overrides[get_db] = _broken_db
    try:
        resp = client.get("/api/buses", headers=operator_headers)
        assert resp.status_code == 500
        body = resp.json()
        assert "Database operation failed safely" in body["detail"]
    finally:
        app.dependency_overrides[get_db] = orig_override

