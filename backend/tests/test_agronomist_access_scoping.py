"""
ADDED (Story 14, Sub-Issue 14.4 - Backend Tests for Agronomist Portfolio & Inspections):
  End-to-end suite (through the HTTP API) for the three Story 14 guarantees.
  1. Assigned client scoping: an agronomist's portfolio holds exactly the
     active fields of their actively assigned clients; revoking an
     assignment, deactivating a farmer or adding a field changes it on the
     next request.
  2. Inspection note persistence: a POSTed note round-trips every value
     through the database (read back in a fresh session and via GET),
     survives the author's assignment being revoked, feeds the portfolio
     Urgency Score, and rejected requests (403 / 422) store nothing.
  3. Cross-consultant access restrictions: two consultants from different
     firms cannot read, write or rank each other's clients' fields, and a
     403 never leaks note content. A client shared by both consultants is
     visible to both, including each other's notes on that field.

FIXES (Story 5, Sub-Issue 5.1 - Users, Roles, Permissions & Audit Schema):
  - Users get their role through user_roles (roles=[get_role(...)]) and
    user ids are UUIDs, so ids in JSON are compared as strings.
"""
from datetime import datetime, timedelta, timezone

import pytest

from app.auth import hash_token
from app.database import SessionLocal
from app.models import (
    AgronomistClientAssignment,
    Farm,
    Field,
    FieldInspectionNote,
    TelemetryReading,
    User,
)

NOW = datetime.now(timezone.utc)
PORTFOLIO = "/api/v1/agronomist/portfolio"


def inspections(field_id):
    return f"/api/v1/fields/{field_id}/inspections"


def auth(name):
    return {"Authorization": f"Bearer {name}-token"}


def portfolio_ids(client, who):
    res = client.get(PORTFOLIO, headers=auth(who))
    assert res.status_code == 200
    return [f["field_id"] for f in res.json()["fields"]]


def note_count(field_id=None):
    db = SessionLocal()
    try:
        q = db.query(FieldInspectionNote)
        if field_id:
            q = q.filter(FieldInspectionNote.field_id == field_id)
        return q.count()
    finally:
        db.close()


NOTE = {
    "observations": "Grey leaf spot lesions on lower canopy",
    "pest_severity": 1,
    "disease_severity": 4,
    "pest_name": "aphids",
    "disease_name": "gray leaf spot",
    "recommended_actions": "Fungicide application within 72h",
    "growth_stage_observed": "mid_season",
    "inspected_at": (NOW - timedelta(hours=3)).isoformat(),
}


@pytest.fixture
def world(db_session, get_role):
    """
    Two consulting firms:
      dana  (GreenField) -> clients alice, carol
      omar  (AgriPro)    -> clients bob,   carol   (carol is shared)
    Fields: ALICE-1, ALICE-2 (alice), BOB-1 (bob), CAROL-1 (carol).
    Every field has a fresh, moist reading so scores are driven by notes.
    """
    def user(name, role, org=None):
        return User(
            email=f"{name}@x.test", full_name=name.title(), roles=[get_role(role)],
            organization_name=org, api_token_hash=hash_token(f"{name}-token"),
        )

    people = {
        "dana": user("dana", "agronomist", "GreenField"),
        "omar": user("omar", "agronomist", "AgriPro"),
        "alice": user("alice", "farmer"),
        "bob": user("bob", "farmer"),
        "carol": user("carol", "farmer"),
    }
    db_session.add_all(people.values())
    db_session.flush()

    farms = {n: Farm(name=f"{n.title()} Farm", owner_user_id=people[n].id) for n in ("alice", "bob", "carol")}
    db_session.add_all(farms.values())
    db_session.flush()

    fields = [("ALICE-1", "alice"), ("ALICE-2", "alice"), ("BOB-1", "bob"), ("CAROL-1", "carol")]
    db_session.add_all([Field(field_id=f, name=f, farm_id=farms[o].id) for f, o in fields])
    db_session.add_all([
        TelemetryReading(
            device_id=f"probe-{f}", field_id=f, timestamp=NOW - timedelta(minutes=5),
            moisture_10cm=30.0, moisture_30cm=30.0, moisture_60cm=30.0,
        )
        for f, _ in fields
    ])
    db_session.add_all([
        AgronomistClientAssignment(agronomist_user_id=people[a].id, farmer_user_id=people[f].id)
        for a, f in [("dana", "alice"), ("dana", "carol"), ("omar", "bob"), ("omar", "carol")]
    ])
    db_session.commit()
    return {n: u.id for n, u in people.items()}


def revoke(db_session, agronomist_id, farmer_id):
    a = (
        db_session.query(AgronomistClientAssignment)
        .filter_by(agronomist_user_id=agronomist_id, farmer_user_id=farmer_id)
        .one()
    )
    a.revoked_at = datetime.now(timezone.utc) + timedelta(seconds=1)
    db_session.commit()


# ============================================================================
# 1. Assigned client scoping
# ============================================================================

class TestAssignedClientScoping:
    def test_each_consultant_sees_only_their_clients(self, client, world):
        assert sorted(portfolio_ids(client, "dana")) == ["ALICE-1", "ALICE-2", "CAROL-1"]
        assert sorted(portfolio_ids(client, "omar")) == ["BOB-1", "CAROL-1"]

    def test_portfolio_entries_name_the_right_client(self, client, world):
        fields = client.get(PORTFOLIO, headers=auth("omar")).json()["fields"]
        owners = {f["field_id"]: f["farmer_user_id"] for f in fields}
        assert owners == {"BOB-1": str(world["bob"]), "CAROL-1": str(world["carol"])}

    def test_revoking_assignment_removes_client_immediately(self, client, world, db_session):
        revoke(db_session, world["dana"], world["alice"])
        assert portfolio_ids(client, "dana") == ["CAROL-1"]
        # Omar's portfolio is unaffected
        assert sorted(portfolio_ids(client, "omar")) == ["BOB-1", "CAROL-1"]

    def test_deactivated_farmer_drops_out(self, client, world, db_session):
        db_session.get(User, world["carol"]).is_active = False
        db_session.commit()
        assert "CAROL-1" not in portfolio_ids(client, "dana")
        assert "CAROL-1" not in portfolio_ids(client, "omar")

    def test_new_field_on_client_farm_appears(self, client, world, db_session):
        bob_farm = db_session.query(Farm).filter_by(owner_user_id=world["bob"]).one()
        db_session.add(Field(field_id="BOB-2", name="New", farm_id=bob_farm.id))
        db_session.commit()
        assert "BOB-2" in portfolio_ids(client, "omar")
        assert "BOB-2" not in portfolio_ids(client, "dana")

    def test_unassigned_field_cannot_be_inspected_even_if_id_is_known(self, client, world):
        assert client.post(inspections("BOB-1"), json=NOTE, headers=auth("dana")).status_code == 403
        assert note_count("BOB-1") == 0


# ============================================================================
# 2. Inspection note persistence
# ============================================================================

class TestInspectionNotePersistence:
    def test_every_value_round_trips_through_the_database(self, client, world):
        res = client.post(inspections("ALICE-1"), json=NOTE, headers=auth("dana"))
        assert res.status_code == 201
        note_id = res.json()["id"]

        db = SessionLocal()  # fresh session: proves it was committed, not cached
        try:
            saved = db.get(FieldInspectionNote, note_id)
            assert saved.field_id == "ALICE-1"
            assert saved.agronomist_user_id == world["dana"]
            for key in ("observations", "pest_severity", "disease_severity", "pest_name",
                        "disease_name", "recommended_actions", "growth_stage_observed"):
                assert getattr(saved, key) == NOTE[key], key
            stored = saved.inspected_at
            stored = stored if stored.tzinfo else stored.replace(tzinfo=timezone.utc)
            assert stored == datetime.fromisoformat(NOTE["inspected_at"])
            assert saved.created_at is not None
        finally:
            db.close()

    def test_get_returns_what_was_posted(self, client, world):
        created = client.post(inspections("ALICE-1"), json=NOTE, headers=auth("dana")).json()
        listed = client.get(inspections("ALICE-1"), headers=auth("alice")).json()
        assert listed == [created]

    def test_notes_are_kept_per_field(self, client, world):
        client.post(inspections("ALICE-1"), json=NOTE, headers=auth("dana"))
        client.post(inspections("ALICE-2"), json={**NOTE, "observations": "second"}, headers=auth("dana"))
        assert [n["observations"] for n in client.get(inspections("ALICE-2"), headers=auth("dana")).json()] == ["second"]

    def test_note_survives_author_losing_the_client(self, client, world, db_session):
        created = client.post(inspections("ALICE-1"), json=NOTE, headers=auth("dana")).json()
        revoke(db_session, world["dana"], world["alice"])

        assert client.get(inspections("ALICE-1"), headers=auth("dana")).status_code == 403
        assert [n["id"] for n in client.get(inspections("ALICE-1"), headers=auth("alice")).json()] == [created["id"]]

    @pytest.mark.parametrize("who,body,expected", [
        ("omar", NOTE, 403),                                   # wrong consultant
        ("alice", NOTE, 403),                                  # farmer
        ("dana", {**NOTE, "disease_severity": 9}, 422),        # invalid body
        ("dana", {**NOTE, "observations": ""}, 422),
    ])
    def test_rejected_requests_store_nothing(self, client, world, who, body, expected):
        assert client.post(inspections("ALICE-1"), json=body, headers=auth(who)).status_code == expected
        assert note_count() == 0

    def test_severe_note_raises_field_to_top_of_portfolio(self, client, world):
        before = client.get(PORTFOLIO, headers=auth("dana")).json()["fields"]
        before_score = {f["field_id"]: f["urgency_score"] for f in before}

        severe = {**NOTE, "pest_severity": 5, "disease_severity": 5}
        assert client.post(inspections("ALICE-2"), json=severe, headers=auth("dana")).status_code == 201

        after = client.get(PORTFOLIO, headers=auth("dana")).json()["fields"]
        top = after[0]
        assert top["field_id"] == "ALICE-2" and top["rank"] == 1
        assert top["breakdown"]["crop_health"] == 1.0
        assert top["urgency_score"] == pytest.approx(before_score["ALICE-2"] + 25.0, abs=0.1)


# ============================================================================
# 3. Cross-consultant access restrictions
# ============================================================================

class TestCrossConsultantRestrictions:
    @pytest.mark.parametrize("who,field_id", [("omar", "ALICE-1"), ("omar", "ALICE-2"), ("dana", "BOB-1")])
    def test_cannot_write_to_other_consultants_client(self, client, world, who, field_id):
        assert client.post(inspections(field_id), json=NOTE, headers=auth(who)).status_code == 403
        assert note_count(field_id) == 0

    def test_cannot_read_other_consultants_notes_and_nothing_leaks(self, client, world):
        client.post(inspections("ALICE-1"), json=NOTE, headers=auth("dana"))

        res = client.get(inspections("ALICE-1"), headers=auth("omar"))
        assert res.status_code == 403
        assert NOTE["observations"] not in res.text
        assert NOTE["disease_name"] not in res.text

    def test_other_consultants_notes_do_not_move_your_portfolio(self, client, world):
        """Omar can't rank Alice's fields, so Dana's severe note there never appears for him."""
        client.post(inspections("ALICE-1"), json={**NOTE, "pest_severity": 5}, headers=auth("dana"))
        assert "ALICE-1" not in portfolio_ids(client, "omar")

    def test_shared_client_is_visible_to_both_consultants(self, client, world):
        client.post(inspections("CAROL-1"), json={**NOTE, "observations": "dana visit"}, headers=auth("dana"))
        client.post(inspections("CAROL-1"), json={**NOTE, "observations": "omar visit",
                                                   "inspected_at": (NOW - timedelta(hours=1)).isoformat()},
                    headers=auth("omar"))

        for who in ("dana", "omar", "carol"):
            res = client.get(inspections("CAROL-1"), headers=auth(who))
            assert res.status_code == 200, who
            notes = res.json()
            assert [n["observations"] for n in notes] == ["omar visit", "dana visit"]
            assert {n["agronomist_name"] for n in notes} == {"Dana", "Omar"}

    def test_revoking_one_consultant_keeps_the_other(self, client, world, db_session):
        revoke(db_session, world["omar"], world["carol"])
        assert client.post(inspections("CAROL-1"), json=NOTE, headers=auth("omar")).status_code == 403
        assert client.post(inspections("CAROL-1"), json=NOTE, headers=auth("dana")).status_code == 201

    def test_farmer_cannot_reach_another_farmers_notes(self, client, world):
        client.post(inspections("BOB-1"), json=NOTE, headers=auth("omar"))
        assert client.get(inspections("BOB-1"), headers=auth("alice")).status_code == 403

    def test_farmer_and_other_roles_cannot_open_a_portfolio(self, client, world):
        assert client.get(PORTFOLIO, headers=auth("alice")).status_code == 403
