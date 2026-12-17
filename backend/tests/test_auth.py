"""Tests for JWT authentication, RBAC, and health reporting."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AuditLog, User
from app.security import create_access_token


def test_health_reports_model_unavailable(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MODEL_WEIGHTS_PATH", "")
    get_settings.cache_clear()
    try:
        res = client.get("/health")
        assert res.status_code == 200
        body = res.json()
        assert body["database"] == "connected"
        assert body["model_status"] == "unavailable"
    finally:
        get_settings.cache_clear()


def test_login_success_and_audit_log(
    client: TestClient, seeded_users: dict[str, User], db_session: Session
) -> None:
    res = client.post(
        "/auth/login",
        json={"email": "doctor@test.local", "password": "DoctorPass123!"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["token_type"] == "bearer"
    assert data["user"]["email"] == "doctor@test.local"
    assert data["user"]["role"] == "doctor"

    me = client.get("/auth/me", headers={"Authorization": f"Bearer {data['access_token']}"})
    assert me.status_code == 200
    assert me.json()["email"] == "doctor@test.local"

    logs = db_session.query(AuditLog).filter(AuditLog.action == "LOGIN").all()
    assert len(logs) == 1


def test_login_rejects_wrong_password_and_inactive_user(
    client: TestClient, seeded_users: dict[str, User]
) -> None:
    bad_pw = client.post(
        "/auth/login",
        json={"email": "doctor@test.local", "password": "WrongPassword"},
    )
    assert bad_pw.status_code == 401

    inactive = client.post(
        "/auth/login",
        json={"email": "inactive@test.local", "password": "InactivePass123!"},
    )
    assert inactive.status_code == 403


def test_auth_me_rejects_missing_or_expired_token(
    client: TestClient, seeded_users: dict[str, User]
) -> None:
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer not-a-jwt"}).status_code == 401

    expired = create_access_token(
        subject=str(seeded_users["doctor"].id),
        role="doctor",
        expires_delta=timedelta(seconds=-10),
    )
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_rbac_register_requires_admin_role(
    client: TestClient, seeded_users: dict[str, User]
) -> None:
    doc_login = client.post(
        "/auth/login",
        json={"email": "doctor@test.local", "password": "DoctorPass123!"},
    )
    doc_token = doc_login.json()["access_token"]

    forbidden = client.post(
        "/auth/register",
        headers={"Authorization": f"Bearer {doc_token}"},
        json={
            "email": "new_researcher@test.local",
            "password": "ResearchPass123!",
            "name": "Researcher",
            "role": "researcher",
        },
    )
    assert forbidden.status_code == 403

    admin_login = client.post(
        "/auth/login",
        json={"email": "admin@test.local", "password": "AdminPass123!"},
    )
    admin_token = admin_login.json()["access_token"]

    created = client.post(
        "/auth/register",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "email": "new_researcher@test.local",
            "password": "ResearchPass123!",
            "name": "Researcher",
            "role": "researcher",
        },
    )
    assert created.status_code == 201
    assert created.json()["role"] == "researcher"
