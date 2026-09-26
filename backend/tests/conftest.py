import os
# Ensure tests default to SQLite if PostgreSQL is not running
os.environ.setdefault("DATABASE_URL", "sqlite:///./test.db")

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models import SensorDevice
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
def registered_device():
    """Simulates a probe that was provisioned with a hardware bearer token."""
    db = SessionLocal()
    raw_token = "test-secret-token-abc123"
    device = SensorDevice(
        device_id="probe-001",
        field_id="field-A",
        bearer_token_hash=hash_token(raw_token),
        is_active=True,
    )
    db.add(device)
    db.commit()
    db.refresh(device)
    db.close()
    return {"device_id": device.device_id, "field_id": device.field_id, "token": raw_token}
