"""
ADDED (Story 5, Sub-Issue 5.4 - Security Test Suite): password hashing.
  - bcrypt with cost 12, a fresh salt per hash (same password -> different
    hashes, both verify), never the plaintext.
  - Near-miss passwords (case, whitespace, prefix, empty) don't verify.
  - Unicode passwords work; the 72-byte bcrypt limit is counted in bytes,
    hashing past it raises PasswordTooLongError, and logging in with an
    over-long password is a 401, never a 500.
  - Broken stored values (plaintext, garbage, NULL) never verify.
  - No API response ever contains a password hash.
  - Login runs bcrypt exactly once whether the email exists or not, so
    response time doesn't reveal which accounts exist.
"""
import bcrypt
import pytest

from app import schemas
from app.models import User
from app.services import security
from app.services.security import (
    MAX_PASSWORD_BYTES, PasswordTooLongError, hash_password, verify_password,
)
from tests.security.helpers import PASSWORD

pytestmark = pytest.mark.security


def login(client, email, password):
    return client.post("/api/v1/auth/login", data={"username": email, "password": password})


# --- the hash itself -------------------------------------------------------------------

def test_hash_is_bcrypt_cost_12_and_not_the_plaintext(password_hash):
    assert password_hash.startswith("$2b$12$") and len(password_hash) == 60
    assert PASSWORD not in password_hash
    assert bcrypt.checkpw(PASSWORD.encode(), password_hash.encode())


def test_every_hash_gets_its_own_salt():
    first, second = hash_password(PASSWORD), hash_password(PASSWORD)
    assert first != second
    assert first[:29] != second[:29]          # "$2b$12$" + 22-char salt
    assert verify_password(PASSWORD, first) and verify_password(PASSWORD, second)


def test_database_stores_only_the_hash(tenants, db_session):
    db_session.expire_all()
    row = db_session.get(User, tenants["alice"].id)
    assert row.password_hash.startswith("$2b$12$")
    assert PASSWORD not in row.password_hash


# --- verification ------------------------------------------------------------------------

@pytest.mark.parametrize("attempt", [
    "wrong-password",
    PASSWORD.upper(),
    PASSWORD.lower(),
    PASSWORD + " ",
    " " + PASSWORD,
    PASSWORD[:-1],
    PASSWORD + "x",
    "",
])
def test_near_miss_passwords_do_not_verify(password_hash, attempt):
    assert verify_password(attempt, password_hash) is False


def test_correct_password_verifies(password_hash):
    assert verify_password(PASSWORD, password_hash) is True


@pytest.mark.parametrize("stored", [None, "", PASSWORD, "not-a-hash", "$2b$12$tooshort"])
def test_broken_stored_values_never_verify(stored):
    assert verify_password(PASSWORD, stored) is False


def test_unicode_password_round_trips():
    pw = "pässwörd-密码-\U0001f33e"
    h = hash_password(pw)
    assert verify_password(pw, h)
    assert not verify_password("passwort-密码-\U0001f33e", h)


# --- bcrypt's 72-byte limit ---------------------------------------------------------------

def test_exactly_72_bytes_is_allowed():
    pw = "a" * MAX_PASSWORD_BYTES
    assert verify_password(pw, hash_password(pw))


@pytest.mark.parametrize("pw", [
    "a" * (MAX_PASSWORD_BYTES + 1),
    "é" * 37,                     # 37 characters but 74 bytes in UTF-8
])
def test_hashing_past_72_bytes_raises_a_clear_error(pw):
    with pytest.raises(PasswordTooLongError, match="at most 72 bytes"):
        hash_password(pw)


def test_password_too_long_error_is_a_value_error():
    assert issubclass(PasswordTooLongError, ValueError)


def test_verifying_an_over_long_password_is_false_not_an_error(password_hash):
    assert verify_password(PASSWORD + "x" * 80, password_hash) is False


def test_login_with_an_over_long_password_is_401_not_500(client, tenants):
    res = login(client, "alice@test.example", "x" * 500)
    assert res.status_code == 401
    assert res.json()["detail"] == "Incorrect email or password"


def test_password_longer_than_72_bytes_is_not_silently_truncated():
    """With old bcrypt, PASSWORD + anything would match a 72-byte prefix; here it can't."""
    pw = "k" * MAX_PASSWORD_BYTES
    h = hash_password(pw)
    assert not verify_password(pw + "-extra", h)


# --- no hash leaves the server ---------------------------------------------------------------

def test_no_response_contains_a_password_hash(client, tenants, as_):
    responses = [
        login(client, "alice@test.example", PASSWORD),
        login(client, "alice@test.example", "wrong"),
        client.get("/api/v1/admin/users", headers=as_("ada")),
        client.put(f"/api/v1/admin/users/{tenants['bob'].id}/roles",
                   json={"roles": ["farmer", "buyer"]}, headers=as_("ada")),
        client.get("/openapi.json"),
    ]
    for res in responses:
        assert res.status_code < 500
        assert "$2b$" not in res.text
        assert "password_hash" not in res.text


def test_admin_user_schema_has_no_password_field():
    assert not any("password" in name for name in schemas.UserAdminOut.model_fields)


# --- timing: unknown emails cost the same bcrypt work -------------------------------------------

@pytest.fixture
def checkpw_calls(monkeypatch):
    calls = []
    real = bcrypt.checkpw

    def counting(password, hashed):
        calls.append(hashed)
        return real(password, hashed)

    monkeypatch.setattr(security.bcrypt, "checkpw", counting)
    return calls


@pytest.mark.parametrize("email,password", [
    ("alice@test.example", PASSWORD),          # success
    ("alice@test.example", "wrong"),           # wrong password
    ("nobody@test.example", PASSWORD),         # unknown email
])
def test_login_runs_bcrypt_exactly_once(client, tenants, checkpw_calls, email, password):
    login(client, email, password)
    assert len(checkpw_calls) == 1
    assert checkpw_calls[0].startswith(b"$2b$12$")   # full-cost hash, even for the dummy


def test_inactive_user_also_costs_one_bcrypt_check(client, tenants, db_session, checkpw_calls):
    db_session.get(User, tenants["bob"].id).is_active = False
    db_session.commit()
    assert login(client, "bob@test.example", PASSWORD).status_code == 401
    assert len(checkpw_calls) == 1
