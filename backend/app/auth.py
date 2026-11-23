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

ADDED (Story 5, Sub-Issue 5.3 - RBAC Guard Dependencies & Audit Logging Middleware):
  - get_current_user: one place that turns "Authorization: Bearer <token>"
    into an active User, or 401 (with WWW-Authenticate: Bearer).
      * A JWT (three dot-separated parts) is checked with
        services.security.decode_token (signature, expiry, type "access").
        The user and their roles are then loaded from the database, so a
        deactivated user or a removed role takes effect on the next
        request, even though the token is still valid for up to 24 h.
      * Anything else is treated as a Story 14 personal api_token
        (SHA-256 lookup), which keeps existing clients and demos working.
      * Stores the user id on request.state.user_id for the audit middleware.
    verify_user_token is kept as an alias of get_current_user.
  - RoleName: FARMER / AGRONOMIST / BUYER / ADMIN, matching the roles table.
  - require_roles(*roles): dependency factory; 403 unless the user holds at
    least one of the roles. require_agronomist = require_roles(AGRONOMIST).
  - Tenant isolation for field data (on top of the role check):
      read  -> admin, the farmer who owns the field's farm, or an agronomist
               actively assigned to that farmer;
      write -> admin or the owning farmer.
    A field with no farm yet is admin-only. Buyers never reach field data.
    require_field_read / require_field_write guard {field_id} routes;
    require_device_read / require_device_write guard {device_id} routes
    through the device's field. For an id that doesn't exist, admins pass
    through (the endpoint answers as before) and everyone else gets 404.
    check_field_access is the same check for ids that come from a body.
"""
import hashlib
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from fastapi import Header, HTTPException, Depends, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from . import crud
from .database import get_db
from .models import Field, SensorDevice, User
from .services import security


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
# Story 5 (Sub-Issue 5.3): user authentication, role guards, tenant isolation
# (replaces the Story 14 api_token-only verify_user_token / require_agronomist)
# ---------------------------------------------------------------------------

class RoleName(str, Enum):
    FARMER = "farmer"
    AGRONOMIST = "agronomist"
    BUYER = "buyer"
    ADMIN = "admin"


# auto_error=False: we raise our own 401s. tokenUrl makes Swagger's
# "Authorize" button log in through POST /api/v1/auth/login.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _forbidden(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


def _looks_like_jwt(token: str) -> bool:
    return token.count(".") == 2


def get_current_user(
    request: Request,
    token: Optional[str] = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not token:
        raise _unauthorized("Missing or malformed bearer token")

    if _looks_like_jwt(token):
        try:
            claims = security.decode_token(token, security.ACCESS)
        except security.TokenError as exc:
            raise _unauthorized(str(exc))
        except security.AuthConfigError:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Authentication is not configured on this server",
            )
        user = db.get(User, claims["sub"])
    else:
        user = db.query(User).filter(User.api_token_hash == hash_token(token)).first()

    if user is None or not user.is_active:
        raise _unauthorized("Invalid or inactive user token")

    request.state.user_id = user.id  # read by the audit middleware
    return user


# Story 14 name, kept so existing routers/imports keep working
verify_user_token = get_current_user


def require_roles(*roles: RoleName, detail: Optional[str] = None):
    """Dependency factory: the current user must hold at least one of `roles`."""
    allowed = {RoleName(r).value for r in roles}
    message = detail or "Requires one of these roles: " + ", ".join(sorted(allowed))

    def guard(user: User = Depends(get_current_user)) -> User:
        if not (user.role_names & allowed):
            raise _forbidden(message)
        return user

    return guard


require_agronomist = require_roles(RoleName.AGRONOMIST, detail="Only agronomists can access this resource")
require_admin = require_roles(RoleName.ADMIN, detail="Admin role required")

FIELD_READERS = (RoleName.FARMER, RoleName.AGRONOMIST, RoleName.ADMIN)
FIELD_WRITERS = (RoleName.FARMER, RoleName.ADMIN)


def can_access_field(db: Session, user: User, field: Field, write: bool) -> bool:
    if user.has_role(RoleName.ADMIN.value):
        return True
    owner_id = crud.get_field_owner_id(db, field)
    if owner_id is None:
        return False
    if user.has_role(RoleName.FARMER.value) and user.id == owner_id:
        return True
    if not write and user.has_role(RoleName.AGRONOMIST.value):
        return crud.is_actively_assigned(db, user.id, owner_id)
    return False


def check_field_access(db: Session, user: User, field_id: str, write: bool) -> Optional[Field]:
    """
    Raise 403/404 unless the user may read (or write) this field. Returns the
    Field, or None when it doesn't exist and the user is an admin.
    """
    field = crud.get_field(db, field_id)
    if field is None:
        if user.has_role(RoleName.ADMIN.value):
            return None
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Field '{field_id}' not found.")
    if not can_access_field(db, user, field, write):
        raise _forbidden(
            "You do not have permission to modify this field" if write
            else "You do not have access to this field"
        )
    return field


def _field_guard(write: bool):
    role_guard = require_roles(*(FIELD_WRITERS if write else FIELD_READERS))

    def guard(field_id: str, user: User = Depends(role_guard), db: Session = Depends(get_db)) -> User:
        check_field_access(db, user, field_id, write)
        return user

    return guard


def _device_guard(write: bool):
    role_guard = require_roles(*(FIELD_WRITERS if write else FIELD_READERS))

    def guard(device_id: str, user: User = Depends(role_guard), db: Session = Depends(get_db)) -> User:
        device = db.query(SensorDevice).filter(SensorDevice.device_id == device_id).first()
        if device is None:
            if user.has_role(RoleName.ADMIN.value):
                return user
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Device '{device_id}' not found.")
        check_field_access(db, user, device.field_id, write)
        return user

    return guard


require_field_read = _field_guard(write=False)
require_field_write = _field_guard(write=True)
require_device_read = _device_guard(write=False)
require_device_write = _device_guard(write=True)
