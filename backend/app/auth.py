"""
Criterion 1 — Hardware bearer-token authentication.

Each physical probe is provisioned once with a secret token; we store only a
SHA-256 hash of it. Every ingestion request must present that token in the
Authorization header; anything missing, malformed, or unrecognized gets a
401 before it ever touches the ingestion logic.
"""
import hashlib
from typing import Optional

from fastapi import Header, HTTPException, Depends, status
from sqlalchemy.orm import Session

from .database import get_db
from .models import SensorDevice


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def verify_bearer_token(
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> SensorDevice:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or malformed bearer token",
        )

    raw_token = authorization.removeprefix("Bearer ").strip()
    token_hash = hash_token(raw_token)

    device = (
        db.query(SensorDevice)
        .filter(
            SensorDevice.bearer_token_hash == token_hash,
            SensorDevice.is_active.is_(True),
        )
        .first()
    )

    if device is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or inactive device token",
        )

    return device
