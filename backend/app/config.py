"""Application configuration loaded from environment variables."""

import ipaddress
from functools import lru_cache
from pathlib import Path
from typing import List, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

BACKEND_ROOT = Path(__file__).resolve().parent.parent
DEV_INSECURE_JWT_SECRET = "dev-only-insecure-secret-change-in-production"
ALLOWED_ENVIRONMENTS = {"development", "test", "staging", "production"}
LOCALHOST_NAMES = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}


class Settings(BaseSettings):
    """Centralized settings backed by environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Off-by-One 2.0 DR Screening API"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    # PostgreSQL (SQLite supported for local development/testing)
    DATABASE_URL: str = Field(
        default="postgresql+psycopg://postgres:postgres@localhost:5432/off_by_one"
    )

    # JWT Authentication
    JWT_SECRET_KEY: str = Field(
        default=DEV_INSECURE_JWT_SECRET,
        min_length=16,
    )
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = Field(default=60 * 24 * 7, ge=1, le=60 * 24 * 30)

    # Private Storage (strictly outside Next.js public/)
    PRIVATE_STORAGE_DIR: Path = BACKEND_ROOT / "storage"
    MAX_UPLOAD_SIZE_BYTES: int = 10 * 1024 * 1024  # 10 MB

    # ML Inference Configuration (no ImageNet-only fallback)
    MODEL_BACKEND: Literal["efficientnet_b3", "drdetect_b0_regression"] = "efficientnet_b3"
    MODEL_WEIGHTS_PATH: Path | None = None
    MODEL_EXPECTED_SHA256: str | None = None
    MODEL_DEVICE: str = "cpu"

    # Configurable initial user seeding
    INITIAL_ADMIN_EMAIL: str = "admin@offbyone.local"
    INITIAL_ADMIN_PASSWORD: str = ""
    INITIAL_ADMIN_NAME: str = "System Administrator"

    INITIAL_DOCTOR_EMAIL: str = "doctor@offbyone.local"
    INITIAL_DOCTOR_PASSWORD: str = ""
    INITIAL_DOCTOR_NAME: str = "Dr. Clinician"

    # CORS, Trusted Hosts & HTTPS Proxy
    CORS_ORIGINS: str = "http://localhost:3000"
    ALLOWED_HOSTS: str = "localhost,127.0.0.1,testserver"
    ENFORCE_HTTPS: bool = False

    # Rate Limiting & Trusted Proxies
    RATE_LIMIT_ENABLED: bool = True
    TRUSTED_PROXY_IPS: str = ""
    RATE_LIMIT_LOGIN_IP_MAX: int = Field(default=20, ge=1)
    RATE_LIMIT_LOGIN_IP_WINDOW_SECONDS: int = Field(default=300, ge=1)
    RATE_LIMIT_LOGIN_ACCOUNT_MAX: int = Field(default=10, ge=1)
    RATE_LIMIT_LOGIN_ACCOUNT_WINDOW_SECONDS: int = Field(default=300, ge=1)
    RATE_LIMIT_REGISTER_MAX: int = Field(default=10, ge=1)
    RATE_LIMIT_REGISTER_WINDOW_SECONDS: int = Field(default=3600, ge=1)
    RATE_LIMIT_UPLOAD_MAX: int = Field(default=30, ge=1)
    RATE_LIMIT_UPLOAD_WINDOW_SECONDS: int = Field(default=300, ge=1)
    RATE_LIMIT_PREDICT_MAX: int = Field(default=20, ge=1)
    RATE_LIMIT_PREDICT_WINDOW_SECONDS: int = Field(default=300, ge=1)
    RATE_LIMIT_REPORT_MAX: int = Field(default=30, ge=1)
    RATE_LIMIT_REPORT_WINDOW_SECONDS: int = Field(default=300, ge=1)

    @field_validator("PRIVATE_STORAGE_DIR", mode="before")
    @classmethod
    def resolve_storage_dir(cls, value: str | Path) -> Path:
        path = Path(value)
        if not path.is_absolute():
            path = (BACKEND_ROOT / path).resolve()
        return path

    @field_validator("MODEL_WEIGHTS_PATH", mode="before")
    @classmethod
    def resolve_weights_path(cls, value: str | Path | None) -> Path | None:
        if value is None or str(value).strip() == "":
            return None
        path = Path(value)
        if not path.is_absolute():
            path = (BACKEND_ROOT / path).resolve()
        return path

    @field_validator("ENVIRONMENT", mode="before")
    @classmethod
    def validate_environment(cls, value: str) -> str:
        normalized = str(value).strip().lower()
        if normalized not in ALLOWED_ENVIRONMENTS:
            raise ValueError(
                f"ENVIRONMENT must be one of {sorted(ALLOWED_ENVIRONMENTS)}, got {value!r}"
            )
        return normalized

    @model_validator(mode="after")
    def validate_production_config(self) -> "Settings":
        if not self.DATABASE_URL or not self.DATABASE_URL.strip():
            raise ValueError("DATABASE_URL must not be empty")

        try:
            parsed_db = make_url(self.DATABASE_URL.strip())
        except ArgumentError as exc:
            raise ValueError("DATABASE_URL is not a valid database URL") from exc

        if self.ENVIRONMENT == "production":
            if self.DEBUG:
                raise ValueError("DEBUG must be False in production")

            if self.JWT_SECRET_KEY == DEV_INSECURE_JWT_SECRET:
                raise ValueError(
                    "JWT_SECRET_KEY must not use the default development secret in production"
                )
            if len(self.JWT_SECRET_KEY) < 32:
                raise ValueError(
                    "JWT_SECRET_KEY must be at least 32 characters long in production"
                )

            if parsed_db.drivername.startswith("sqlite"):
                raise ValueError("SQLite DATABASE_URL is not allowed in production")
            if not parsed_db.drivername.startswith("postgresql"):
                raise ValueError("Production DATABASE_URL must use PostgreSQL")

            db_host = (parsed_db.host or "").strip().lower()
            if not db_host or db_host in LOCALHOST_NAMES:
                raise ValueError(
                    "Production DATABASE_URL must not point to localhost or loopback"
                )
            if not parsed_db.database:
                raise ValueError("Production DATABASE_URL must specify a database name")
            if not parsed_db.username:
                raise ValueError("Production DATABASE_URL must specify a database username")

            hosts = self.allowed_host_list
            if not hosts or "*" in hosts:
                raise ValueError(
                    "ALLOWED_HOSTS must list explicit hostnames without '*' in production"
                )

            origins = self.cors_origin_list
            if not origins or "*" in origins:
                raise ValueError(
                    "CORS_ORIGINS must list explicit HTTPS origins without '*' in production"
                )
            for origin in origins:
                lower_origin = origin.lower()
                if not lower_origin.startswith("https://"):
                    raise ValueError(
                        f"Production CORS_ORIGINS must use https:// (invalid: {origin})"
                    )
                host_part = lower_origin.removeprefix("https://").split("/")[0].split(":")[0]
                if host_part in LOCALHOST_NAMES:
                    raise ValueError(
                        f"Production CORS_ORIGINS must not allow localhost ({origin})"
                    )
        return self

    @field_validator("TRUSTED_PROXY_IPS", mode="after")
    @classmethod
    def validate_trusted_proxies(cls, value: str) -> str:
        for raw in value.split(","):
            entry = raw.strip()
            if not entry:
                continue
            try:
                ipaddress.ip_network(entry, strict=False)
            except ValueError as exc:
                raise ValueError(f"Invalid TRUSTED_PROXY_IPS entry: {entry}") from exc
        return value

    @property
    def trusted_proxy_networks(
        self,
    ) -> list[ipaddress.IPv4Network | ipaddress.IPv6Network]:
        networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
        for raw in self.TRUSTED_PROXY_IPS.split(","):
            entry = raw.strip()
            if entry:
                networks.append(ipaddress.ip_network(entry, strict=False))
        return networks

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def allowed_host_list(self) -> List[str]:
        return [host.strip() for host in self.ALLOWED_HOSTS.split(",") if host.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
