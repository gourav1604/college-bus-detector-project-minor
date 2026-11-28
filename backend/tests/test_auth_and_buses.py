from __future__ import annotations

from fastapi.testclient import TestClient


def test_login_and_auth_enforcement(client: TestClient, admin_headers: dict, operator_headers: dict):
    # Unauthenticated request must return 401
    r_unauth = client.get("/api/buses")
    assert r_unauth.status_code == 401

    # Invalid token must return 401
    r_bad_tok = client.get("/api/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"})
    assert r_bad_tok.status_code == 401

    # Wrong password must return 401
    r_bad_pw = client.post("/api/auth/login", json={"username": "admin", "password": "wrong-password"})
    assert r_bad_pw.status_code == 401

    # Admin and operator profiles return expected roles
    r_admin = client.get("/api/auth/me", headers=admin_headers)
    assert r_admin.status_code == 200
    assert r_admin.json()["role"] == "admin"

    r_op = client.get("/api/auth/me", headers=operator_headers)
    assert r_op.status_code == 200
    assert r_op.json()["role"] == "operator"


def test_rbac_permissions(client: TestClient, admin_headers: dict, operator_headers: dict):
    # Operator is denied creating buses, cameras, users, or changing settings
    r_bus = client.post(
        "/api/buses",
        headers=operator_headers,
        json={
            "bus_code": "BUS-999",
            "registration_number": "MP04 XY 0001",
            "route_name": "Test Route",
        },
    )
    assert r_bus.status_code == 403

    r_cam = client.post(
        "/api/cameras",
        headers=operator_headers,
        json={
            "camera_code": "CAM-99",
            "name": "North Gate",
            "gate_location": "North",
        },
    )
    assert r_cam.status_code == 403

    r_set = client.patch("/api/settings", headers=operator_headers, json={"campus_name": "Hacked"})
    assert r_set.status_code == 403

    r_users = client.get("/api/auth/users", headers=operator_headers)
    assert r_users.status_code == 403

    # Admin can create user and operator can read buses/events/settings
    r_new_op = client.post(
        "/api/auth/users",
        headers=admin_headers,
        json={
            "username": "guard2",
            "full_name": "Gate Guard 2",
            "role": "operator",
            "password": "Password123!",
        },
    )
    assert r_new_op.status_code == 201
    assert client.get("/api/buses", headers=operator_headers).status_code == 200
    assert client.get("/api/settings", headers=operator_headers).status_code == 200


def test_bus_crud_search_deactivate_and_duplicate_rejection(
    client: TestClient, admin_headers: dict, operator_headers: dict
):
    # Create bus
    create_resp = client.post(
        "/api/buses",
        headers=admin_headers,
        json={
            "bus_code": "bus-001",
            "registration_number": "mp-04 ab 1234",
            "route_name": "Route 1 — MP Nagar",
            "driver_name": "Ramesh",
            "capacity": 50,
        },
    )
    assert create_resp.status_code == 201
    bus = create_resp.json()
    assert bus["bus_code"] == "BUS-001"
    assert bus["normalized_plate"] == "MP04AB1234"
    assert bus["current_status"] == "UNKNOWN"
    bus_id = bus["id"]

    # Reject duplicate normalized plate regardless of spaces/hyphens/casing
    dup_plate = client.post(
        "/api/buses",
        headers=admin_headers,
        json={
            "bus_code": "BUS-002",
            "registration_number": "MP 04AB-1234",
            "route_name": "Route 2",
        },
    )
    assert dup_plate.status_code == 409

    # Reject duplicate bus code
    dup_code = client.post(
        "/api/buses",
        headers=admin_headers,
        json={
            "bus_code": "BUS-001",
            "registration_number": "MP04 CD 5678",
            "route_name": "Route 2",
        },
    )
    assert dup_code.status_code == 409

    # Edit bus
    patch_resp = client.patch(
        f"/api/buses/{bus_id}",
        headers=admin_headers,
        json={"route_name": "Route 1 — Updated Express", "capacity": 54},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["route_name"] == "Route 1 — Updated Express"
    assert patch_resp.json()["capacity"] == 54

    # Search by plate fragment
    search_resp = client.get("/api/buses?search=AB1234", headers=operator_headers)
    assert search_resp.status_code == 200
    assert len(search_resp.json()) == 1

    # Deactivate bus -> forbidden for operator, allowed for admin
    assert client.post(f"/api/buses/{bus_id}/deactivate", headers=operator_headers).status_code == 403
    deact = client.post(f"/api/buses/{bus_id}/deactivate", headers=admin_headers)
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False

    # Filter active only returns empty
    active_list = client.get("/api/buses?is_active=true", headers=operator_headers)
    assert active_list.status_code == 200
    assert active_list.json() == []

    # Reactivate
    react = client.post(f"/api/buses/{bus_id}/activate", headers=admin_headers)
    assert react.status_code == 200
    assert react.json()["is_active"] is True
