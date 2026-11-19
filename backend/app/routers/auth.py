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

ADDED (Story 5, Sub-Issue 5.5 - Password Complexity Policy & Buyer Market Data):
  PUT /api/v1/auth/password   (JSON {"current_password", "new_password"}, logged in)
    - 204: password changed. The new password must pass the password
      policy (422 lists every problem, including "contains your name or
      email"). Every refresh token of the user is revoked, so other
      devices must log in again (their access tokens run out within 24 h).
    - 400 if current_password is wrong (or the account has no password).
    - Audited; both passwords are redacted in the log.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app import models, schemas
from app.auth import get_current_user
from app.database import get_db
from app.services import token_service
from app.services.password_policy import check_password
from app.services.security import AuthConfigError, TokenError, hash_password, verify_password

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


@router.put(
    "/password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Change your own password (policy-checked); logs out other sessions",
    name="user.password_change",
)
def change_password(
    body: schemas.PasswordChange,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")

    problems = check_password(body.new_password, email=user.email, full_name=user.full_name)
    if problems:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=[{"loc": ["body", "new_password"], "msg": f"password {p}", "type": "password_policy"}
                    for p in problems],
        )

    user.password_hash = hash_password(body.new_password)
    token_service.revoke_all_for_user(db, user.id)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
