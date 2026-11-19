"""
ADDED (Story 5, Sub-Issue 5.2 - JWT Authentication & Token Lifecycle Service):
  POST /api/v1/auth/login     (OAuth2 password flow, form body)
    - username = the user's email, password = their password.
    - 200: access token (24 h) + refresh token (7 days), token_type bearer.
    - 401 "Incorrect email or password" for a wrong password, unknown
      email, inactive user or a user with no password set (same message
      for all, so it doesn't reveal which emails exist).
    - Records users.last_login_at.
  POST /api/v1/auth/refresh   (JSON body {"refresh_token": "..."})
    - 200: a new access + refresh token; the old refresh token stops
      working (rotation).
    - 401: expired / tampered / wrong-type token, unknown token, inactive
      user, or a refresh token that was already used (which also revokes
      all of that user's refresh tokens).
    - 422: missing field or extra keys.
  Every 401 carries "WWW-Authenticate: Bearer". A server without JWT
  settings answers 500 instead of issuing unsigned or weak tokens.

FIXES (Story 5, Sub-Issue 5.3): the OAuth2 scheme now lives in app/auth.py
(shared by get_current_user), so it is no longer defined here.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app import schemas
from app.database import get_db
from app.services import token_service
from app.services.security import AuthConfigError, TokenError

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def _not_configured() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Authentication is not configured on this server",
    )


def _client(request: Request) -> tuple:
    return request.headers.get("user-agent"), request.client.host if request.client else None


@router.post(
    "/login",
    response_model=schemas.TokenPairOut,
    summary="Log in with email and password (OAuth2 password flow)",
)
def login(
    request: Request,
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    user = token_service.authenticate(db, form.username, form.password)
    if user is None:
        raise _unauthorized("Incorrect email or password")

    user_agent, ip = _client(request)
    try:
        pair, _ = token_service.issue_token_pair(db, user, user_agent, ip)
    except AuthConfigError:
        db.rollback()
        raise _not_configured()
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    return schemas.TokenPairOut(**vars(pair))


@router.post(
    "/refresh",
    response_model=schemas.TokenPairOut,
    summary="Swap a refresh token for a new access + refresh token",
)
def refresh(
    request: Request,
    body: schemas.RefreshRequest,
    db: Session = Depends(get_db),
):
    user_agent, ip = _client(request)
    try:
        pair = token_service.rotate_refresh_token(db, body.refresh_token, user_agent, ip)
    except TokenError as exc:
        raise _unauthorized(str(exc))
    except AuthConfigError:
        db.rollback()
        raise _not_configured()
    return schemas.TokenPairOut(**vars(pair))
