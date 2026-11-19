"""
ADDED (Story 5, Sub-Issue 5.5 - Password Complexity Policy & Buyer Market Data):
Story 5: "Passwords must meet entropy complexity requirements and are hashed
using bcrypt with salt factor 12."
  - Policy rules: length 12-72 bytes, 3 of 4 character classes, ~60 bits of
    entropy, no long repeats or keyboard / alphabet sequences, not a common
    password, not containing the user's name or email. Every broken rule is
    reported, not just the first one.
  - POST /api/v1/admin/users: strong password -> 201 and a bcrypt-12 hash
    that logs in; weak -> 422 and no user; duplicate email -> 409;
    non-admin -> 403; the password never reaches the audit log.
  - PUT /api/v1/auth/password: needs the current password (400 if wrong),
    the new one must pass the policy (422) and differ from the current one;
    afterwards the old password and every refresh token stop working.
"""
import pytest

from app.models import AuditLog, RefreshToken, User
from app.services.password_policy import (
    MIN_ENTROPY_BITS, WeakPasswordError, check_password, estimate_entropy_bits, validate_password,
)
from tests.security.helpers import PASSWORD, auth

pytestmark = pytest.mark.security

STRONG = "Violet-Harbor#58-lantern"


def problems_text(password, **kw):
    return " | ".join(check_password(password, **kw))


# --- policy rules -------------------------------------------------------------------------

@pytest.mark.parametrize("password", [
    PASSWORD,
    STRONG,
    "Tr1cky-Orchard-Gate",
    "violet harbor 58 Lantern",
    "Grüne-Wiese_2026!",           # Unicode letters count normally
])
def test_strong_passwords_are_accepted(password):
    assert check_password(password) == []
    validate_password(password)        # doesn't raise
    assert estimate_entropy_bits(password) >= MIN_ENTROPY_BITS


@pytest.mark.parametrize("password,expected", [
    ("Sh0rt!pw", "at least 12 characters"),
    ("alllowercaseletters", "at least 3 of"),
    ("ALLUPPERCASE-LETTERS", "at least 3 of"),
    ("Aaab111cccDDD", "too predictable"),
    ("Grain!!!!Silo42", "more than 3 times in a row"),
    ("Abcd-Field#2026", "sequence"),
    ("Field#9876-Gate", "sequence"),
    ("Qwer-Field#2026", "sequence"),
    ("Password123!", "commonly used"),
    ("P@ssw0rd", "commonly used"),
    ("!!Harvest2026", "commonly used"),
    ("A1-" + "x" * 70, "at most 72 bytes"),
    ("é" * 37 + "A1", "at most 72 bytes"),   # 39 characters, 76 bytes
])
def test_weak_passwords_are_rejected_with_a_reason(password, expected):
    assert expected in problems_text(password)
    with pytest.raises(WeakPasswordError):
        validate_password(password)


@pytest.mark.parametrize("password", ["Alice-Field#2026", "Smith-Garden#2026", "x-aLiCe.SmItH-2026X"])
def test_password_containing_name_or_email_is_rejected(password):
    assert "your name or email" in problems_text(password, email="alice.smith@test.example",
                                                full_name="Alice Smith")


def test_short_name_parts_are_not_banned():
    """'Al' (2 letters) would ban far too much, so only 3+ letter parts count."""
    assert check_password("Al-Violet-Harbor#58", full_name="Al Li") == []


def test_every_problem_is_reported_at_once():
    problems = check_password("aaaa")
    assert len(problems) >= 3


def test_entropy_ignores_repeated_runs():
    assert estimate_entropy_bits("aaaaaaaaaaaaaaaaaaaa") == estimate_entropy_bits("a")
    assert estimate_entropy_bits("") == 0


# --- POST /api/v1/admin/users ---------------------------------------------------------------

def new_user(password=STRONG, **extra):
    return {"email": "Nora@Test.Example", "full_name": "Nora Field", "password": password,
            "roles": ["farmer"], **extra}


def test_admin_creates_user_with_strong_password(client, tenants, as_, db_session):
    res = client.post("/api/v1/admin/users", json=new_user(), headers=as_("ada"))
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["email"] == "nora@test.example" and body["roles"] == ["farmer"]
    assert "password" not in res.text

    row = db_session.query(User).filter_by(email="nora@test.example").one()
    assert row.password_hash.startswith("$2b$12$") and STRONG not in row.password_hash

    login = client.post("/api/v1/auth/login", data={"username": "nora@test.example", "password": STRONG})
    assert login.status_code == 200


@pytest.mark.parametrize("password", ["short", "password123456", "Nora-Field#2026x", "aaaaaaaaaaaaaaaa"])
def test_weak_password_is_422_and_creates_nothing(client, tenants, as_, db_session, password):
    res = client.post("/api/v1/admin/users", json=new_user(password), headers=as_("ada"))
    assert res.status_code == 422
    assert "password" in res.text
    assert db_session.query(User).filter_by(email="nora@test.example").count() == 0


def test_duplicate_email_is_409(client, tenants, as_):
    res = client.post("/api/v1/admin/users", json=new_user(email="ALICE@test.example"), headers=as_("ada"))
    assert res.status_code == 409


@pytest.mark.parametrize("body", [
    {"roles": []},
    {"roles": ["farmer", "farmer"]},
    {"roles": ["superuser"]},
    {"email": "not-an-email"},
    {"is_admin": True},
])
def test_invalid_user_body_is_422(client, tenants, as_, body):
    assert client.post("/api/v1/admin/users", json=new_user(**body), headers=as_("ada")).status_code == 422


@pytest.mark.parametrize("who", ["alice", "dana", "bea"])
def test_only_admins_create_users(client, tenants, as_, who):
    assert client.post("/api/v1/admin/users", json=new_user(), headers=as_(who)).status_code == 403


def test_user_creation_is_audited_without_the_password(client, tenants, as_, db_session):
    client.post("/api/v1/admin/users", json=new_user(), headers=as_("ada"))
    entry = db_session.query(AuditLog).filter_by(action="user.create").one()
    assert entry.actor_user_id == tenants["ada"].id and entry.status_code == 201
    assert STRONG not in str(entry.details)
    assert entry.details["payload"]["password"] == "***"


# --- PUT /api/v1/auth/password -------------------------------------------------------------------

def change(client, headers, current=PASSWORD, new=STRONG):
    return client.put("/api/v1/auth/password", json={"current_password": current, "new_password": new},
                      headers=headers)


def login(client, password):
    return client.post("/api/v1/auth/login", data={"username": "alice@test.example", "password": password})


def test_password_change_switches_passwords_and_logs_out_other_sessions(client, tenants, as_, db_session):
    refresh = login(client, PASSWORD).json()["refresh_token"]

    assert change(client, as_("alice")).status_code == 204

    assert login(client, PASSWORD).status_code == 401
    assert login(client, STRONG).status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": refresh}).status_code == 401
    db_session.expire_all()
    assert db_session.get(User, tenants["alice"].id).password_hash.startswith("$2b$12$")


def test_wrong_current_password_is_400_and_changes_nothing(client, tenants, as_):
    assert change(client, as_("alice"), current="not-my-password").status_code == 400
    assert login(client, PASSWORD).status_code == 200


@pytest.mark.parametrize("new", ["short", "Password123!", "Alice-Field#2026"])
def test_weak_new_password_is_422_and_changes_nothing(client, tenants, as_, new):
    res = change(client, as_("alice"), new=new)
    assert res.status_code == 422
    assert all(item["loc"] == ["body", "new_password"] for item in res.json()["detail"])
    assert login(client, PASSWORD).status_code == 200


def test_new_password_must_differ_from_current(client, tenants, as_):
    assert change(client, as_("alice"), new=PASSWORD).status_code == 422


def test_password_change_needs_a_login(client, tenants):
    assert change(client, {}).status_code == 401


def test_account_without_password_cannot_set_one_this_way(client, tenants, make_user, bearer):
    token_only = make_user("probe-owner", "farmer")      # no password_hash
    assert change(client, bearer(token_only), current="anything").status_code == 400


def test_password_change_is_audited_with_both_passwords_redacted(client, tenants, as_, db_session):
    change(client, as_("alice"))
    entry = db_session.query(AuditLog).filter_by(action="user.password_change").one()
    assert entry.details["payload"] == {"current_password": "***", "new_password": "***"}
    assert PASSWORD not in str(entry.details) and STRONG not in str(entry.details)


def test_refresh_rows_are_revoked_not_deleted(client, tenants, as_, db_session):
    login(client, PASSWORD)
    change(client, as_("alice"))
    db_session.expire_all()
    rows = db_session.query(RefreshToken).filter_by(user_id=tenants["alice"].id).all()
    assert rows and all(r.revoked_at is not None for r in rows)
