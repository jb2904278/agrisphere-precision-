"""
ADDED (Story 5, Sub-Issue 5.4 - Security Test Suite): token expiration.
  - An access token is refused the moment it expires (no grace period),
    and also before its nbf ("not before") time.
  - The control case (a token valid for 5 more minutes) passes, so the 401s
    come from the timestamps and not from a broken test helper.
  - Real logins issue a 24 h access token and a 7 day refresh token.
  - Expired refresh tokens can't be swapped for new tokens, and a refresh
    token is never accepted as a bearer token.
  - Every 401 says "WWW-Authenticate: Bearer".
"""
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.services import security, token_service
from tests.security.helpers import PASSWORD, auth

pytestmark = pytest.mark.security

PROTECTED = "/api/v1/fields/A1"


def _now():
    return datetime.now(timezone.utc)


def assert_401(res, detail=None):
    assert res.status_code == 401, res.text
    assert res.headers["www-authenticate"] == "Bearer"
    if detail:
        assert res.json()["detail"] == detail


def test_token_valid_for_five_more_minutes_is_accepted(client, tenants, forge):
    assert client.get(PROTECTED, headers=auth(forge(tenants["alice"]))).status_code == 200


@pytest.mark.parametrize("seconds_ago", [1, 60, 25 * 3600])
def test_access_token_is_refused_once_expired(client, tenants, forge, seconds_ago):
    token = forge(tenants["alice"], iat=_now() - timedelta(hours=26),
                  nbf=_now() - timedelta(hours=26), exp=_now() - timedelta(seconds=seconds_ago))
    assert_401(client.get(PROTECTED, headers=auth(token)), "Token has expired")


def test_expired_admin_token_gets_no_admin_access(client, tenants, forge):
    token = forge(tenants["ada"], exp=_now() - timedelta(seconds=1))
    assert_401(client.get("/api/v1/admin/users", headers=auth(token)), "Token has expired")


def test_token_used_before_its_nbf_is_refused(client, tenants, forge):
    token = forge(tenants["alice"], nbf=_now() + timedelta(minutes=1))
    assert_401(client.get(PROTECTED, headers=auth(token)), "Invalid token")


def test_token_issued_by_create_access_token_in_the_past_expires_after_24h(client, tenants):
    token = security.create_access_token(tenants["alice"], now=_now() - timedelta(hours=24, seconds=1))
    assert_401(client.get(PROTECTED, headers=auth(token)), "Token has expired")
    still_ok = security.create_access_token(tenants["alice"], now=_now() - timedelta(hours=23, minutes=59))
    assert client.get(PROTECTED, headers=auth(still_ok)).status_code == 200


def test_login_issues_24h_access_and_7_day_refresh_tokens(client, tenants):
    res = client.post("/api/v1/auth/login", data={"username": "alice@test.example", "password": PASSWORD})
    assert res.status_code == 200
    body = res.json()
    access = jwt.decode(body["access_token"], options={"verify_signature": False})
    refresh = jwt.decode(body["refresh_token"], options={"verify_signature": False})
    assert access["exp"] - access["iat"] == 24 * 3600
    assert refresh["exp"] - refresh["iat"] == 7 * 24 * 3600
    assert body["expires_in"] == 24 * 3600
    assert access["nbf"] <= access["iat"] + 1


def test_expired_refresh_token_cannot_be_rotated(client, tenants, db_session):
    long_ago = _now() - timedelta(days=8)
    pair, _ = token_service.issue_token_pair(db_session, tenants["alice"], now=long_ago)
    db_session.commit()
    assert_401(client.post("/api/v1/auth/refresh", json={"refresh_token": pair.refresh_token}),
               "Token has expired")


def test_refresh_token_is_never_accepted_as_bearer_token(client, tenants, db_session):
    """Sending the refresh token as a bearer token is never a way around expiry."""
    pair, _ = token_service.issue_token_pair(db_session, tenants["alice"])
    db_session.commit()
    assert_401(client.get(PROTECTED, headers=auth(pair.refresh_token)))
