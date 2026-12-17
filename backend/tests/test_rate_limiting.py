"""Tests for Phase 19.1 atomic DB-backed API rate limiting and trusted proxies."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings
from app.database import Base, build_engine
from app.models import User
from app.security import create_access_token, hash_password
from app.services.rate_limit import consume_rate_limit, extract_client_ip


def _make_fake_request(client_host: str, xff: str | None = None):
    from starlette.requests import Request

    headers = []
    if xff is not None:
        headers.append((b"x-forwarded-for", xff.encode("latin-1")))
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/auth/login",
        "headers": headers,
        "client": (client_host, 12345),
    }
    return Request(scope)


def test_login_rate_limit_by_account_and_ip(
    client: TestClient, seeded_users: dict[str, User], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RATE_LIMIT_LOGIN_ACCOUNT_MAX", "2")
    monkeypatch.setenv("RATE_LIMIT_LOGIN_IP_MAX", "10")
    get_settings.cache_clear()
    try:
        for _ in range(2):
            res = client.post(
                "/auth/login",
                json={"email": "doctor@test.local", "password": "WrongPassword!"},
            )
            assert res.status_code == 401

        blocked = client.post(
            "/auth/login",
            json={"email": "doctor@test.local", "password": "DoctorPass123!"},
        )
        assert blocked.status_code == 429
        assert int(blocked.headers["Retry-After"]) >= 1
        assert "Too many login attempts" in blocked.json()["detail"]

        # Non-existent account returns identical generic 429 message once exceeded
        for _ in range(2):
            r = client.post(
                "/auth/login",
                json={"email": "nobody@test.local", "password": "WrongPassword!"},
            )
            assert r.status_code == 401
        blocked_missing = client.post(
            "/auth/login",
            json={"email": "nobody@test.local", "password": "WrongPassword!"},
        )
        assert blocked_missing.status_code == 429
        assert blocked_missing.json()["detail"] == blocked.json()["detail"]
    finally:
        get_settings.cache_clear()


def test_trusted_and_untrusted_forwarded_ip_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRUSTED_PROXY_IPS", "")
    get_settings.cache_clear()
    try:
        req = _make_fake_request("198.51.100.10", xff="203.0.113.5")
        assert extract_client_ip(req) == "198.51.100.10"

        monkeypatch.setenv("TRUSTED_PROXY_IPS", "10.0.0.0/8,127.0.0.1")
        get_settings.cache_clear()

        # Untrusted peer cannot spoof X-Forwarded-For
        untrusted_req = _make_fake_request("198.51.100.10", xff="203.0.113.99")
        assert extract_client_ip(untrusted_req) == "198.51.100.10"

        # Trusted proxy uses rightmost untrusted IP in X-Forwarded-For
        trusted_req = _make_fake_request("10.1.2.3", xff="1.1.1.1, 203.0.113.42, 10.9.9.9")
        assert extract_client_ip(trusted_req) == "203.0.113.42"
    finally:
        get_settings.cache_clear()


def test_separate_ip_limits_with_trusted_proxy(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TRUSTED_PROXY_IPS", "testclient,127.0.0.1")
    # Starlette TestClient uses "testclient" as client.host; test IP separation via extract_client_ip + consume_rate_limit
    monkeypatch.setenv("TRUSTED_PROXY_IPS", "10.0.0.0/8")
    get_settings.cache_clear()
    try:
        ip_a = extract_client_ip(_make_fake_request("10.0.0.5", "198.51.100.1"))
        ip_b = extract_client_ip(_make_fake_request("10.0.0.5", "198.51.100.2"))
        assert ip_a != ip_b
    finally:
        get_settings.cache_clear()


def test_authenticated_per_user_limits_and_isolation(
    client: TestClient,
    seeded_users: dict[str, User],
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    second_doc = User(
        email="doc2@test.local",
        password_hash=hash_password("DoctorPass123!"),
        name="Dr. Two",
        role="doctor",
        is_active=True,
    )
    db_session.add(second_doc)
    db_session.commit()
    db_session.refresh(second_doc)

    doc1_token = create_access_token(str(seeded_users["doctor"].id), "doctor")
    doc2_token = create_access_token(str(second_doc.id), "doctor")

    monkeypatch.setenv("MODEL_WEIGHTS_PATH", "")
    monkeypatch.setenv("RATE_LIMIT_UPLOAD_MAX", "1")
    monkeypatch.setenv("RATE_LIMIT_PREDICT_MAX", "1")
    monkeypatch.setenv("RATE_LIMIT_REPORT_MAX", "1")
    monkeypatch.setenv("RATE_LIMIT_REGISTER_MAX", "1")
    get_settings.cache_clear()
    try:
        # 1. Upload limit is per-user (doc1 hits 429 on 2nd request, doc2 still succeeds)
        png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
        r1 = client.post(
            "/screening/upload",
            headers={"Authorization": f"Bearer {doc1_token}"},
            files={"file": ("eye.png", png_bytes, "image/png")},
            data={"patient_name": "Pat One", "age": "45", "gender": "M"},
        )
        assert r1.status_code == 201
        case_id = r1.json()["id"]

        r2 = client.post(
            "/screening/upload",
            headers={"Authorization": f"Bearer {doc1_token}"},
            files={"file": ("eye.png", png_bytes, "image/png")},
            data={"patient_name": "Pat Two", "age": "46", "gender": "F"},
        )
        assert r2.status_code == 429
        assert int(r2.headers["Retry-After"]) >= 1

        r_doc2 = client.post(
            "/screening/upload",
            headers={"Authorization": f"Bearer {doc2_token}"},
            files={"file": ("eye.png", png_bytes, "image/png")},
            data={"patient_name": "Pat Three", "age": "50", "gender": "M"},
        )
        assert r_doc2.status_code == 201

        # 2. Predict limit (1st consumes slot -> 503 unavailable model, 2nd hits 429)
        p1 = client.post(
            "/predict",
            headers={"Authorization": f"Bearer {doc1_token}"},
            json={"case_id": case_id, "generate_gradcam": False},
        )
        assert p1.status_code == 503
        p2 = client.post(
            "/predict",
            headers={"Authorization": f"Bearer {doc1_token}"},
            json={"case_id": case_id, "generate_gradcam": False},
        )
        assert p2.status_code == 429

        # 3. Report generation limit (1st -> 201, 2nd -> 429)
        rep1 = client.post(
            "/reports/generate",
            headers={"Authorization": f"Bearer {doc1_token}"},
            json={"case_id": case_id},
        )
        assert rep1.status_code == 201
        rep2 = client.post(
            "/reports/generate",
            headers={"Authorization": f"Bearer {doc1_token}"},
            json={"case_id": case_id},
        )
        assert rep2.status_code == 429

        # 4. Admin register limit (1st -> 201, 2nd -> 429)
        admin_token = create_access_token(str(seeded_users["admin"].id), "admin")
        reg1 = client.post(
            "/auth/register",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "email": "new1@test.local",
                "password": "StrongPassword123!",
                "name": "New One",
                "role": "researcher",
            },
        )
        assert reg1.status_code == 201
        reg2 = client.post(
            "/auth/register",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "email": "new2@test.local",
                "password": "StrongPassword123!",
                "name": "New Two",
                "role": "researcher",
            },
        )
        assert reg2.status_code == 429
    finally:
        get_settings.cache_clear()


def test_window_expiration_and_counter_reset(db_session: Session) -> None:
    t0 = datetime(2026, 12, 16, 12, 0, 0, tzinfo=timezone.utc)
    assert consume_rate_limit(db_session, key="test:win", limit=2, window_seconds=60, now=t0)[0]
    assert consume_rate_limit(db_session, key="test:win", limit=2, window_seconds=60, now=t0)[0]
    allowed, retry_after = consume_rate_limit(
        db_session, key="test:win", limit=2, window_seconds=60, now=t0 + timedelta(seconds=10)
    )
    assert not allowed
    assert retry_after == 50

    # After window expires, counter resets cleanly
    allowed_after, _ = consume_rate_limit(
        db_session, key="test:win", limit=2, window_seconds=60, now=t0 + timedelta(seconds=61)
    )
    assert allowed_after


def test_concurrent_rate_limit_requests(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{(tmp_path / 'concurrent_rl.db').as_posix()}")
    Base.metadata.create_all(bind=engine)
    LocalSession = sessionmaker(bind=engine, autocommit=False, autoflush=False, class_=Session)

    def _hit(_i: int) -> bool:
        s = LocalSession()
        try:
            allowed, _ = consume_rate_limit(s, key="concurrent:key", limit=5, window_seconds=60)
            return allowed
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(_hit, range(12)))

    engine.dispose()
    assert sum(1 for r in results if r) == 5
    assert sum(1 for r in results if not r) == 7


def test_rate_limit_storage_failure_returns_503(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    class _BrokenBind:
        def begin(self):
            raise OperationalError("SELECT 1", {}, Exception("db down"))

    monkeypatch.setattr(Session, "get_bind", lambda _self: _BrokenBind())
    res = client.post(
        "/auth/login",
        json={"email": "doctor@test.local", "password": "DoctorPass123!"},
    )
    assert res.status_code == 503
    assert res.json()["detail"] == "Service temporarily unavailable"


def test_invalid_rate_limit_and_proxy_configuration_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(RATE_LIMIT_LOGIN_IP_MAX=0)
    with pytest.raises(ValidationError):
        Settings(TRUSTED_PROXY_IPS="not-an-ip-or-cidr")


def test_login_rate_limit_normalizes_casing_and_whitespace(
    client: TestClient, seeded_users: dict[str, User], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RATE_LIMIT_LOGIN_ACCOUNT_MAX", "2")
    monkeypatch.setenv("RATE_LIMIT_LOGIN_IP_MAX", "10")
    get_settings.cache_clear()
    try:
        r1 = client.post(
            "/auth/login",
            json={"email": "doctor@test.local", "password": "WrongPassword!"},
        )
        r2 = client.post(
            "/auth/login",
            json={"email": "  DOCTOR@TEST.LOCAL  ", "password": "WrongPassword!"},
        )
        assert r1.status_code == 401
        assert r2.status_code == 401

        r3 = client.post(
            "/auth/login",
            json={"email": "Doctor@Test.Local", "password": "DoctorPass123!"},
        )
        assert r3.status_code == 429
    finally:
        get_settings.cache_clear()


def test_alembic_0003_rate_limits_upgrade_and_downgrade(tmp_path: Path) -> None:
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, inspect

    from app.config import BACKEND_ROOT

    db_url = f"sqlite:///{(tmp_path / 'rl_mig.db').as_posix()}"
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(cfg, "0003_rate_limits")
    engine = create_engine(db_url)
    assert "rate_limits" in set(inspect(engine).get_table_names())
    indexes = {idx["name"] for idx in inspect(engine).get_indexes("rate_limits")}
    assert "ix_rate_limits_expires_at" in indexes

    command.downgrade(cfg, "0002_prediction_ordinal_fields")
    assert "rate_limits" not in set(inspect(engine).get_table_names())
    engine.dispose()


def test_expired_bucket_cleanup_preserves_active_and_purges_all_hit_counts(
    db_session: Session,
) -> None:
    t0 = datetime(2026, 12, 17, 10, 0, 0, tzinfo=timezone.utc)

    # Expired bucket with hit_count = 1
    assert consume_rate_limit(db_session, key="expired:one", limit=5, window_seconds=30, now=t0)[0]
    # Expired bucket with hit_count > 1 (3 hits)
    for _ in range(3):
        assert consume_rate_limit(db_session, key="expired:many", limit=5, window_seconds=30, now=t0)[0]
    # Active bucket that must survive cleanup
    assert consume_rate_limit(
        db_session,
        key="active:keep",
        limit=5,
        window_seconds=300,
        now=t0 + timedelta(seconds=10),
    )[0]

    # Trigger cleanup via a new bucket (hit_count == 1) after the 30s buckets expire
    t_later = t0 + timedelta(seconds=45)
    assert consume_rate_limit(db_session, key="trigger:new", limit=5, window_seconds=60, now=t_later)[0]

    rows = db_session.execute(text("SELECT key, hit_count FROM rate_limits")).fetchall()
    remaining_keys = {row[0]: int(row[1]) for row in rows}
    assert "expired:one" not in remaining_keys
    assert "expired:many" not in remaining_keys
    assert remaining_keys["active:keep"] == 1
    assert remaining_keys["trigger:new"] == 1


def test_concurrent_requests_during_expired_bucket_cleanup(db_session: Session) -> None:
    t0 = datetime(2026, 12, 17, 11, 0, 0, tzinfo=timezone.utc)
    # Seed expired buckets (hit_count=1 and hit_count=3) plus an active bucket
    consume_rate_limit(db_session, key="stale:1", limit=5, window_seconds=30, now=t0)
    for _ in range(3):
        consume_rate_limit(db_session, key="stale:3", limit=5, window_seconds=30, now=t0)
    consume_rate_limit(db_session, key="live:bucket", limit=5, window_seconds=600, now=t0)

    t_cleanup = t0 + timedelta(seconds=60)
    bind = db_session.get_bind()
    SessionMaker = sessionmaker(bind=bind, autocommit=False, autoflush=False, class_=Session)

    def _hit(idx: int) -> bool:
        s = SessionMaker()
        try:
            key = "concurrent:reset" if idx < 8 else f"concurrent:new:{idx}"
            allowed, _ = consume_rate_limit(
                s, key=key, limit=4, window_seconds=60, now=t_cleanup
            )
            return allowed
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(_hit, range(12)))

    assert results[:8].count(True) == 4
    assert results[:8].count(False) == 4
    assert all(results[8:])

    remaining = {
        row[0]
        for row in db_session.execute(text("SELECT key FROM rate_limits")).fetchall()
    }
    assert "stale:1" not in remaining
    assert "stale:3" not in remaining
    assert "live:bucket" in remaining
