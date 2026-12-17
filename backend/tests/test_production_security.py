"""Phase 19.3 tests for production HTTPS, database, trusted host/proxy, CORS, and JWT lifetime."""

from datetime import timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.config import Settings
from app.main import create_app
from app.models import User
from app.security import create_access_token, decode_access_token


def _valid_prod_kwargs(**overrides) -> dict:
    base = {
        "_env_file": None,
        "ENVIRONMENT": "production",
        "DEBUG": False,
        "DATABASE_URL": "postgresql+psycopg://appuser:strongpass@db.internal:5432/off_by_one",
        "JWT_SECRET_KEY": "a-very-strong-production-secret-at-least-32-chars",
        "ALLOWED_HOSTS": "api.offbyone.example",
        "CORS_ORIGINS": "https://app.offbyone.example",
        "ENFORCE_HTTPS": True,
        "TRUSTED_PROXY_IPS": "10.0.0.0/8",
    }
    base.update(overrides)
    return base


def test_development_http_and_sqlite_configuration_allowed() -> None:
    dev = Settings(
        _env_file=None,
        ENVIRONMENT="development",
        DATABASE_URL="sqlite:///./data/off_by_one.db",
        CORS_ORIGINS="http://localhost:3000",
        ALLOWED_HOSTS="localhost,127.0.0.1,testserver",
        ENFORCE_HTTPS=False,
    )
    assert dev.ENVIRONMENT == "development"
    assert dev.ENFORCE_HTTPS is False
    assert dev.DATABASE_URL.startswith("sqlite:///")


def test_production_rejects_sqlite_localhost_and_invalid_database_urls() -> None:
    with pytest.raises(ValidationError, match="SQLite DATABASE_URL is not allowed"):
        Settings(**_valid_prod_kwargs(DATABASE_URL="sqlite:///./data/off_by_one.db"))

    for host in ("localhost", "127.0.0.1", "[::1]", "0.0.0.0"):
        with pytest.raises(ValidationError, match="localhost or loopback"):
            Settings(
                **_valid_prod_kwargs(
                    DATABASE_URL=f"postgresql+psycopg://appuser:strongpass@{host}:5432/off_by_one"
                )
            )

    with pytest.raises(ValidationError, match="DATABASE_URL must not be empty"):
        Settings(**_valid_prod_kwargs(DATABASE_URL="   "))

    with pytest.raises(ValidationError, match="not a valid database URL"):
        Settings(**_valid_prod_kwargs(DATABASE_URL="not-a-url-at-all"))

    with pytest.raises(ValidationError, match="must use PostgreSQL"):
        Settings(**_valid_prod_kwargs(DATABASE_URL="mysql+pymysql://u:p@db.internal:3306/app"))


def test_production_rejects_debug_wildcard_cors_http_cors_and_invalid_env() -> None:
    with pytest.raises(ValidationError, match="DEBUG must be False"):
        Settings(**_valid_prod_kwargs(DEBUG=True))

    with pytest.raises(ValidationError, match="ALLOWED_HOSTS"):
        Settings(**_valid_prod_kwargs(ALLOWED_HOSTS="*"))

    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        Settings(**_valid_prod_kwargs(CORS_ORIGINS="*"))

    with pytest.raises(ValidationError, match="must use https://"):
        Settings(**_valid_prod_kwargs(CORS_ORIGINS="http://app.offbyone.example"))

    with pytest.raises(ValidationError, match="must not allow localhost"):
        Settings(**_valid_prod_kwargs(CORS_ORIGINS="https://localhost:3000"))

    with pytest.raises(ValidationError, match="ENVIRONMENT must be one of"):
        Settings(_env_file=None, ENVIRONMENT="prod-invalid")


def test_jwt_lifetime_configuration_and_login_expires_in(
    client: TestClient,
    seeded_users: dict[str, User],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, JWT_EXPIRE_MINUTES=0)

    with pytest.raises(ValidationError):
        Settings(_env_file=None, JWT_EXPIRE_MINUTES=60 * 24 * 31)

    custom = Settings(_env_file=None, JWT_EXPIRE_MINUTES=120)
    monkeypatch.setattr("app.security.get_settings", lambda: custom)
    monkeypatch.setattr("app.routers.auth.get_settings", lambda: custom)

    token = create_access_token(subject=str(seeded_users["doctor"].id), role="doctor")
    payload = decode_access_token(token)
    assert payload["exp"] - payload["iat"] == 120 * 60

    expired = create_access_token(
        subject=str(seeded_users["doctor"].id),
        role="doctor",
        expires_delta=timedelta(seconds=-5),
    )
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(expired)

    login_res = client.post(
        "/auth/login",
        json={"email": "doctor@test.local", "password": "DoctorPass123!"},
    )
    assert login_res.status_code == 200
    assert login_res.json()["expires_in"] == 120 * 60


def test_trusted_host_acceptance_and_rejection() -> None:
    app_instance = create_app(
        Settings(
            _env_file=None,
            ENVIRONMENT="test",
            ALLOWED_HOSTS="api.offbyone.example,testserver",
            ENFORCE_HTTPS=False,
        )
    )
    with TestClient(app_instance, base_url="http://api.offbyone.example") as test_client:
        ok = test_client.get("/health")
        assert ok.status_code == 200

    with TestClient(app_instance, base_url="http://evil.attacker.example") as bad_client:
        rejected = bad_client.get("/health")
        assert rejected.status_code == 400


def test_https_enforcement_and_trusted_proxy_headers() -> None:
    # Untrusted client spoofing X-Forwarded-Proto: https must still be redirected to https://
    strict_app = create_app(
        Settings(
            _env_file=None,
            ENVIRONMENT="test",
            ALLOWED_HOSTS="api.offbyone.example,testserver",
            ENFORCE_HTTPS=True,
            TRUSTED_PROXY_IPS="10.0.0.0/8",
        )
    )
    with TestClient(strict_app, base_url="http://api.offbyone.example") as untrusted_client:
        spoofed = untrusted_client.get(
            "/health",
            headers={"X-Forwarded-Proto": "https"},
            follow_redirects=False,
        )
        assert spoofed.status_code == 307
        assert spoofed.headers["location"].startswith("https://api.offbyone.example/health")

    trusted_app = create_app(
        Settings(
            _env_file=None,
            ENVIRONMENT="test",
            ALLOWED_HOSTS="api.offbyone.example",
            ENFORCE_HTTPS=True,
            TRUSTED_PROXY_IPS="10.0.0.0/8",
        )
    )

    async def _trusted_proxy_asgi(scope, receive, send):
        if scope["type"] == "http":
            scope = dict(scope)
            scope["client"] = ("10.1.2.3", 50000)
        await trusted_app(scope, receive, send)

    with TestClient(
        _trusted_proxy_asgi,
        base_url="http://api.offbyone.example",
    ) as proxy_client:
        allowed = proxy_client.get(
            "/health",
            headers={"X-Forwarded-Proto": "https"},
            follow_redirects=False,
        )
        assert allowed.status_code == 200


def test_cors_restrictions_in_middleware() -> None:
    cors_app = create_app(
        Settings(
            _env_file=None,
            ENVIRONMENT="test",
            ALLOWED_HOSTS="api.offbyone.example",
            CORS_ORIGINS="https://app.offbyone.example",
            ENFORCE_HTTPS=False,
        )
    )
    with TestClient(cors_app, base_url="http://api.offbyone.example") as test_client:
        allowed_preflight = test_client.options(
            "/auth/login",
            headers={
                "Origin": "https://app.offbyone.example",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert allowed_preflight.headers.get("access-control-allow-origin") == "https://app.offbyone.example"
        assert allowed_preflight.headers.get("access-control-allow-credentials") == "true"

        disallowed_preflight = test_client.options(
            "/auth/login",
            headers={
                "Origin": "https://untrusted.example",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert "access-control-allow-origin" not in disallowed_preflight.headers
