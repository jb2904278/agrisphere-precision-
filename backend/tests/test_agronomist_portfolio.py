"""
ADDED (Story 14, Sub-Issue 14.2 - Agronomist Portfolio):
  Tests for GET /api/v1/agronomist/portfolio and the Urgency Score service.
  - Auth: no token -> 401, unknown token -> 401, farmer token -> 403.
  - Scope: only fields of actively assigned client farmers (not other
    farmers, not revoked assignments, not inactive fields).
  - Ranking: highest urgency first, ranks 1..n, no clients -> empty list.
  - Score: dry soil, missing/quarantined telemetry, stale telemetry and
    severe inspection notes raise the score; old notes are ignored.
  Field defaults (FC 32%, WP 14%, root 0.6 m) give TAW = 108 mm.

FIXES (Story 5, Sub-Issue 5.1 - Users, Roles, Permissions & Audit Schema):
  - Users get their role through user_roles (roles=[get_role(...)]) and
    user ids are UUIDs, so ids in JSON are compared as strings.
"""
from datetime import datetime, timedelta, timezone

import pytest

from app.auth import hash_token
from app.models import (
    AgronomistClientAssignment,
    Farm,
    Field,
    FieldInspectionNote,
    TelemetryReading,
    User,
)
from app.services.urgency_score import compute_urgency_score, urgency_level

URL = "/api/v1/agronomist/portfolio"
NOW = datetime.now(timezone.utc)


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def reading(field_id, moisture, at=None, quarantined=False):
    return TelemetryReading(
        device_id=f"probe-{field_id}",
        field_id=field_id,
        timestamp=at or NOW - timedelta(minutes=10),
        moisture_10cm=moisture,
        moisture_30cm=moisture,
        moisture_60cm=moisture,
        is_quarantined=quarantined,
    )


@pytest.fixture
def portfolio(db_session, get_role):
    """
    Dana (agronomist) is assigned to Alice. Bob is another farmer Dana is
    not assigned to; Carol's assignment to Dana was revoked.
    Alice's fields: A-dry (16% moisture), A-nodata (no telemetry),
    A-pest (wet, severity-5 note), A-off (inactive).
    """
    dana = User(email="dana@agro.test", full_name="Dana", roles=[get_role("agronomist")], api_token_hash=hash_token("dana-token"))
    eve = User(email="eve@agro.test", full_name="Eve", roles=[get_role("agronomist")], api_token_hash=hash_token("eve-token"))
    alice = User(email="alice@farm.test", full_name="Alice", roles=[get_role("farmer")], api_token_hash=hash_token("alice-token"))
    bob = User(email="bob@farm.test", full_name="Bob", roles=[get_role("farmer")])
    carol = User(email="carol@farm.test", full_name="Carol", roles=[get_role("farmer")])
    db_session.add_all([dana, eve, alice, bob, carol])
    db_session.flush()

    alice_farm = Farm(name="Sunny Acres", owner_user_id=alice.id)
    bob_farm = Farm(name="Rocky Ridge", owner_user_id=bob.id)
    carol_farm = Farm(name="Old Client", owner_user_id=carol.id)
    db_session.add_all([alice_farm, bob_farm, carol_farm])
    db_session.flush()

    db_session.add_all([
        Field(field_id="A-dry", name="Dry Block", farm_id=alice_farm.id),
        Field(field_id="A-nodata", name="No Data Block", farm_id=alice_farm.id),
        Field(field_id="A-pest", name="Pest Block", farm_id=alice_farm.id),
        Field(field_id="A-off", name="Retired Block", farm_id=alice_farm.id, is_active=False),
        Field(field_id="B-dry", name="Bob Block", farm_id=bob_farm.id),
        Field(field_id="C-dry", name="Carol Block", farm_id=carol_farm.id),
    ])
    db_session.flush()

    db_session.add_all([
        AgronomistClientAssignment(agronomist_user_id=dana.id, farmer_user_id=alice.id),
        AgronomistClientAssignment(
            agronomist_user_id=dana.id, farmer_user_id=carol.id,
            assigned_at=NOW - timedelta(days=10), revoked_at=NOW - timedelta(days=1),
        ),
        reading("A-dry", 16.0),
        reading("A-pest", 30.0),
        reading("B-dry", 16.0),
        reading("C-dry", 16.0),
        FieldInspectionNote(
            field_id="A-pest", agronomist_user_id=dana.id, inspected_at=NOW - timedelta(days=2),
            observations="Heavy rootworm feeding", pest_severity=5,
        ),
    ])
    db_session.commit()
    return {"dana": dana}


# --- Auth -------------------------------------------------------------------

def test_missing_token_is_401(client, portfolio):
    assert client.get(URL).status_code == 401


def test_unknown_token_is_401(client, portfolio):
    assert client.get(URL, headers=auth("nope")).status_code == 401


def test_farmer_is_403(client, portfolio):
    assert client.get(URL, headers=auth("alice-token")).status_code == 403


# --- Scope & ranking --------------------------------------------------------

def test_only_active_assigned_fields_returned(client, portfolio):
    body = client.get(URL, headers=auth("dana-token")).json()
    ids = {f["field_id"] for f in body["fields"]}
    assert ids == {"A-dry", "A-nodata", "A-pest"}
    assert body["total_fields"] == 3
    assert body["agronomist_user_id"] == str(portfolio["dana"].id)


def test_fields_ranked_by_urgency_desc(client, portfolio):
    fields = client.get(URL, headers=auth("dana-token")).json()["fields"]
    assert [f["field_id"] for f in fields] == ["A-dry", "A-nodata", "A-pest"]
    assert [f["rank"] for f in fields] == [1, 2, 3]
    scores = [f["urgency_score"] for f in fields]
    assert scores == sorted(scores, reverse=True)

    dry = fields[0]
    assert dry["recommended_action"] == "IRRIGATE"
    assert dry["urgency_level"] == "HIGH"
    assert dry["farm_name"] == "Sunny Acres" and dry["farmer_name"] == "Alice"
    assert dry["breakdown"]["data_risk"] == 0.0

    assert fields[1]["breakdown"]["data_risk"] == 1.0
    assert fields[2]["breakdown"]["crop_health"] == 1.0


def test_agronomist_without_clients_gets_empty_list(client, portfolio):
    body = client.get(URL, headers=auth("eve-token")).json()
    assert body["total_fields"] == 0 and body["fields"] == []


def test_score_is_live(client, portfolio, db_session):
    """A new, wetter reading lowers the score on the next request."""
    before = client.get(URL, headers=auth("dana-token")).json()["fields"][0]
    db_session.add(reading("A-dry", 31.0, at=NOW - timedelta(minutes=1)))
    db_session.commit()
    after = {f["field_id"]: f for f in client.get(URL, headers=auth("dana-token")).json()["fields"]}
    assert after["A-dry"]["urgency_score"] < before["urgency_score"]
    assert after["A-dry"]["rank"] == 3


# --- Score service ----------------------------------------------------------

def make_field():
    return Field(
        field_id="f", name="f", area_hectares=1.0, crop_type="corn", growth_stage="mid_season",
        field_capacity=32.0, wilting_point=14.0, root_depth_m=0.6, mad_depletion_fraction=0.5,
        irrigation_flow_rate_lph=25000.0, application_efficiency=0.9,
    )


def test_dry_field_score_matches_formula():
    # Dr = 1000 * (0.32 - 0.16) * 0.6 = 96 mm; TAW = 108 -> water 0.889 -> 53.3
    r = compute_urgency_score(make_field(), reading("f", 16.0), None, None, now=NOW)
    assert r.water_stress == pytest.approx(96 / 108, abs=1e-3)
    assert r.urgency_score == pytest.approx(53.3, abs=0.1)
    assert r.current_moisture_pct == 16.0


def test_quarantined_reading_counts_as_data_risk():
    r = compute_urgency_score(make_field(), reading("f", 30.0, quarantined=True), None, None, now=NOW)
    assert r.data_risk == 1.0
    assert r.current_moisture_pct is None


def test_stale_reading_half_data_risk():
    old = reading("f", 30.0, at=NOW - timedelta(hours=30))
    assert compute_urgency_score(make_field(), old, None, None, now=NOW).data_risk == 0.5


def test_old_inspection_note_ignored():
    old_note = FieldInspectionNote(
        field_id="f", agronomist_user_id=1, inspected_at=NOW - timedelta(days=45),
        observations="x", pest_severity=5, disease_severity=0,
    )
    r = compute_urgency_score(make_field(), reading("f", 30.0), None, old_note, now=NOW)
    assert r.crop_health == 0.0


@pytest.mark.parametrize("score,level", [(70, "CRITICAL"), (69.9, "HIGH"), (50, "HIGH"), (25, "MODERATE"), (0, "LOW")])
def test_urgency_levels(score, level):
    assert urgency_level(score) == level
