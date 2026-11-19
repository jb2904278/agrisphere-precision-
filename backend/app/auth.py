"""
Criterion 1 — Hardware bearer-token authentication.

Each physical probe is provisioned once with a secret token; we store only a
SHA-256 hash of it. Every ingestion request must present that token in the
Authorization header; anything missing, malformed, or unrecognized gets a
401 before it ever touches the ingestion logic.

FIXES (Story 1 audit):
  - [Optional fix] Expired tokens are rejected with 401 when the device's
    token_expires_at is in the past (NULL = never expires).
  - [Fix #7] require_field_access: dependency that secures the telemetry
    read endpoints. The caller must present a valid device token whose
    device is registered to the {field_id} in the URL; otherwise 401 (no or
    bad token) or 403 (token belongs to a different field).

ADDED (Story 14, Sub-Issue 14.2 - Agronomist Portfolio):
  - verify_user_token: authenticates a person (not a probe) from
    "Authorization: Bearer <token>" against users.api_token_hash (same
    SHA-256 scheme as devices). Missing/malformed/unknown token or an
    inactive user -> 401.
  - require_agronomist: 403 unless the authenticated user's role is
    'agronomist'. Guards the /api/v1/agronomist/* endpoints.

ADDED (Story 5, Sub-Issue 5.1 - Users, Roles, Permissions & Audit Schema):
  - require_agronomist reads the role from user_roles (User.has_role)
    instead of the removed users.role column.
"""
import hashlib
from datetime import datetime, timezone
from typing import Optional

from fastapi import Header, HTTPException, Depends, status
from sqlalchemy.orm import Session

from .database import get_db
from .models import SensorDevice, User


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _is_expired(expires_at: Optional[datetime]) -> bool:
    if expires_at is None:
        return False
    # SQLite hands back naive datetimes; stored values are UTC.
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    return expires_at <= datetime.now(timezone.utc)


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

    if _is_expired(device.token_expires_at):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Device token has expired",
        )

    return device


def require_field_access(
    field_id: str,
    device: SensorDevice = Depends(verify_bearer_token),
) -> SensorDevice:
    """Path-param dependency: the authenticated device must belong to {field_id}."""
    if device.field_id != field_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Device token is not authorized for this field",
        )
    return device


# ---------------------------------------------------------------------------
# Story 14 (Sub-Issue 14.2): user (person) authentication and role checks
# ---------------------------------------------------------------------------

def verify_user_token(
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or malformed bearer token",
        )

    token_hash = hash_token(authorization.removeprefix("Bearer ").strip())
    user = (
        db.query(User)
        .filter(User.api_token_hash == token_hash, User.is_active.is_(True))
        .first()
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or inactive user token",
        )
    return user


def require_agronomist(user: User = Depends(verify_user_token)) -> User:
    if not user.has_role("agronomist"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only agronomists can access this resource",
        )
    return user
