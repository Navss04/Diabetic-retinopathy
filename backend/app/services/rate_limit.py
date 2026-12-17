"""Atomic database-backed API rate limiting (SQLite & PostgreSQL compatible)."""

import hashlib
import ipaddress
import logging
import math
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import get_settings

logger = logging.getLogger(__name__)


def _parse_ip(value: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(value.strip())
    except ValueError:
        return None


def _is_trusted_proxy(
    ip_str: str,
    trusted_networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network],
) -> bool:
    if not trusted_networks:
        return False
    addr = _parse_ip(ip_str)
    if addr is None:
        return False
    return any(addr in net for net in trusted_networks)


def extract_client_ip(request: Request) -> str:
    """Resolve client IP, honoring X-Forwarded-For only from configured trusted proxies."""
    direct_ip = request.client.host if request.client and request.client.host else "unknown"
    trusted_networks = get_settings().trusted_proxy_networks

    if not _is_trusted_proxy(direct_ip, trusted_networks):
        return direct_ip

    xff = request.headers.get("x-forwarded-for", "")
    if not xff.strip():
        return direct_ip

    # Walk right-to-left so spoofed left-most XFF values cannot bypass trusted proxy hops.
    parts = [part.strip() for part in xff.split(",") if part.strip()]
    for candidate in reversed(parts):
        parsed = _parse_ip(candidate)
        if parsed is None:
            continue
        if not any(parsed in net for net in trusted_networks):
            return str(parsed)

    return direct_ip


def hash_account_identifier(email: str) -> str:
    """Hash normalized account identifier so raw emails/credentials are not stored in rate_limits."""
    normalized = email.strip().lower().encode("utf-8")
    return hashlib.sha256(normalized).hexdigest()[:32]


def _coerce_utc(value: datetime | str) -> datetime:
    if isinstance(value, str):
        parsed = datetime.fromisoformat(value)
    else:
        parsed = value
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def consume_rate_limit(
    db: Session,
    *,
    key: str,
    limit: int,
    window_seconds: int,
    now: datetime | None = None,
) -> tuple[bool, int]:
    """Atomically increment or reset a fixed-window rate-limit bucket.

    Uses a dedicated transaction on the bound engine so counters persist even when
    an endpoint later raises 401/400/422. Returns ``(allowed, retry_after_seconds)``.
    """
    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    expires_at = now_utc + timedelta(seconds=window_seconds)

    upsert_sql = text(
        """
        INSERT INTO rate_limits (key, window_started_at, expires_at, hit_count)
        VALUES (:key, :now_ts, :exp_ts, 1)
        ON CONFLICT (key) DO UPDATE SET
            hit_count = CASE
                WHEN rate_limits.expires_at <= :now_ts THEN 1
                ELSE rate_limits.hit_count + 1
            END,
            window_started_at = CASE
                WHEN rate_limits.expires_at <= :now_ts THEN :now_ts
                ELSE rate_limits.window_started_at
            END,
            expires_at = CASE
                WHEN rate_limits.expires_at <= :now_ts THEN :exp_ts
                ELSE rate_limits.expires_at
            END
        RETURNING hit_count, expires_at
        """
    )

    try:
        bind = db.get_bind()
        with bind.begin() as conn:
            row = conn.execute(
                upsert_sql,
                {"key": key, "now_ts": now_utc, "exp_ts": expires_at},
            ).fetchone()
            if row is not None and int(row[0]) == 1:
                conn.execute(
                    text("DELETE FROM rate_limits WHERE expires_at <= :now_ts"),
                    {"now_ts": now_utc},
                )
    except SQLAlchemyError as exc:
        logger.error("Rate-limit storage error (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service temporarily unavailable",
        ) from exc

    if row is None:
        return True, 0

    hit_count = int(row[0])
    bucket_expires = _coerce_utc(row[1])
    retry_after = max(1, math.ceil((bucket_expires - now_utc).total_seconds()))
    return hit_count <= limit, retry_after


def enforce_rate_limit(
    db: Session,
    *,
    key: str,
    limit: int,
    window_seconds: int,
    detail: str,
    now: datetime | None = None,
) -> None:
    """Enforce rate limit if enabled in settings; raise HTTP 429 with Retry-After on excess."""
    settings = get_settings()
    if not settings.RATE_LIMIT_ENABLED:
        return

    allowed, retry_after = consume_rate_limit(
        db,
        key=key,
        limit=limit,
        window_seconds=window_seconds,
        now=now,
    )
    if not allowed:
        logger.warning("Rate limit exceeded for key=%s retry_after=%s", key.split(":")[0], retry_after)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=detail,
            headers={"Retry-After": str(retry_after)},
        )
