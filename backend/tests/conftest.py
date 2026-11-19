"""
FIXES (Story 1 audit):
  - [Optional fix] make_device fixture: provisions extra probes (inactive,
    expired token, different field) for the new auth tests.

ADDED (Story 5, Sub-Issue 5.1 - Users, Roles, Permissions & Audit Schema):
  - get_role fixture: looks up a seeded Role by name, so tests can build
    users with User(..., roles=[get_role("farmer")]).

ADDED (Story 5, Sub-Issue 5.2 - JWT Authentication & Token Lifecycle Service):
  - Tests sign JWTs with a fixed HS256 test secret (never a real one).
"""
import os
# Ensure tests default to SQLite if PostgreSQL is not running
os.environ.setdefault("DATABASE_URL", "sqlite:///./test.db")
os.environ.setdefault("JWT_ALGORITHM", "HS256")
os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-0123456789abcdef")

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import Role, SensorDevice
from app.auth import hash_token


@pytest.fixture(autouse=True)
def fresh_db():
    """Every test gets a clean schema so tests never leak state into each other."""
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def db_session():
    """Provides a database session for test setup and direct database assertions."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def get_role(db_session):
    """Factory: the seeded Role row with this name (farmer, agronomist, buyer, admin)."""
    def _get(name):
        return db_session.query(Role).filter_by(name=name).one()
    return _get


@pytest.fixture
def make_device():
    """Factory: provisions a probe with a hardware bearer token and returns its credentials."""
    def _make(device_id, field_id, token, is_active=True, token_expires_at=None):
        db = SessionLocal()
        device = SensorDevice(
            device_id=device_id,
            field_id=field_id,
            bearer_token_hash=hash_token(token),
            is_active=is_active,
            token_expires_at=token_expires_at,
        )
        db.add(device)
        db.commit()
        db.close()
        return {"device_id": device_id, "field_id": field_id, "token": token}
    return _make


@pytest.fixture
def registered_device(make_device):
    """Simulates a probe that was provisioned with a hardware bearer token."""
    return make_device("probe-001", "field-A", "test-secret-token-abc123")
