"""
ADDED (Story 5, Sub-Issue 5.2 - JWT Authentication & Token Lifecycle Service):
Login and refresh-token lifecycle (the database side of JWT auth).

  - authenticate: email (case-insensitive) + password -> active User, or
    None. Wrong password, unknown email, inactive user and "no password
    set" all give the same None, so the caller can't tell them apart.
  - issue_token_pair: new access token + refresh token. The refresh token's
    jti is a new refresh_tokens row.
  - rotate_refresh_token: checks the refresh JWT, then revokes its row with
    a single conditional UPDATE (... WHERE revoked_at IS NULL), so two
    concurrent refreshes with the same token can't both succeed. The old
    row's replaced_by_id points at the new token.
    Reuse detection: a token that was already revoked means it leaked (the
    real client already swapped it), so every active refresh token for that
    user is revoked and the request fails.
"""
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import func, update
from sqlalchemy.orm import Session

from app import models
from app.services import security
from app.services.security import TokenError


@dataclass
class TokenPair:
    access_token: str
    refresh_token: str
    expires_in: int  # seconds until the access token expires


def authenticate(db: Session, email: str, password: str) -> Optional[models.User]:
    user = (
        db.query(models.User)
        .filter(func.lower(models.User.email) == email.strip().lower())
        .first()
    )
    # verify_password always runs bcrypt (dummy hash when user/hash is missing)
    ok = security.verify_password(password, user.password_hash if user else None)
    if not ok or user is None or not user.is_active:
        return None
    return user


def issue_token_pair(
    db: Session,
    user: models.User,
    user_agent: Optional[str] = None,
    ip_address: Optional[str] = None,
    now: Optional[datetime] = None,
) -> tuple[TokenPair, models.RefreshToken]:
    """Create an access + refresh token for the user. Adds the row; the caller commits."""
    settings = security.get_settings()
    issued = now or datetime.now(timezone.utc)
    row = models.RefreshToken(
        id=uuid.uuid4(),
        user_id=user.id,
        issued_at=issued,
        expires_at=issued + settings.refresh_ttl,
        user_agent=(user_agent or None) and user_agent[:255],
        ip_address=ip_address,
    )
    db.add(row)
    pair = TokenPair(
        access_token=security.create_access_token(user, now=issued),
        refresh_token=security.create_refresh_token(user, row.id, now=issued),
        expires_in=int(settings.access_ttl.total_seconds()),
    )
    return pair, row


def revoke_all_for_user(db: Session, user_id: uuid.UUID, now: Optional[datetime] = None) -> int:
    result = db.execute(
        update(models.RefreshToken)
        .where(models.RefreshToken.user_id == user_id, models.RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now or datetime.now(timezone.utc))
    )
    return result.rowcount


def rotate_refresh_token(
    db: Session,
    refresh_token: str,
    user_agent: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> TokenPair:
    """Swap a valid refresh token for a new pair. Raises TokenError otherwise. Commits."""
    claims = security.decode_token(refresh_token, security.REFRESH)
    jti, user_id = claims["jti"], claims["sub"]

    row = db.get(models.RefreshToken, jti)
    if row is None or row.user_id != user_id:
        raise TokenError("Invalid refresh token")

    now = datetime.now(timezone.utc)
    claimed = db.execute(
        update(models.RefreshToken)
        .where(models.RefreshToken.id == jti, models.RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    ).rowcount
    if claimed != 1:
        # Already used or revoked: treat as a stolen token and log the user out everywhere
        revoke_all_for_user(db, user_id, now)
        db.commit()
        raise TokenError("Refresh token has already been used")

    user = db.get(models.User, user_id)
    if user is None or not user.is_active:
        db.commit()  # keep the revocation
        raise TokenError("User is inactive")

    pair, new_row = issue_token_pair(db, user, user_agent, ip_address, now=now)
    db.flush()
    db.execute(
        update(models.RefreshToken)
        .where(models.RefreshToken.id == jti)
        .values(replaced_by_id=new_row.id)
    )
    db.commit()
    return pair
