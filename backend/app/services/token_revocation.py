"""Server-side JWT revocation service (SQLite & PostgreSQL compatible)."""

import logging
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.security import hash_jti

logger = logging.getLogger(__name__)


def revoke_token(
    db: Session,
    *,
    jti: str,
    expires_at: datetime,
    now: datetime | None = None,
) -> None:
    """Idempotently store SHA-256(jti) in revoked_tokens and prune expired entries."""
    now_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    exp_utc = expires_at.astimezone(timezone.utc)
    digest = hash_jti(jti)

    upsert_sql = text(
        """
        INSERT INTO revoked_tokens (jti_hash, expires_at, revoked_at)
        VALUES (:jti_hash, :expires_at, :revoked_at)
        ON CONFLICT (jti_hash) DO NOTHING
        """
    )

    try:
        bind = db.get_bind()
        with bind.begin() as conn:
            conn.execute(
                upsert_sql,
                {"jti_hash": digest, "expires_at": exp_utc, "revoked_at": now_utc},
            )
            conn.execute(
                text("DELETE FROM revoked_tokens WHERE expires_at <= :now_ts"),
                {"now_ts": now_utc},
            )
    except SQLAlchemyError as exc:
        logger.error("Token revocation storage error (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service temporarily unavailable",
        ) from exc


def is_token_revoked(db: Session, *, jti: str) -> bool:
    """Check whether SHA-256(jti) exists in revoked_tokens; fails closed on DB error."""
    digest = hash_jti(jti)
    try:
        row = db.execute(
            text("SELECT 1 FROM revoked_tokens WHERE jti_hash = :jti_hash LIMIT 1"),
            {"jti_hash": digest},
        ).fetchone()
        return row is not None
    except SQLAlchemyError as exc:
        logger.error("Token revocation check error (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service temporarily unavailable",
        ) from exc
