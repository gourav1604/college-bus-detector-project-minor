from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ["APP_ENV"] = "test"

from app import database as db_module
from app.config import settings
from app.database import Base, build_engine, get_db
from app.main import app
from app.seed import ensure_bootstrap_users_and_settings


@pytest.fixture()
def test_env(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "test_bus_monitor.db"
    test_url = f"sqlite:///{db_file.as_posix()}"

    data_dir = tmp_path / "data"
    models_dir = tmp_path / "models"
    (data_dir / "uploads").mkdir(parents=True, exist_ok=True)
    (data_dir / "evidence").mkdir(parents=True, exist_ok=True)
    (data_dir / "samples").mkdir(parents=True, exist_ok=True)
    models_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(settings, "APP_ENV", "test")
    monkeypatch.setattr(settings, "DATABASE_URL", test_url)
    monkeypatch.setattr(settings, "DATA_DIR", str(data_dir))
    monkeypatch.setattr(settings, "MODELS_DIR", str(models_dir))
    monkeypatch.setattr(settings, "YOLO_MODEL_PATH", str(models_dir / "yolo11n.pt"))

    test_engine = build_engine(test_url)
    TestSessionLocal = sessionmaker(bind=test_engine, autocommit=False, autoflush=False)

    monkeypatch.setattr(db_module, "engine", test_engine)
    monkeypatch.setattr(db_module, "SessionLocal", TestSessionLocal)

    Base.metadata.create_all(bind=test_engine)

    db = TestSessionLocal()
    try:
        ensure_bootstrap_users_and_settings(db)
    finally:
        db.close()

    def _override_get_db():
        session = TestSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _override_get_db

    try:
        yield {
            "engine": test_engine,
            "SessionLocal": TestSessionLocal,
            "tmp_path": tmp_path,
            "data_dir": data_dir,
            "models_dir": models_dir,
        }
    finally:
        app.dependency_overrides.clear()
        test_engine.dispose()


@pytest.fixture()
def client(test_env):
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def admin_headers(client: TestClient) -> dict[str, str]:
    return _login(client, settings.BOOTSTRAP_ADMIN_USERNAME, settings.BOOTSTRAP_ADMIN_PASSWORD)


@pytest.fixture()
def operator_headers(client: TestClient) -> dict[str, str]:
    return _login(client, settings.BOOTSTRAP_OPERATOR_USERNAME, settings.BOOTSTRAP_OPERATOR_PASSWORD)
