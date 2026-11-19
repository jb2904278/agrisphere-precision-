"""
ADDED (Story 5, Sub-Issue 5.1 - Users, Roles, Permissions & Audit Schema):
schema tests for users, roles, user_roles and audit_logs.
  - users: UUID primary key generated automatically; email unique.
  - roles: exactly farmer, agronomist, buyer, admin are seeded; names unique.
  - user_roles: a user can hold several roles but not the same one twice;
    both foreign keys are enforced; deleting a user removes their role
    links; a role that is still assigned can't be deleted.
  - password_hash: a real bcrypt cost-12 hash is accepted; plain text, a
    weaker cost and a truncated hash are rejected by the CHECK; bcrypt
    verifies the right password and rejects the wrong one and the plain
    text itself.
  - audit_logs: rows can be inserted and read back; UPDATE and DELETE are
    blocked; a user with audit history can't be deleted.
"""
import uuid

import bcrypt
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.models import AuditLog, Role, User, UserRole

PASSWORD = "Corn-Field#2026-north"


def bcrypt_hash(password: str, rounds: int = 12) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=rounds)).decode()


@pytest.fixture
def alice(db_session, get_role):
    user = User(email="alice@farm.test", full_name="Alice", roles=[get_role("farmer")])
    db_session.add(user)
    db_session.commit()
    return user


# --- users -----------------------------------------------------------------

def test_user_gets_a_uuid_primary_key(alice):
    assert isinstance(alice.id, uuid.UUID)


def test_user_ids_are_unique(db_session, alice):
    bob = User(email="bob@farm.test", full_name="Bob")
    db_session.add(bob)
    db_session.commit()
    assert bob.id != alice.id


def test_duplicate_email_is_rejected(db_session, alice):
    db_session.add(User(email="alice@farm.test", full_name="Alice Again"))
    with pytest.raises(IntegrityError):
        db_session.commit()


# --- roles -----------------------------------------------------------------

def test_the_four_roles_are_seeded(db_session):
    names = {r.name for r in db_session.query(Role).all()}
    assert names == {"farmer", "agronomist", "buyer", "admin"}
    assert all(isinstance(r.id, uuid.UUID) for r in db_session.query(Role).all())


def test_role_names_are_unique(db_session):
    db_session.add(Role(name="farmer"))
    with pytest.raises(IntegrityError):
        db_session.commit()


# --- user_roles ------------------------------------------------------------

def test_user_can_hold_several_roles(db_session, get_role, alice):
    alice.roles.append(get_role("buyer"))
    db_session.commit()
    db_session.expire_all()
    assert db_session.get(User, alice.id).role_names == {"farmer", "buyer"}
    assert alice.has_role("buyer") and not alice.has_role("admin")


def test_same_role_twice_is_rejected(db_session, get_role, alice):
    db_session.add(UserRole(user_id=alice.id, role_id=get_role("farmer").id))
    with pytest.raises(IntegrityError):
        db_session.commit()


@pytest.mark.parametrize("missing", ["user", "role"])
def test_user_role_foreign_keys_are_enforced(db_session, get_role, alice, missing):
    row = UserRole(
        user_id=uuid.uuid4() if missing == "user" else alice.id,
        role_id=uuid.uuid4() if missing == "role" else get_role("admin").id,
    )
    db_session.add(row)
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_deleting_user_removes_their_role_links(db_session, alice):
    user_id = alice.id
    db_session.delete(alice)
    db_session.commit()
    assert db_session.query(UserRole).filter_by(user_id=user_id).count() == 0


def test_assigned_role_cannot_be_deleted(db_session, get_role, alice):
    farmer_id = get_role("farmer").id
    with pytest.raises(IntegrityError):
        db_session.execute(text("DELETE FROM roles WHERE id = :id"), {"id": farmer_id.hex})
        db_session.commit()


def test_assigned_by_records_the_admin(db_session, get_role, alice):
    admin = User(email="ada@admin.test", full_name="Ada", roles=[get_role("admin")])
    db_session.add(admin)
    db_session.flush()
    db_session.add(UserRole(user_id=alice.id, role_id=get_role("buyer").id, assigned_by=admin.id))
    db_session.commit()
    link = db_session.get(UserRole, (alice.id, get_role("buyer").id))
    assert link.assigned_by == admin.id and link.assigned_at is not None


# --- password_hash (bcrypt, salt factor 12) ----------------------------------

def test_bcrypt_cost_12_hash_is_stored(db_session, alice):
    alice.password_hash = bcrypt_hash(PASSWORD)
    db_session.commit()
    stored = db_session.get(User, alice.id).password_hash
    assert stored.startswith("$2b$12$") and len(stored) == 60


@pytest.mark.parametrize("bad", [
    PASSWORD,                     # plain text
    bcrypt_hash(PASSWORD, 10),    # weaker salt factor
    bcrypt_hash(PASSWORD)[:59],   # truncated
])
def test_non_bcrypt12_password_hash_is_rejected(db_session, alice, bad):
    alice.password_hash = bad
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_password_hash_is_optional(alice):
    assert alice.password_hash is None


def test_bcrypt_verifies_password_and_rejects_plaintext(db_session, alice):
    alice.password_hash = bcrypt_hash(PASSWORD)
    db_session.commit()
    stored = db_session.get(User, alice.id).password_hash.encode()

    assert bcrypt.checkpw(PASSWORD.encode(), stored)
    assert not bcrypt.checkpw(b"wrong-password", stored)
    # The stored value is a salted hash, never the password itself
    assert stored != PASSWORD.encode()
    # Two hashes of the same password differ (random salt)
    assert bcrypt_hash(PASSWORD) != bcrypt_hash(PASSWORD)


# --- audit_logs (append-only) ----------------------------------------------

@pytest.fixture
def audit_entry(db_session, alice):
    entry = AuditLog(
        actor_user_id=alice.id, action="field.delete", entity_type="field",
        entity_id="NORTH-1", details={"name": "North Pivot"}, ip_address="10.0.0.5",
    )
    db_session.add(entry)
    db_session.commit()
    return entry


def test_audit_entry_is_saved_with_actor_and_timestamp(db_session, alice, audit_entry):
    saved = db_session.get(AuditLog, audit_entry.id)
    assert isinstance(saved.id, uuid.UUID)
    assert saved.actor_user_id == alice.id
    assert saved.created_at is not None
    assert saved.details == {"name": "North Pivot"}


def test_system_action_has_no_actor(db_session):
    db_session.add(AuditLog(action="sensor.quarantine", entity_type="sensor", entity_id="probe-1"))
    db_session.commit()
    assert db_session.query(AuditLog).one().actor_user_id is None


def test_audit_entry_cannot_be_updated(db_session, audit_entry):
    with pytest.raises(DBAPIError, match="append-only"):
        db_session.execute(text("UPDATE audit_logs SET action = 'field.create'"))
        db_session.commit()


def test_audit_entry_cannot_be_deleted(db_session, audit_entry):
    with pytest.raises(DBAPIError, match="append-only"):
        db_session.execute(text("DELETE FROM audit_logs"))
        db_session.commit()


def test_user_with_audit_history_cannot_be_deleted(db_session, alice, audit_entry):
    with pytest.raises(IntegrityError):
        db_session.execute(text("DELETE FROM users WHERE id = :id"), {"id": alice.id.hex})
        db_session.commit()


def test_audit_action_cannot_be_blank(db_session):
    db_session.add(AuditLog(action="  ", entity_type="field", entity_id="X"))
    with pytest.raises(IntegrityError):
        db_session.commit()
