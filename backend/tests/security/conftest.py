"""
ADDED (Story 5, Sub-Issue 5.4 - Security Test Suite):
Shared setup for the security suite. Run it on its own with
    pytest tests/security        or        pytest -m security

  - "security" marker, registered here so no pytest.ini is needed.
  - tenants: two farmers on separate farms (Alice: farm A / field A1,
    Bob: farm B / field B1), agronomist Dana assigned to Alice, agronomist
    Omar assigned to nobody, buyer Bea, admin Ada, and ORPHAN (a field with
    no farm). Every user has a known password.
  - as_(name): Authorization header with a real access token for that user.
  - forge(user, drop=(...), key=..., algorithm=..., **claims): a token signed
    with the server's own key (or any key you pass) whose claims you choose,
    for expiry / signature / claim-trust tests.
  - Plain helpers (b64, unb64, auth, PASSWORD) live in helpers.py.
"""
import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.auth import hash_token
from app.models import AgronomistClientAssignment, Farm, Field
from app.services import security
from app.services.security import hash_password
from tests.security.helpers import PASSWORD


def pytest_configure(config):
    config.addinivalue_line("markers", "security: Story 5 auth / RBAC / tenant-isolation security tests")


@pytest.fixture(scope="session")
def password_hash():
    """One bcrypt-12 hash shared by every user (hashing is slow on purpose)."""
    return hash_password(PASSWORD)


@pytest.fixture
def tenants(db_session, make_user, password_hash):
    people = {
        "alice": make_user("alice", "farmer", password_hash=password_hash,
                           api_token_hash=hash_token("alice-api-token")),
        "bob": make_user("bob", "farmer", password_hash=password_hash),
        "dana": make_user("dana", "agronomist", password_hash=password_hash),
        "omar": make_user("omar", "agronomist", password_hash=password_hash),
        "bea": make_user("bea", "buyer", password_hash=password_hash),
        "ada": make_user("ada", "admin", password_hash=password_hash),
    }
    farm_a = Farm(name="Sunny Acres", owner_user_id=people["alice"].id)
    farm_b = Farm(name="Rocky Ridge", owner_user_id=people["bob"].id)
    db_session.add_all([farm_a, farm_b])
    db_session.flush()
    db_session.add_all([
        Field(field_id="A1", name="Alice North Quarter", farm_id=farm_a.id),
        Field(field_id="B1", name="Bob Secret Ridge", farm_id=farm_b.id),
        Field(field_id="ORPHAN", name="No farm yet"),
        AgronomistClientAssignment(agronomist_user_id=people["dana"].id,
                                   farmer_user_id=people["alice"].id),
    ])
    db_session.commit()
    return {"farm_a": farm_a.id, "farm_b": farm_b.id, **people}


@pytest.fixture
def as_(tenants, bearer):
    """as_("alice") -> Authorization header carrying Alice's access token."""
    return lambda name: bearer(tenants[name])


@pytest.fixture
def forge():
    """A token with exactly the claims you want, signed with the server's key by default."""
    def _forge(user, drop=(), key=None, algorithm=None, headers=None, **overrides):
        s = security.get_settings()
        now = datetime.now(timezone.utc)
        claims = {
            "sub": str(user.id), "type": security.ACCESS, "roles": sorted(user.role_names),
            "iat": now, "nbf": now, "exp": now + timedelta(minutes=5),
            "jti": str(uuid.uuid4()), "iss": s.issuer, "aud": s.audience,
        }
        claims.update(overrides)
        for name in drop:
            claims.pop(name, None)
        return jwt.encode(claims, key if key is not None else s.signing_key,
                          algorithm=algorithm or s.algorithm, headers=headers)
    return _forge

