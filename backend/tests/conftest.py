"""Pytest fixtures for database, FastAPI TestClient, and storage tests."""

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session, sessionmaker

from app.database import Base, build_engine, get_db
from app.main import app
from app.models import User
from app.security import hash_password


@pytest.fixture()
def db_session(tmp_path: Path) -> Generator[Session, None, None]:
    """Provide an isolated database session per test."""
    test_db_url = os.getenv("TEST_DATABASE_URL")
    if not test_db_url:
        test_db_url = f"sqlite:///{tmp_path / 'test.db'}"

    engine = build_engine(test_db_url)
    if test_db_url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, class_=Session)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """FastAPI TestClient wired to the isolated test database session."""

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def seeded_users(db_session: Session) -> dict[str, User]:
    """Seed one admin, one doctor, and one inactive user."""
    admin = User(
        email="admin@test.local",
        password_hash=hash_password("AdminPass123!"),
        name="Admin User",
        role="admin",
        is_active=True,
    )
    doctor = User(
        email="doctor@test.local",
        password_hash=hash_password("DoctorPass123!"),
        name="Doctor User",
        role="doctor",
        is_active=True,
    )
    inactive = User(
        email="inactive@test.local",
        password_hash=hash_password("InactivePass123!"),
        name="Inactive User",
        role="doctor",
        is_active=False,
    )
    db_session.add_all([admin, doctor, inactive])
    db_session.commit()
    for user in (admin, doctor, inactive):
        db_session.refresh(user)
    return {"admin": admin, "doctor": doctor, "inactive": inactive}
