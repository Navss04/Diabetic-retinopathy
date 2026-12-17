"""Tests for Phase 19.2 JWT jti issuance, server-side revocation, and logout."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.config import BACKEND_ROOT, get_settings
from app.database import Base, build_engine, get_db
from app.main import app
from app.models import AuditLog, RevokedToken, User
from app.security import create_access_token, decode_access_token, hash_jti, hash_password


def test_jwt_contains_unique_jti(seeded_users: dict[str, User]) -> None:
    uid = str(seeded_users["doctor"].id)
    t1 = create_access_token(uid, "doctor")
    t2 = create_access_token(uid, "doctor")
    p1 = decode_access_token(t1)
    p2 = decode_access_token(t2)

    assert isinstance(p1.get("jti"), str) and len(p1["jti"]) >= 16
    assert isinstance(p2.get("jti"), str) and len(p2["jti"]) >= 16
    assert p1["jti"] != p2["jti"]


def test_logout_revokes_token_idempotently_and_preserves_other_sessions(
    client: TestClient, seeded_users: dict[str, User], db_session: Session
) -> None:
    uid = str(seeded_users["doctor"].id)
    token_a = create_access_token(uid, "doctor")
    token_b = create_access_token(uid, "doctor")

    # Both sessions work initially
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {token_a}"}).status_code == 200
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {token_b}"}).status_code == 200

    # Logout session A (idempotent)
    res1 = client.post("/auth/logout", headers={"Authorization": f"Bearer {token_a}"})
    assert res1.status_code == 200
    assert res1.json() == {"success": True}

    res2 = client.post("/auth/logout", headers={"Authorization": f"Bearer {token_a}"})
    assert res2.status_code == 200

    # Raw token / jti is not stored; only SHA-256(jti) is stored
    jti_a = decode_access_token(token_a)["jti"]
    row = db_session.query(RevokedToken).filter(RevokedToken.jti_hash == hash_jti(jti_a)).first()
    assert row is not None
    assert db_session.query(AuditLog).filter(AuditLog.action == "LOGOUT").count() >= 1

    # Session A is rejected on protected endpoints, while Session B remains valid
    me_a = client.get("/auth/me", headers={"Authorization": f"Bearer {token_a}"})
    assert me_a.status_code == 401
    cases_a = client.get("/cases", headers={"Authorization": f"Bearer {token_a}"})
    assert cases_a.status_code == 401

    me_b = client.get("/auth/me", headers={"Authorization": f"Bearer {token_b}"})
    assert me_b.status_code == 200


def test_revocation_persists_across_app_restart(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'persist_rev.db').as_posix()}"

    # Instance 1: create user, issue token, logout
    engine1 = build_engine(db_url)
    Base.metadata.create_all(bind=engine1)
    Session1 = sessionmaker(bind=engine1, autocommit=False, autoflush=False, class_=Session)
    db1 = Session1()
    doc = User(
        email="persist_doc@test.local",
        password_hash=hash_password("DoctorPass123!"),
        name="Persist Doc",
        role="doctor",
        is_active=True,
    )
    db1.add(doc)
    db1.commit()
    db1.refresh(doc)
    token = create_access_token(str(doc.id), "doctor")

    app.dependency_overrides[get_db] = lambda: db1
    with TestClient(app) as c1:
        assert c1.post("/auth/logout", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    app.dependency_overrides.clear()
    db1.close()
    engine1.dispose()

    # Instance 2: fresh engine & session on same DB rejects revoked token
    engine2 = build_engine(db_url)
    Session2 = sessionmaker(bind=engine2, autocommit=False, autoflush=False, class_=Session)
    db2 = Session2()
    app.dependency_overrides[get_db] = lambda: db2
    with TestClient(app) as c2:
        assert c2.get("/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    app.dependency_overrides.clear()
    db2.close()
    engine2.dispose()


def test_token_without_jti_is_rejected(client: TestClient, seeded_users: dict[str, User]) -> None:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    legacy_payload = {
        "sub": str(seeded_users["doctor"].id),
        "role": "doctor",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=10)).timestamp()),
    }
    legacy_token = jwt.encode(legacy_payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    res = client.get("/auth/me", headers={"Authorization": f"Bearer {legacy_token}"})
    assert res.status_code == 401


def test_revocation_storage_failure_fails_closed(
    client: TestClient, seeded_users: dict[str, User], monkeypatch: pytest.MonkeyPatch
) -> None:
    token = create_access_token(str(seeded_users["doctor"].id), "doctor")

    def _broken_execute(*_args, **_kwargs):
        raise OperationalError("SELECT 1", {}, Exception("revocation db down"))

    monkeypatch.setattr(Session, "execute", _broken_execute)
    res = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 503
    assert res.json()["detail"] == "Authentication service temporarily unavailable"


def test_alembic_0004_revoked_tokens_upgrade_and_downgrade(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'rev_mig.db').as_posix()}"
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(cfg, "0004_revoked_tokens")
    engine = build_engine(db_url)
    assert "revoked_tokens" in set(inspect(engine).get_table_names())
    indexes = {idx["name"] for idx in inspect(engine).get_indexes("revoked_tokens")}
    assert "ix_revoked_tokens_expires_at" in indexes

    command.downgrade(cfg, "0003_rate_limits")
    assert "revoked_tokens" not in set(inspect(engine).get_table_names())
    engine.dispose()
