"""
ADDED (Story 5, Sub-Issue 5.2 - JWT Authentication & Token Lifecycle Service):
Password hashing and JWT utilities. No database access here (the
refresh-token lifecycle lives in services/token_service.py).

  Passwords
  - hash_password: bcrypt with salt factor 12 (matches the 5.1 CHECK on
    users.password_hash).
  - verify_password: bcrypt check. For an unknown user (hash None) it still
    runs bcrypt against a dummy hash, so the response time doesn't reveal
    which emails have accounts.

  JWTs
  - Signed with HS256 (shared secret, default) or RS256 (private key signs,
    public key verifies), chosen by JWT_ALGORITHM.
  - Claims: sub (user UUID), type ("access" / "refresh"), roles, iat, nbf,
    exp, jti, iss, aud.
  - Access tokens last 24 h (ACCESS_TOKEN_EXPIRE_MINUTES, default 1440);
    refresh tokens 7 days (REFRESH_TOKEN_EXPIRE_DAYS).
  - decode_token pins the algorithm (blocks "alg: none" and HS/RS
    algorithm-confusion tricks), checks signature, exp, nbf, issuer and
    audience, requires the core claims, and checks the token type so an
    access token can't be used as a refresh token and vice versa.
  - Settings are read from the environment on every call, so tests can
    switch algorithm / keys with monkeypatch.

  Environment
    JWT_ALGORITHM                HS256 (default) or RS256
    JWT_SECRET_KEY               HS256 secret, at least 32 characters
    JWT_PRIVATE_KEY(_PATH)       RS256 private key PEM (or a path to it)
    JWT_PUBLIC_KEY(_PATH)        RS256 public key PEM (or a path to it)
    ACCESS_TOKEN_EXPIRE_MINUTES  default 1440 (24 h)
    REFRESH_TOKEN_EXPIRE_DAYS    default 7
    JWT_ISSUER / JWT_AUDIENCE    default naa-irrigation-api / naa-irrigation-clients

FIXES (Story 5, Sub-Issue 5.4 - Security Test Suite):
  - bcrypt only uses the first 72 bytes of a password, and bcrypt 5 raises
    ValueError for anything longer. hash_password now raises a clear
    PasswordTooLongError (a ValueError) instead of a bare bcrypt error, so a
    future register / reset endpoint can turn it into a 422 rather than a
    500. verify_password returns False for an over-long password (login
    answers 401, never 500).
"""
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Iterable, Optional

import bcrypt
import jwt

BCRYPT_ROUNDS = 12
MAX_PASSWORD_BYTES = 72  # bcrypt ignores / rejects anything past this
MIN_HMAC_SECRET_LENGTH = 32
SUPPORTED_ALGORITHMS = ("HS256", "RS256")
ACCESS, REFRESH = "access", "refresh"
REQUIRED_CLAIMS = ["sub", "type", "iat", "nbf", "exp", "jti", "iss", "aud"]


class AuthConfigError(RuntimeError):
    """JWT settings are missing or invalid (server misconfiguration)."""


class TokenError(Exception):
    """A token is invalid, expired, of the wrong type, or revoked."""


# --- passwords ---------------------------------------------------------------

class PasswordTooLongError(ValueError):
    """The password is longer than bcrypt's 72-byte limit."""


def hash_password(password: str) -> str:
    raw = password.encode("utf-8")
    if len(raw) > MAX_PASSWORD_BYTES:
        raise PasswordTooLongError(f"Password must be at most {MAX_PASSWORD_BYTES} bytes")
    return bcrypt.hashpw(raw, bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode()


_DUMMY_HASH = hash_password("timing-equaliser-not-a-real-password")


def verify_password(password: str, password_hash: Optional[str]) -> bool:
    candidate = (password_hash or _DUMMY_HASH).encode("utf-8")
    raw = password.encode("utf-8")
    if len(raw) > MAX_PASSWORD_BYTES:  # could never have been hashed
        return False
    try:
        matches = bcrypt.checkpw(raw, candidate)
    except ValueError:  # stored value isn't a bcrypt hash
        return False
    return matches and password_hash is not None


# --- settings ----------------------------------------------------------------

@dataclass(frozen=True)
class JwtSettings:
    algorithm: str
    signing_key: str
    verify_key: str
    access_ttl: timedelta
    refresh_ttl: timedelta
    issuer: str
    audience: str


@lru_cache(maxsize=8)
def _read_file(path: str) -> str:
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def _pem(name: str) -> str:
    value = os.getenv(name)
    if value:
        return value.replace("\\n", "\n")
    path = os.getenv(f"{name}_PATH")
    if path:
        return _read_file(path)
    raise AuthConfigError(f"{name} or {name}_PATH must be set for RS256")


def get_settings() -> JwtSettings:
    algorithm = os.getenv("JWT_ALGORITHM", "HS256").upper()
    if algorithm not in SUPPORTED_ALGORITHMS:
        raise AuthConfigError(f"JWT_ALGORITHM must be one of {SUPPORTED_ALGORITHMS}, got {algorithm!r}")

    if algorithm == "HS256":
        secret = os.getenv("JWT_SECRET_KEY", "")
        if len(secret) < MIN_HMAC_SECRET_LENGTH:
            raise AuthConfigError(f"JWT_SECRET_KEY must be set and at least {MIN_HMAC_SECRET_LENGTH} characters")
        signing_key = verify_key = secret
    else:
        signing_key, verify_key = _pem("JWT_PRIVATE_KEY"), _pem("JWT_PUBLIC_KEY")

    try:
        access_ttl = timedelta(minutes=int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440")))
        refresh_ttl = timedelta(days=int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7")))
    except ValueError as exc:
        raise AuthConfigError("Token lifetimes must be whole numbers") from exc

    return JwtSettings(
        algorithm=algorithm,
        signing_key=signing_key,
        verify_key=verify_key,
        access_ttl=access_ttl,
        refresh_ttl=refresh_ttl,
        issuer=os.getenv("JWT_ISSUER", "naa-irrigation-api"),
        audience=os.getenv("JWT_AUDIENCE", "naa-irrigation-clients"),
    )


# --- tokens ------------------------------------------------------------------

def _encode(
    user_id: uuid.UUID,
    token_type: str,
    roles: Iterable[str],
    ttl: timedelta,
    jti: Optional[uuid.UUID],
    now: Optional[datetime],
    settings: JwtSettings,
) -> str:
    issued = now or datetime.now(timezone.utc)
    claims = {
        "sub": str(user_id),
        "type": token_type,
        "roles": sorted(roles),
        "iat": issued,
        "nbf": issued,
        "exp": issued + ttl,
        "jti": str(jti or uuid.uuid4()),
        "iss": settings.issuer,
        "aud": settings.audience,
    }
    return jwt.encode(claims, settings.signing_key, algorithm=settings.algorithm)


def create_access_token(user, now: Optional[datetime] = None, ttl: Optional[timedelta] = None) -> str:
    settings = get_settings()
    return _encode(user.id, ACCESS, user.role_names, ttl or settings.access_ttl, None, now, settings)


def create_refresh_token(
    user, jti: uuid.UUID, now: Optional[datetime] = None, ttl: Optional[timedelta] = None,
) -> str:
    settings = get_settings()
    return _encode(user.id, REFRESH, user.role_names, ttl or settings.refresh_ttl, jti, now, settings)


def decode_token(token: str, expected_type: str) -> dict:
    """Verify a token and return its claims; raises TokenError if it isn't valid."""
    settings = get_settings()
    try:
        claims = jwt.decode(
            token,
            settings.verify_key,
            algorithms=[settings.algorithm],
            audience=settings.audience,
            issuer=settings.issuer,
            options={"require": REQUIRED_CLAIMS},
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenError("Token has expired") from exc
    except jwt.PyJWTError as exc:
        raise TokenError("Invalid token") from exc

    if claims.get("type") != expected_type:
        raise TokenError(f"Expected a {expected_type} token")
    try:
        claims["sub"] = uuid.UUID(claims["sub"])
        claims["jti"] = uuid.UUID(claims["jti"])
    except (ValueError, TypeError, AttributeError) as exc:
        raise TokenError("Invalid token") from exc
    return claims
