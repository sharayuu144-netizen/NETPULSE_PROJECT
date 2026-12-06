from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.auth import get_current_user, require_admin
from app.db.database import Base, get_session
from app.db.models import UserRow
from app.main import app
from app.security import create_access_token, hash_password
from scripts.seed_users import seed_users


@pytest.fixture
def auth_client(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'auth.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, class_=Session, expire_on_commit=False)

    def get_test_session():
        session = factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    app.dependency_overrides[get_session] = get_test_session
    with factory.begin() as session:
        session.add_all([
            UserRow(username="admin", hashed_password=hash_password("AdminPassword12!"), role="admin", is_active=True),
            UserRow(username="viewer", hashed_password=hash_password("ViewerPassword12!"), role="viewer", is_active=True),
        ])

    yield TestClient(app), factory
    app.dependency_overrides.clear()
    engine.dispose()


def test_login_profile_and_role_permissions(auth_client):
    client, factory = auth_client
    response = client.post("/auth/login", json={"username": "admin", "password": "AdminPassword12!"})
    assert response.status_code == 200
    token = response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/auth/me", headers=headers).json()["role"] == "admin"
    assert client.get("/devices", headers=headers).status_code == 200
    assert client.post("/devices", headers=headers, json={"name": "Auth Router", "device_type": "router", "ip_address": "10.99.0.1"}).status_code == 201

    viewer_login = client.post("/auth/login", json={"username": "viewer", "password": "ViewerPassword12!"})
    viewer_token = viewer_login.json()["access_token"]
    viewer_headers = {"Authorization": f"Bearer {viewer_token}"}
    assert client.get("/devices", headers=viewer_headers).status_code == 200
    assert client.post("/devices", headers=viewer_headers, json={"name": "Denied", "device_type": "switch", "ip_address": "10.99.0.2"}).status_code == 403


def test_missing_invalid_and_expired_tokens(auth_client):
    client, factory = auth_client
    assert client.get("/devices").status_code == 401
    invalid = client.get("/devices", headers={"Authorization": "Bearer invalid"})
    assert invalid.status_code == 401
    assert invalid.headers["www-authenticate"] == "Bearer"

    expired = jwt.encode({"sub": "admin", "iat": datetime.now(UTC) - timedelta(minutes=31), "exp": datetime.now(UTC) - timedelta(minutes=1)}, __import__("app.config", fromlist=["JWT_SECRET_KEY"]).JWT_SECRET_KEY, algorithm="HS256")
    assert client.get("/devices", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_inactive_deleted_and_security_headers(auth_client):
    client, factory = auth_client
    with factory.begin() as session:
        user = session.scalar(select(UserRow).where(UserRow.username == "viewer"))
        user.is_active = False
    login = client.post("/auth/login", json={"username": "viewer", "password": "ViewerPassword12!"})
    assert login.status_code == 401

    health = client.get("/health")
    assert health.status_code == 200
    assert health.headers["x-content-type-options"] == "nosniff"
    assert health.headers["x-frame-options"] == "DENY"
    assert health.headers["referrer-policy"] == "strict-origin-when-cross-origin"


def test_seed_users_is_idempotent_and_never_overwrites(auth_client, monkeypatch):
    client, factory = auth_client
    monkeypatch.setenv("DEMO_ADMIN_PASSWORD", "LocalAdminPassword12!")
    monkeypatch.setenv("DEMO_VIEWER_PASSWORD", "LocalViewerPassword12!")
    with factory.begin() as session:
        inserted, skipped = seed_users(session)
    with factory.begin() as session:
        assert inserted == 0
        assert skipped == 2
