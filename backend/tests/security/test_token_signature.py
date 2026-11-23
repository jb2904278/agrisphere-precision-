"""
ADDED (Story 5, Sub-Issue 5.4 - Security Test Suite): invalid signatures and
untrusted claims.
  - Privilege escalation by editing the payload (roles -> ["admin"], or sub ->
    another user) while keeping the original signature: 401.
  - Signature removed, signature from another key, "alg: none", HS256 signed
    with an RS256 public key, kid / jku header tricks: 401.
  - Malformed tokens and the wrong Authorization scheme: 401, never 500.
  - sub that isn't a UUID, or belongs to a deleted / unknown user: 401.
  - A validly signed token that *claims* the admin role still gets 403:
    roles come from the database, not from the token.
"""
import uuid

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.models import User
from tests.security.helpers import auth, b64, unb64

pytestmark = pytest.mark.security

FIELD = "/api/v1/fields/A1"
ADMIN = "/api/v1/admin/users"


def assert_401(res):
    assert res.status_code == 401, res.text
    assert res.headers["www-authenticate"] == "Bearer"


def _resign_payload(token: str, **changes) -> str:
    """Edit the payload but keep the original header and signature."""
    header, payload, signature = token.split(".")
    claims = unb64(payload)
    claims.update(changes)
    return f"{header}.{b64(claims)}.{signature}"


# --- tampering ----------------------------------------------------------------------

def test_editing_roles_in_the_payload_does_not_grant_admin(client, tenants, as_):
    token = as_("alice")["Authorization"].split()[1]
    assert_401(client.get(ADMIN, headers=auth(_resign_payload(token, roles=["admin"]))))


def test_editing_sub_to_impersonate_another_user_is_rejected(client, tenants, as_):
    token = as_("alice")["Authorization"].split()[1]
    assert_401(client.get("/api/v1/fields/B1", headers=auth(_resign_payload(token, sub=str(tenants["bob"].id)))))


def test_extending_exp_in_the_payload_is_rejected(client, tenants, as_):
    token = as_("alice")["Authorization"].split()[1]
    assert_401(client.get(FIELD, headers=auth(_resign_payload(token, exp=4102444800))))  # year 2100


def test_removed_signature_is_rejected(client, tenants, as_):
    header, payload, _ = as_("alice")["Authorization"].split()[1].split(".")
    assert_401(client.get(FIELD, headers=auth(f"{header}.{payload}.")))


def test_signature_from_another_token_is_rejected(client, tenants, as_):
    alice = as_("alice")["Authorization"].split()[1].split(".")
    ada = as_("ada")["Authorization"].split()[1].split(".")
    assert_401(client.get(ADMIN, headers=auth(f"{alice[0]}.{alice[1]}.{ada[2]}")))
    assert_401(client.get(ADMIN, headers=auth(f"{ada[0]}.{alice[1]}.{ada[2]}")))


# --- wrong keys / algorithms -----------------------------------------------------------

def test_token_signed_with_a_guessed_secret_is_rejected(client, tenants, forge):
    for guess in ("secret", "changeme", "test-only-secret-key-0123456789abcdeX"):
        assert_401(client.get(FIELD, headers=auth(forge(tenants["alice"], key=guess.ljust(32, "!")))))


@pytest.mark.parametrize("alg", ["none", "None", "NONE", ""])
def test_alg_none_token_is_rejected(client, tenants, forge, alg):
    payload = forge(tenants["ada"]).split(".")[1]           # complete, valid admin claims
    token = f"{b64({'alg': alg, 'typ': 'JWT'})}.{payload}."  # ...but unsigned
    assert_401(client.get(ADMIN, headers=auth(token)))


@pytest.mark.parametrize("algorithm", ["HS384", "HS512"])
def test_same_secret_with_another_hmac_algorithm_is_rejected(client, tenants, forge, algorithm):
    """The server pins HS256; a token re-signed with HS512 must not be accepted."""
    assert_401(client.get(FIELD, headers=auth(forge(tenants["alice"], algorithm=algorithm))))


def test_rs256_token_from_an_attackers_key_is_rejected(client, tenants, forge):
    attacker = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = attacker.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                 serialization.NoEncryption())
    assert_401(client.get(ADMIN, headers=auth(forge(tenants["ada"], key=pem, algorithm="RS256"))))


def test_header_key_hints_are_ignored(client, tenants, forge):
    """kid / jku / jwk headers can't point the server at an attacker's key."""
    attacker = "attacker-controlled-secret-0123456789"
    token = forge(tenants["ada"], key=attacker,
                  headers={"kid": "../../dev/null", "jku": "https://evil.example/keys.json"})
    assert_401(client.get(ADMIN, headers=auth(token)))


# --- malformed input -------------------------------------------------------------------

@pytest.mark.parametrize("token", [
    "a.b.c",
    "...",
    "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ4In0",           # two segments, no signature part
    "eyJhbGciOiJIUzI1NiJ9.!!!not-base64!!!.sig",
    "eyJhbGciOiJIUzI1NiJ9." + "A" * 5000 + ".sig",   # oversized
    "Bearer.Bearer.Bearer",
    "' OR 1=1 --",
])
def test_malformed_token_is_401_never_500(client, tenants, token):
    assert_401(client.get(FIELD, headers={"Authorization": f"Bearer {token}"}))


@pytest.mark.parametrize("header", [
    None,
    "",
    "Bearer",
    "Bearer ",
    "Basic YWxpY2U6cGFzc3dvcmQ=",
    "Token {token}",
    "{token}",
])
def test_wrong_authorization_scheme_is_401(client, tenants, as_, header):
    token = as_("alice")["Authorization"].split()[1]
    headers = {} if header is None else {"Authorization": header.format(token=token)}
    assert_401(client.get(FIELD, headers=headers))


@pytest.mark.parametrize("sub", ["not-a-uuid", "", "1", "00000000-0000-0000-0000-000000000000"])
def test_sub_that_is_not_a_known_user_is_401(client, tenants, forge, sub):
    assert_401(client.get(FIELD, headers=auth(forge(tenants["alice"], sub=sub))))


@pytest.mark.parametrize("claim", ["sub", "type", "exp", "iat", "nbf", "jti", "iss", "aud"])
def test_each_required_claim_is_enforced(client, tenants, forge, claim):
    assert_401(client.get(FIELD, headers=auth(forge(tenants["alice"], drop=[claim]))))


def test_token_for_a_deleted_user_is_rejected(client, tenants, forge, db_session, make_user):
    ghost = make_user("ghost", "admin")
    token = forge(ghost)
    db_session.delete(db_session.get(User, ghost.id))
    db_session.commit()
    assert_401(client.get(ADMIN, headers=auth(token)))


def test_token_with_a_random_user_id_is_rejected(client, tenants, forge):
    assert_401(client.get(ADMIN, headers=auth(forge(tenants["ada"], sub=str(uuid.uuid4())))))


# --- claims are not trusted for authorisation -------------------------------------------

def test_validly_signed_token_claiming_admin_still_gets_403(client, tenants, forge):
    """Even with the real key, the roles claim is ignored: the DB says Alice is a farmer."""
    token = forge(tenants["alice"], roles=["admin", "agronomist"])
    res = client.get(ADMIN, headers=auth(token))
    assert res.status_code == 403
    assert client.get("/api/v1/fields/B1", headers=auth(token)).status_code == 403
