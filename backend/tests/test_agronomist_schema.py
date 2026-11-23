"""
ADDED (Story 14, Sub-Issue 14.1): schema tests for users, farms,
agronomist_client_assignments, field_inspection_notes and
inspection_note_read_receipts.
  - users: role CHECK, unique email.
  - farms / fields.farm_id: a farm needs a real owner, and a field links to
    its farm.
  - assignments: unique agronomist/farmer pair, no self-assignment, revoked
    after assigned, and the users -> farms -> fields join returns only the
    fields of actively assigned clients.
  - inspection notes: observation text, pest score and timestamp persist,
    severity is limited to 0-5, observations can't be blank, the field must
    exist.
  - read receipts: one per (note, reader), deleted along with their note.

FIXES (Story 5, Sub-Issue 5.1 - Users, Roles, Permissions & Audit Schema):
  - Roles now live in user_roles and user ids are UUIDs: users are built with
    roles=[get_role(...)], role checks read User.role_names, an unknown role
    is an FK error on user_roles, and "unknown owner" uses a random UUID.
"""
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import (
    AgronomistClientAssignment,
    Farm,
    Field,
    FieldInspectionNote,
    InspectionNoteReadReceipt,
    User,
    UserRole,
)


@pytest.fixture
def portfolio(db_session, get_role):
    """
    Two farmers (Alice is a client of agronomist Dana, Bob is not), one farm
    each, and two fields on Alice's farm plus one on Bob's.
    """
    alice = User(email="alice@farm.test", full_name="Alice Farmer", roles=[get_role("farmer")])
    bob = User(email="bob@farm.test", full_name="Bob Farmer", roles=[get_role("farmer")])
    dana = User(
        email="dana@agro.test", full_name="Dana Agronomist", roles=[get_role("agronomist")],
        organization_name="GreenField Consulting",
    )
    db_session.add_all([alice, bob, dana])
    db_session.flush()

    alice_farm = Farm(name="Sunny Acres", owner_user_id=alice.id)
    bob_farm = Farm(name="Rocky Ridge", owner_user_id=bob.id)
    db_session.add_all([alice_farm, bob_farm])
    db_session.flush()

    db_session.add_all([
        Field(field_id="field-A1", name="North Block", farm_id=alice_farm.id),
        Field(field_id="field-A2", name="South Block", farm_id=alice_farm.id),
        Field(field_id="field-B1", name="Ridge Block", farm_id=bob_farm.id),
    ])
    db_session.commit()
    return {"alice": alice, "bob": bob, "dana": dana, "alice_farm": alice_farm, "bob_farm": bob_farm}


def note(agronomist_id, field_id="field-A1", **overrides):
    values = dict(
        field_id=field_id,
        agronomist_user_id=agronomist_id,
        observations="Lower leaves yellowing on the east edge; soil dry at 10 cm.",
        pest_severity=2,
        disease_severity=1,
        pest_name="corn rootworm",
        recommended_actions="Scout again in 3 days; irrigate 20 mm.",
    )
    values.update(overrides)
    return FieldInspectionNote(**values)


# --- users -----------------------------------------------------------------

def test_user_roles_are_stored(db_session, portfolio):
    roles = {u.email: u.role_names for u in db_session.query(User).all()}
    assert roles == {
        "alice@farm.test": {"farmer"},
        "bob@farm.test": {"farmer"},
        "dana@agro.test": {"agronomist"},
    }


def test_unknown_role_is_rejected(db_session, portfolio):
    db_session.add(UserRole(user_id=portfolio["alice"].id, role_id=uuid.uuid4()))
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_duplicate_email_is_rejected(db_session, portfolio, get_role):
    db_session.add(User(email="alice@farm.test", full_name="Alice Again", roles=[get_role("farmer")]))
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_user_is_active_by_default(db_session, portfolio):
    assert db_session.get(User, portfolio["alice"].id).is_active is True


# --- farms / fields ----------------------------------------------------------

def test_farm_for_unknown_owner_is_rejected(db_session):
    db_session.add(Farm(name="Ghost Farm", owner_user_id=uuid.uuid4()))
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_field_for_unknown_farm_is_rejected(db_session):
    db_session.add(Field(field_id="field-X", name="Orphan", farm_id=9999))
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_field_without_farm_is_still_allowed(db_session):
    # Fields created before Story 14 have no farm yet
    db_session.add(Field(field_id="field-legacy", name="Legacy Block"))
    db_session.commit()
    assert db_session.query(Field).filter_by(field_id="field-legacy").one().farm_id is None


# --- agronomist_client_assignments -----------------------------------------

def assigned_field_ids(db_session, agronomist_id):
    """agronomist -> active assignments -> client farms -> fields."""
    rows = (
        db_session.query(Field.field_id)
        .join(Farm, Field.farm_id == Farm.id)
        .join(AgronomistClientAssignment, AgronomistClientAssignment.farmer_user_id == Farm.owner_user_id)
        .filter(
            AgronomistClientAssignment.agronomist_user_id == agronomist_id,
            AgronomistClientAssignment.revoked_at.is_(None),
        )
        .all()
    )
    return sorted(r.field_id for r in rows)


def test_agronomist_sees_only_assigned_clients_fields(db_session, portfolio):
    db_session.add(AgronomistClientAssignment(
        agronomist_user_id=portfolio["dana"].id, farmer_user_id=portfolio["alice"].id,
    ))
    db_session.commit()
    # Alice's two fields; Bob (unassigned) is excluded
    assert assigned_field_ids(db_session, portfolio["dana"].id) == ["field-A1", "field-A2"]


def test_revoked_assignment_hides_client_fields(db_session, portfolio):
    db_session.add(AgronomistClientAssignment(
        agronomist_user_id=portfolio["dana"].id, farmer_user_id=portfolio["alice"].id,
        assigned_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        revoked_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
    ))
    db_session.commit()
    assert assigned_field_ids(db_session, portfolio["dana"].id) == []


def test_duplicate_assignment_is_rejected(db_session, portfolio):
    pair = dict(agronomist_user_id=portfolio["dana"].id, farmer_user_id=portfolio["alice"].id)
    db_session.add(AgronomistClientAssignment(**pair))
    db_session.commit()
    db_session.add(AgronomistClientAssignment(**pair))
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_self_assignment_is_rejected(db_session, portfolio):
    dana_id = portfolio["dana"].id
    db_session.add(AgronomistClientAssignment(agronomist_user_id=dana_id, farmer_user_id=dana_id))
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_revoked_before_assigned_is_rejected(db_session, portfolio):
    db_session.add(AgronomistClientAssignment(
        agronomist_user_id=portfolio["dana"].id, farmer_user_id=portfolio["alice"].id,
        assigned_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
        revoked_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    ))
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_assignment_for_unknown_user_is_rejected(db_session, portfolio):
    db_session.add(AgronomistClientAssignment(
        agronomist_user_id=portfolio["dana"].id, farmer_user_id=uuid.uuid4(),
    ))
    with pytest.raises(IntegrityError):
        db_session.commit()


# --- field_inspection_notes --------------------------------------------------

def test_inspection_note_persists_observation_pest_score_and_timestamp(db_session, portfolio):
    before = datetime.now(timezone.utc) - timedelta(seconds=5)
    db_session.add(note(portfolio["dana"].id))
    db_session.commit()

    stored = db_session.query(FieldInspectionNote).one()
    assert stored.observations.startswith("Lower leaves yellowing")
    assert stored.pest_severity == 2
    assert stored.disease_severity == 1
    assert stored.recommended_actions == "Scout again in 3 days; irrigate 20 mm."
    # inspected_at defaults to the time the note was written
    inspected = stored.inspected_at
    if inspected.tzinfo is None:  # SQLite returns naive UTC
        inspected = inspected.replace(tzinfo=timezone.utc)
    assert inspected >= before


def test_severity_defaults_to_zero(db_session, portfolio):
    db_session.add(FieldInspectionNote(
        field_id="field-A1", agronomist_user_id=portfolio["dana"].id,
        observations="Crop looks healthy.",
    ))
    db_session.commit()
    stored = db_session.query(FieldInspectionNote).one()
    assert (stored.pest_severity, stored.disease_severity) == (0, 0)


@pytest.mark.parametrize("column", ["pest_severity", "disease_severity"])
@pytest.mark.parametrize("value", [-1, 6])
def test_severity_outside_0_to_5_is_rejected(db_session, portfolio, column, value):
    db_session.add(note(portfolio["dana"].id, **{column: value}))
    with pytest.raises(IntegrityError):
        db_session.commit()


@pytest.mark.parametrize("text", ["", "   "])
def test_blank_observations_are_rejected(db_session, portfolio, text):
    db_session.add(note(portfolio["dana"].id, observations=text))
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_note_for_unknown_field_is_rejected(db_session, portfolio):
    db_session.add(note(portfolio["dana"].id, field_id="field-does-not-exist"))
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_field_note_history_is_listed_newest_first(db_session, portfolio):
    dana_id = portfolio["dana"].id
    db_session.add_all([
        note(dana_id, observations="first", inspected_at=datetime(2026, 7, 1, tzinfo=timezone.utc)),
        note(dana_id, observations="second", inspected_at=datetime(2026, 8, 1, tzinfo=timezone.utc)),
        note(dana_id, field_id="field-B1", observations="other field"),
    ])
    db_session.commit()
    history = (
        db_session.query(FieldInspectionNote)
        .filter_by(field_id="field-A1")
        .order_by(FieldInspectionNote.inspected_at.desc())
        .all()
    )
    assert [n.observations for n in history] == ["second", "first"]


# --- inspection_note_read_receipts ------------------------------------------

def test_read_receipt_is_stored(db_session, portfolio):
    n = note(portfolio["dana"].id)
    db_session.add(n)
    db_session.flush()
    db_session.add(InspectionNoteReadReceipt(note_id=n.id, reader_user_id=portfolio["alice"].id))
    db_session.commit()

    receipt = db_session.query(InspectionNoteReadReceipt).one()
    assert (receipt.note_id, receipt.reader_user_id) == (n.id, portfolio["alice"].id)
    assert receipt.read_at is not None


def test_second_receipt_for_same_reader_is_rejected(db_session, portfolio):
    n = note(portfolio["dana"].id)
    db_session.add(n)
    db_session.flush()
    db_session.add(InspectionNoteReadReceipt(note_id=n.id, reader_user_id=portfolio["alice"].id))
    db_session.commit()
    db_session.add(InspectionNoteReadReceipt(note_id=n.id, reader_user_id=portfolio["alice"].id))
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_deleting_note_deletes_its_receipts(db_session, portfolio):
    n = note(portfolio["dana"].id)
    db_session.add(n)
    db_session.flush()
    db_session.add(InspectionNoteReadReceipt(note_id=n.id, reader_user_id=portfolio["alice"].id))
    db_session.commit()

    db_session.delete(n)
    db_session.commit()
    assert db_session.query(InspectionNoteReadReceipt).count() == 0
