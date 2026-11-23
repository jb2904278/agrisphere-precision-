"""
ADDED (Story 5, Sub-Issue 5.2 - JWT Authentication & Token Lifecycle Service):
Tests for POST /api/v1/auth/login, POST /api/v1/auth/refresh and the token
utilities in app/services/security.py.
  - Login: valid credentials -> 200 with access + refresh token (Story 5
    testing criterion); email is case-insensitive; last_login_at recorded;
    wrong password / unknown email / inactive user / no password -> 401 with
    the same message; missing form fields -> 422.
  - Access token: 24 h lifetime, sub = user UUID, roles, type "access",
    issuer + audience.
  - Refresh: returns a new pair and revokes the old token (rotation, linked
    by replaced_by_id); reusing an old token -> 401 and revokes every token
    of that user; access token, expired, tampered, unknown or
    inactive-user tokens -> 401; extra keys -> 422.
  - Signature checks: tampered token, other secret, "alg: none", wrong
    issuer / audience and wrong token type are rejected.
  - RS256: tokens are signed with the private key and verified with the
    public key; an HS256 token forged with the public key is rejected.
  - Config: a missing or short HS256 secret is refused (500 on login).
  - bcrypt: right password accepted; wrong password, plain-text "hash" and
    unknown user rejected.
"""
import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.models import RefreshToken, User
from app.services import security, token_service
from app.services.security import AuthConfigError, TokenError, hash_password

LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"
PASSWORD = "Corn-Field#2026-north"


@pytest.fixture
def users(db_session, get_role):
    people = {
        "ada": User(email="ada@admin.test", full_name="Ada", password_hash=hash_password(PASSWORD),
                    roles=[get_role("admin")]),
        "dana": User(email="dana@agro.test", full_name="Dana", password_hash=hash_password(PASSWORD),
                     roles=[get_role("agronomist"), get_role("buyer")]),
        "ina": User(email="ina@farm.test", full_name="Ina", password_hash=hash_password(PASSWORD),
                    roles=[get_role("farmer")], is_active=False),
        "nopw": User(email="nopw@farm.test", full_name="No Password", roles=[get_role("farmer")]),
    }
    db_session.add_all(people.values())
    db_session.commit()
    return {name: u.id for name, u in people.items()}


def login(client, email="ada@admin.test", password=PASSWORD):
    return client.post(LOGIN, data={"username": email, "password": password})


def tokens(client, **kw):
    res = login(client, **kw)
    assert res.status_code == 200, res.text
    return res.json()


def refresh(client, token):
    return client.post(REFRESH, json={"refresh_token": token})


# --- login -------------------------------------------------------------------

def test_valid_credentials_return_access_and_refresh_token(client, users):
    res = login(client)
    assert res.status_code == 200
    body = res.json()
    assert body["access_token"] and body["refresh_token"]
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 24 * 3600


def test_access_token_claims(client, users):
    claims = security.decode_token(tokens(client)["access_token"], security.ACCESS)
    assert claims["sub"] == users["ada"]
    assert claims["type"] == "access"
    assert claims["roles"] == ["admin"]
    assert claims["exp"] - claims["iat"] == 24 * 3600
    assert claims["iss"] == "naa-irrigation-api" and claims["aud"] == "naa-irrigation-clients"


def test_token_lists_every_role(client, users):
    claims = security.decode_token(tokens(client, email="dana@agro.test")["access_token"], security.ACCESS)
    assert claims["roles"] == ["agronomist", "buyer"]


def test_email_is_case_insensitive(client, users):
    assert login(client, email="  ADA@Admin.Test ").status_code == 200


def test_login_records_last_login_and_refresh_row(client, users, db_session):
    body = tokens(client)
    db_session.expire_all()
    assert db_session.get(User, users["ada"]).last_login_at is not None

    jti = security.decode_token(body["refresh_token"], security.REFRESH)["jti"]
    row = db_session.get(RefreshToken, jti)
    assert row.user_id == users["ada"] and row.revoked_at is None
    assert row.expires_at - row.issued_at == timedelta(days=7)


@pytest.mark.parametrize("email,password", [
    ("ada@admin.test", "wrong-password"),   # wrong password
    ("ghost@nowhere.test", PASSWORD),       # unknown email
    ("ina@farm.test", PASSWORD),            # inactive user
    ("nopw@farm.test", PASSWORD),           # no password set
])
def test_bad_login_is_401_with_same_message(client, users, email, password):
    res = login(client, email=email, password=password)
    assert res.status_code == 401
    assert res.json()["detail"] == "Incorrect email or password"
    assert res.headers["www-authenticate"] == "Bearer"


def test_failed_login_issues_no_tokens(client, users, db_session):
    login(client, password="wrong-password")
    assert db_session.query(RefreshToken).count() == 0


@pytest.mark.parametrize("data", [
    {"username": "ada@admin.test"},
    {"username": "ada@admin.test", "password": ""},
    {"password": PASSWORD},
    {},
])
def test_missing_form_fields_is_422(client, users, data):
    assert client.post(LOGIN, data=data).status_code == 422


def test_login_requires_form_body_not_json(client, users):
    assert client.post(LOGIN, json={"username": "ada@admin.test", "password": PASSWORD}).status_code == 422


# --- refresh -----------------------------------------------------------------

def test_refresh_returns_new_pair_and_revokes_old(client, users, db_session):
    first = tokens(client)
    res = refresh(client, first["refresh_token"])
    assert res.status_code == 200
    second = res.json()
    assert second["refresh_token"] != first["refresh_token"]
    assert security.decode_token(second["access_token"], security.ACCESS)["sub"] == users["ada"]

    old_jti = security.decode_token(first["refresh_token"], security.REFRESH)["jti"]
    new_jti = security.decode_token(second["refresh_token"], security.REFRESH)["jti"]
    db_session.expire_all()
    old = db_session.get(RefreshToken, old_jti)
    assert old.revoked_at is not None and old.replaced_by_id == new_jti
    assert db_session.get(RefreshToken, new_jti).revoked_at is None


def test_reused_refresh_token_revokes_the_whole_family(client, users, db_session):
    first = tokens(client)
    second = refresh(client, first["refresh_token"]).json()

    res = refresh(client, first["refresh_token"])           # replayed (stolen) token
    assert res.status_code == 401
    assert res.json()["detail"] == "Refresh token has already been used"
    assert refresh(client, second["refresh_token"]).status_code == 401   # newest one is dead too
    assert db_session.query(RefreshToken).filter(RefreshToken.revoked_at.is_(None)).count() == 0


def test_reuse_only_logs_out_that_user(client, users, db_session):
    ada = tokens(client)
    dana = tokens(client, email="dana@agro.test")
    refresh(client, ada["refresh_token"])
    refresh(client, ada["refresh_token"])                   # Ada's family revoked
    assert refresh(client, dana["refresh_token"]).status_code == 200


def test_access_token_cannot_be_used_to_refresh(client, users):
    res = refresh(client, tokens(client)["access_token"])
    assert res.status_code == 401
    assert res.headers["www-authenticate"] == "Bearer"


def test_expired_refresh_token_is_401(client, users, db_session):
    user = db_session.get(User, users["ada"])
    pair, _ = token_service.issue_token_pair(
        db_session, user, now=datetime.now(timezone.utc) - timedelta(days=8),
    )
    db_session.commit()
    res = refresh(client, pair.refresh_token)
    assert res.status_code == 401 and res.json()["detail"] == "Token has expired"


def test_refresh_token_without_db_row_is_401(client, users, db_session):
    forged = security.create_refresh_token(db_session.get(User, users["ada"]), uuid.uuid4())
    assert refresh(client, forged).status_code == 401


def test_refresh_for_deactivated_user_is_401(client, users, db_session):
    body = tokens(client)
    db_session.get(User, users["ada"]).is_active = False
    db_session.commit()
    assert refresh(client, body["refresh_token"]).status_code == 401


@pytest.mark.parametrize("payload", [{}, {"refresh_token": ""}, {"refresh_token": "x", "extra": 1}])
def test_bad_refresh_body_is_422(client, users, payload):
    assert client.post(REFRESH, json=payload).status_code == 422


def test_garbage_refresh_token_is_401(client, users):
    assert refresh(client, "not-a-jwt").status_code == 401


def test_deleting_user_deletes_their_refresh_tokens(client, users, db_session):
    tokens(client)
    db_session.delete(db_session.get(User, users["ada"]))
    db_session.commit()
    assert db_session.query(RefreshToken).count() == 0


# --- signature / claim checks --------------------------------------------------

def _claims_of(token):
    return jwt.decode(token, options={"verify_signature": False})


def test_tampered_token_is_rejected(client, users):
    token = tokens(client)["refresh_token"]
    head, payload, sig = token.split(".")
    tampered = f"{head}.{payload}.{sig[:-4]}{'AAAA' if sig[-4:] != 'AAAA' else 'BBBB'}"
    with pytest.raises(TokenError):
        security.decode_token(tampered, security.REFRESH)
    assert refresh(client, tampered).status_code == 401


def test_token_signed_with_another_secret_is_rejected(client, users):
    claims = _claims_of(tokens(client)["access_token"])
    forged = jwt.encode(claims, "another-secret-that-is-long-enough-123", algorithm="HS256")
    with pytest.raises(TokenError):
        security.decode_token(forged, security.ACCESS)


def test_alg_none_token_is_rejected(client, users):
    claims = _claims_of(tokens(client)["access_token"])
    unsigned = jwt.encode(claims, None, algorithm="none")
    with pytest.raises(TokenError):
        security.decode_token(unsigned, security.ACCESS)


@pytest.mark.parametrize("claim,value", [("iss", "someone-else"), ("aud", "other-app")])
def test_wrong_issuer_or_audience_is_rejected(client, users, claim, value):
    claims = {**_claims_of(tokens(client)["access_token"]), claim: value}
    forged = jwt.encode(claims, security.get_settings().signing_key, algorithm="HS256")
    with pytest.raises(TokenError):
        security.decode_token(forged, security.ACCESS)


def test_missing_required_claim_is_rejected(client, users):
    claims = _claims_of(tokens(client)["access_token"])
    del claims["jti"]
    forged = jwt.encode(claims, security.get_settings().signing_key, algorithm="HS256")
    with pytest.raises(TokenError):
        security.decode_token(forged, security.ACCESS)


def test_refresh_token_is_not_an_access_token(client, users):
    with pytest.raises(TokenError, match="access"):
        security.decode_token(tokens(client)["refresh_token"], security.ACCESS)


def test_expired_access_token_is_rejected(users, db_session):
    user = db_session.get(User, users["ada"])
    token = security.create_access_token(user, now=datetime.now(timezone.utc) - timedelta(hours=25))
    with pytest.raises(TokenError, match="expired"):
        security.decode_token(token, security.ACCESS)


# --- RS256 -------------------------------------------------------------------

@pytest.fixture
def rs256(monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption(),
    ).decode()
    public_pem = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode()
    monkeypatch.setenv("JWT_ALGORITHM", "RS256")
    monkeypatch.setenv("JWT_PRIVATE_KEY", private_pem)
    monkeypatch.setenv("JWT_PUBLIC_KEY", public_pem)
    return public_pem


def test_rs256_login_and_refresh(client, users, rs256):
    body = tokens(client)
    assert jwt.get_unverified_header(body["access_token"])["alg"] == "RS256"
    # Anyone with only the public key can verify it
    claims = jwt.decode(body["access_token"], rs256, algorithms=["RS256"], audience="naa-irrigation-clients")
    assert claims["sub"] == str(users["ada"])
    assert refresh(client, body["refresh_token"]).status_code == 200


def test_rs256_rejects_hs256_token_forged_with_public_key(client, users, rs256):
    claims = _claims_of(tokens(client)["access_token"])
    import hmac, hashlib, base64, json  # build by hand: PyJWT refuses PEM keys as HMAC secrets

    def b64(data):
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode()
    signing_input = f"{b64(json.dumps({'alg': 'HS256', 'typ': 'JWT'}).encode())}.{b64(json.dumps(claims).encode())}"
    sig = hmac.new(rs256.encode(), signing_input.encode(), hashlib.sha256).digest()
    with pytest.raises(TokenError):
        security.decode_token(f"{signing_input}.{b64(sig)}", security.ACCESS)


# --- configuration -------------------------------------------------------------

@pytest.mark.parametrize("secret", [None, "too-short"])
def test_missing_or_short_secret_is_refused(monkeypatch, secret):
    if secret is None:
        monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    else:
        monkeypatch.setenv("JWT_SECRET_KEY", secret)
    with pytest.raises(AuthConfigError):
        security.get_settings()


def test_login_without_jwt_config_is_500_and_issues_nothing(client, users, db_session, monkeypatch):
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    assert login(client).status_code == 500
    assert db_session.query(RefreshToken).count() == 0


def test_unknown_algorithm_is_refused(monkeypatch):
    monkeypatch.setenv("JWT_ALGORITHM", "none")
    with pytest.raises(AuthConfigError):
        security.get_settings()


# --- bcrypt --------------------------------------------------------------------

def test_password_verification():
    stored = hash_password(PASSWORD)
    assert stored.startswith("$2b$12$")
    assert security.verify_password(PASSWORD, stored)
    assert not security.verify_password("wrong-password", stored)
    assert not security.verify_password(PASSWORD, PASSWORD)     # plain text stored -> rejected
    assert not security.verify_password(PASSWORD, None)         # unknown user
