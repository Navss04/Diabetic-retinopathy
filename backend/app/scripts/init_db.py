"""Database initialization and configurable initial user seeding."""

import logging

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal, create_tables
from app.logging_config import configure_logging
from app.models import User
from app.security import hash_password

logger = logging.getLogger(__name__)


def seed_initial_users(db: Session) -> dict[str, str]:
    """Create initial admin and doctor accounts from env vars if passwords are set."""
    settings = get_settings()
    created: dict[str, str] = {}

    candidates = [
        (
            settings.INITIAL_ADMIN_EMAIL,
            settings.INITIAL_ADMIN_PASSWORD,
            settings.INITIAL_ADMIN_NAME,
            "admin",
        ),
        (
            settings.INITIAL_DOCTOR_EMAIL,
            settings.INITIAL_DOCTOR_PASSWORD,
            settings.INITIAL_DOCTOR_NAME,
            "doctor",
        ),
    ]

    for email, password, name, role in candidates:
        if not email or not password:
            logger.info("Skipping seed for role=%s (email or password not configured)", role)
            continue

        existing = db.query(User).filter(User.email == email.lower().strip()).first()
        if existing:
            logger.info("User already exists: %s (%s)", email, role)
            created[email] = "existing"
            continue

        user = User(
            email=email.lower().strip(),
            password_hash=hash_password(password),
            name=name,
            role=role,
            is_active=True,
        )
        db.add(user)
        db.commit()
        logger.info("Seeded initial user: %s (%s)", email, role)
        created[email] = "created"

    return created


def initialize_database(target_engine: Engine | None = None) -> dict[str, str]:
    """Create all PostgreSQL tables and seed configured initial users."""
    create_tables(target_engine=target_engine)
    db = SessionLocal()
    try:
        return seed_initial_users(db)
    finally:
        db.close()


if __name__ == "__main__":
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)
    logger.info("Initializing database tables and initial users...")
    result = initialize_database()
    logger.info("Database initialization complete: %s", result)
