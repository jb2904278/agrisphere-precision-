"""
ADDED (Story 14, Sub-Issue 14.3 - Field Inspection Notes API):
  Tests for POST / GET /api/v1/fields/{field_id}/inspections.
  - POST: assigned agronomist -> 201 (author from token, values saved);
    unassigned / revoked agronomist, farmer, admin -> 403; no token -> 401;
    unknown or inactive field -> 404; field with no farm -> 403.
  - POST validation (422): blank observations, severity outside 0-5,
    string severity, future inspected_at, naive inspected_at, unknown key,
    bad growth stage.
  - GET: assigned agronomist, owner farmer and admin can read; other
    farmer and unassigned / revoked agronomist -> 403; newest first;
    limit/offset paging; notes from every author on the field are listed.

FIXES (Story 5, Sub-Issue 5.1 - Users, Roles, Permissions & Audit Schema):
  - Users get their role through user_roles (roles=[get_role(...)]) and
    user ids are UUIDs, so ids in JSON are compared as strings.
"""
from datetime import datetime, timedelta, timezone

import pytest

from app.auth import hash_token
from app.models import AgronomistClientAssignment, Farm, Field, FieldInspectionNote, User

NOW = datetime.now(timezone.utc)


def url(field_id="A1"):
    return f"/api/v1/fields/{field_id}/inspections"


def auth(token):
    return {"Authorization": f"Bearer {token}"}


VALID = {
    "observations": "Rootworm larvae on 30% of sampled plants",
    "pest_severity": 3,
    "disease_severity": 1,
    "pest_name": "corn rootworm",
    "recommended_actions": "Apply soil insecticide within 5 days",
    "growth_stage_observed": "development",
}


@pytest.fixture
def world(db_session, get_role):
    """
    Alice (farmer) owns A1, A-off (inactive). Bob (farmer) owns B1.
    Dana: agronomist assigned to Alice. Gus: agronomist also assigned to
    Alice. Eve: agronomist with no clients. Frank: agronomist whose Alice
    assignment was revoked. Ada: admin. ORPHAN: field with no farm.
    """
    def user(name, role):
        return User(email=f"{name}@x.test", full_name=name.title(), roles=[get_role(role)], api_token_hash=hash_token(f"{name}-token"))

    people = {n: user(n, r) for n, r in [
        ("alice", "farmer"), ("bob", "farmer"), ("dana", "agronomist"), ("gus", "agronomist"),
        ("eve", "agronomist"), ("frank", "agronomist"), ("ada", "admin"),
    ]}
    db_session.add_all(people.values())
    db_session.flush()

    alice_farm = Farm(name="Sunny Acres", owner_user_id=people["alice"].id)
    bob_farm = Farm(name="Rocky Ridge", owner_user_id=people["bob"].id)
    db_session.add_all([alice_farm, bob_farm])
    db_session.flush()

    db_session.add_all([
        Field(field_id="A1", name="North", farm_id=alice_farm.id),
        Field(field_id="A-off", name="Retired", farm_id=alice_farm.id, is_active=False),
        Field(field_id="B1", name="Ridge", farm_id=bob_farm.id),
        Field(field_id="ORPHAN", name="Unassigned"),
    ])
    db_session.add_all([
        AgronomistClientAssignment(agronomist_user_id=people["dana"].id, farmer_user_id=people["alice"].id),
        AgronomistClientAssignment(agronomist_user_id=people["gus"].id, farmer_user_id=people["alice"].id),
        AgronomistClientAssignment(
            agronomist_user_id=people["frank"].id, farmer_user_id=people["alice"].id,
            assigned_at=NOW - timedelta(days=5), revoked_at=NOW - timedelta(days=1),
        ),
    ])
    db_session.commit()
    return {n: u.id for n, u in people.items()}


# --- POST: authorization ----------------------------------------------------

def test_assigned_agronomist_creates_note(client, world, db_session):
    res = client.post(url(), json=VALID, headers=auth("dana-token"))
    assert res.status_code == 201
    body = res.json()
    assert body["agronomist_user_id"] == str(world["dana"])
    assert body["agronomist_name"] == "Dana"
    assert body["pest_severity"] == 3 and body["pest_name"] == "corn rootworm"
    assert body["inspected_at"] is not None

    saved = db_session.get(FieldInspectionNote, body["id"])
    assert saved.field_id == "A1" and saved.observations == VALID["observations"]


def test_author_cannot_be_spoofed_in_body(client, world):
    res = client.post(url(), json={**VALID, "agronomist_user_id": str(world["gus"])}, headers=auth("dana-token"))
    assert res.status_code == 422


@pytest.mark.parametrize("who", ["eve", "frank", "alice", "bob", "ada"])
def test_post_forbidden_for_others(client, world, who):
    assert client.post(url(), json=VALID, headers=auth(f"{who}-token")).status_code == 403


def test_post_without_token_is_401(client, world):
    assert client.post(url(), json=VALID).status_code == 401


@pytest.mark.parametrize("field_id", ["NOPE", "A-off"])
def test_post_unknown_or_inactive_field_is_404(client, world, field_id):
    assert client.post(url(field_id), json=VALID, headers=auth("dana-token")).status_code == 404


def test_post_on_field_without_farm_is_403(client, world):
    assert client.post(url("ORPHAN"), json=VALID, headers=auth("dana-token")).status_code == 403


# --- POST: validation -------------------------------------------------------

@pytest.mark.parametrize("patch", [
    {"observations": "   "},
    {"pest_severity": 6},
    {"disease_severity": -1},
    {"pest_severity": "3"},
    {"inspected_at": (NOW + timedelta(days=1)).isoformat()},
    {"inspected_at": "2026-11-01T10:00:00"},
    {"growth_stage_observed": "flowering"},
    {"unexpected": "x"},
])
def test_invalid_body_is_422(client, world, patch):
    assert client.post(url(), json={**VALID, **patch}, headers=auth("dana-token")).status_code == 422


def test_missing_observations_is_422(client, world):
    body = {k: v for k, v in VALID.items() if k != "observations"}
    assert client.post(url(), json=body, headers=auth("dana-token")).status_code == 422


def test_inspected_at_is_stored_in_utc(client, world):
    res = client.post(
        url(), json={**VALID, "inspected_at": "2026-10-01T08:00:00-04:00"}, headers=auth("dana-token"),
    )
    assert res.status_code == 201
    assert res.json()["inspected_at"].startswith("2026-10-01T12:00:00")


# --- GET --------------------------------------------------------------------

@pytest.fixture
def notes(client, world):
    for days, who in [(3, "dana"), (1, "gus"), (2, "dana")]:
        body = {**VALID, "observations": f"{who} {days}d", "inspected_at": (NOW - timedelta(days=days)).isoformat()}
        assert client.post(url(), json=body, headers=auth(f"{who}-token")).status_code == 201


@pytest.mark.parametrize("who", ["dana", "gus", "alice", "ada"])
def test_get_allowed(client, notes, who):
    res = client.get(url(), headers=auth(f"{who}-token"))
    assert res.status_code == 200
    assert [n["observations"] for n in res.json()] == ["gus 1d", "dana 2d", "dana 3d"]


@pytest.mark.parametrize("who", ["bob", "eve", "frank"])
def test_get_forbidden(client, notes, who):
    assert client.get(url(), headers=auth(f"{who}-token")).status_code == 403


def test_get_without_token_is_401(client, world):
    assert client.get(url()).status_code == 401


def test_get_unknown_field_is_404(client, world):
    assert client.get(url("NOPE"), headers=auth("ada-token")).status_code == 404


def test_get_orphan_field_admin_only(client, world):
    assert client.get(url("ORPHAN"), headers=auth("ada-token")).json() == []
    assert client.get(url("ORPHAN"), headers=auth("dana-token")).status_code == 403


def test_get_paging(client, notes):
    res = client.get(url(), params={"limit": 1, "offset": 1}, headers=auth("alice-token"))
    assert [n["observations"] for n in res.json()] == ["dana 2d"]
    assert client.get(url(), params={"limit": 0}, headers=auth("alice-token")).status_code == 422


def test_get_only_returns_this_fields_notes(client, world, db_session):
    db_session.add(FieldInspectionNote(field_id="B1", agronomist_user_id=world["eve"], observations="other farm"))
    db_session.commit()
    assert client.get(url(), headers=auth("alice-token")).json() == []
