"""
ADDED (Story 12, Crop Season APIs): endpoint tests for
POST /fields/{id}/crops, GET /fields/{id}/crops/current and
GET /fields/{id}/crops/history.

FIXES (Story 12):
  - [Harvest with yield] Completed seasons are now created by posting an
    active season and harvesting it (POST can't create "completed" directly
    any more — tested as a 422).
  - [Growth stage endpoint] GET .../crops/current returns `growth_stage` with
    the display labels "Initial", "Crop Development", "Mid-Season" and
    "Late Season", for today or a given `on_date`.
  - [Corn mid-season at day 60] Growth-stage tests use the 140-day corn
    reference season; test_corn_growth_stage_is_mid_season_at_day_60 checks
    the testing criterion through the API.
  - [History of completed seasons] History returns only completed seasons by
    default, newest harvest first; tests for ordering, exclusions, and the
    optional `?status=` filter.

FIXES (Story 5, Sub-Issue 5.3 - RBAC Guard Dependencies & Audit Logging Middleware):
  - These endpoints now require a logged-in user, so this module's `client`
    is the admin-authenticated admin_client from conftest.
"""
from datetime import date

import pytest

from app.models import Field


@pytest.fixture
def client(admin_client):
    """Story 5.3: endpoints need a logged-in user; act as an admin."""
    return admin_client

BASE = "/api/v1/fields/field-A/crops"


@pytest.fixture
def field_a(db_session):
    db_session.add(Field(field_id="field-A", name="North Block", area_hectares=5.0))
    db_session.commit()


def season_body(**overrides):
    body = {
        "crop_type": "corn",
        "planting_date": "2026-05-01",
        "expected_harvest_date": "2026-09-15",
        "status": "active",
    }
    body.update(overrides)
    return body


def completed_season(client, crop, planted, expected, yield_t_ha=8.0):
    """Create an active season and harvest it on its expected date."""
    created = client.post(BASE, json=season_body(
        crop_type=crop, planting_date=planted, expected_harvest_date=expected, status="active",
    ))
    assert created.status_code == 201, created.text
    resp = client.post(f"{BASE}/{created.json()['id']}/harvest", json={
        "actual_harvest_date": expected, "final_yield_t_per_ha": yield_t_ha,
    })
    assert resp.status_code == 200, resp.text
    return resp.json()


# --- POST /fields/{id}/crops ------------------------------------------------
def test_create_season_returns_201(client, field_a):
    resp = client.post(BASE, json=season_body())
    assert resp.status_code == 201
    body = resp.json()
    assert body["field_id"] == "field-A"
    assert body["crop_type"] == "corn"
    assert body["planting_date"] == "2026-05-01"
    assert body["status"] == "active"
    assert isinstance(body["id"], int)


def test_status_defaults_to_planned(client, field_a):
    body = season_body()
    del body["status"]
    resp = client.post(BASE, json=body)
    assert resp.status_code == 201
    assert resp.json()["status"] == "planned"


def test_crop_type_is_normalised(client, field_a):
    resp = client.post(BASE, json=season_body(crop_type="  Wheat "))
    assert resp.status_code == 201
    assert resp.json()["crop_type"] == "wheat"


def test_unknown_field_returns_404(client):
    resp = client.post("/api/v1/fields/no-such-field/crops", json=season_body())
    assert resp.status_code == 404


def test_second_active_season_returns_409(client, field_a):
    assert client.post(BASE, json=season_body()).status_code == 201
    resp = client.post(BASE, json=season_body(crop_type="wheat"))
    assert resp.status_code == 409


def test_planned_season_allowed_while_one_is_active(client, field_a):
    assert client.post(BASE, json=season_body()).status_code == 201
    resp = client.post(BASE, json=season_body(
        crop_type="wheat", planting_date="2026-10-01",
        expected_harvest_date="2027-07-01", status="planned",
    ))
    assert resp.status_code == 201


def test_unsupported_crop_returns_422(client, field_a):
    resp = client.post(BASE, json=season_body(crop_type="banana"))
    assert resp.status_code == 422
    assert "Unsupported crop_type" in resp.text


@pytest.mark.parametrize("harvest", ["2026-05-01", "2026-04-01"])
def test_harvest_not_after_planting_returns_422(client, field_a, harvest):
    resp = client.post(BASE, json=season_body(expected_harvest_date=harvest))
    assert resp.status_code == 422


@pytest.mark.parametrize("override", [
    {"status": "growing"},
    {"status": "completed"},   # only reachable through the harvest endpoint
    {"status": "cancelled"},
    {"planting_date": "not-a-date"},
    {"unexpected_key": 1},
])
def test_invalid_body_returns_422(client, field_a, override):
    assert client.post(BASE, json=season_body(**override)).status_code == 422


# --- GET /fields/{id}/crops/current -----------------------------------------
def test_current_returns_active_season(client, field_a):
    completed_season(client, "corn", "2025-05-01", "2025-09-15")
    client.post(BASE, json=season_body(crop_type="soybean"))

    resp = client.get(f"{BASE}/current")
    assert resp.status_code == 200
    assert (resp.json()["crop_type"], resp.json()["status"]) == ("soybean", "active")


def test_current_without_active_season_returns_404(client, field_a):
    client.post(BASE, json=season_body(status="planned"))
    resp = client.get(f"{BASE}/current")
    assert resp.status_code == 404
    assert "no active crop season" in resp.json()["detail"]


def test_current_for_unknown_field_returns_404(client):
    assert client.get("/api/v1/fields/no-such-field/crops/current").status_code == 404


# --- Growth stage in GET /fields/{id}/crops/current -------------------------
# 140-day corn season (the reference length): initial days 0-25,
# development 25-60, mid-season 60-110, late season 110-140.
CORN_140 = {"planting_date": "2026-05-01", "expected_harvest_date": "2026-09-18"}


def test_corn_growth_stage_is_mid_season_at_day_60(client, field_a):
    client.post(BASE, json=season_body(**CORN_140))
    day_59 = client.get(f"{BASE}/current", params={"on_date": "2026-06-29"}).json()["growth_stage"]
    day_60 = client.get(f"{BASE}/current", params={"on_date": "2026-06-30"}).json()["growth_stage"]

    assert day_59["stage_label"] == "Crop Development"
    assert (day_60["day_of_season"], day_60["stage_label"]) == (60, "Mid-Season")


@pytest.mark.parametrize("on_date, stage, label, kc", [
    ("2026-04-26", "pre_planting", "Pre-Planting", None),
    ("2026-05-11", "initial", "Initial", 0.30),               # day 10
    ("2026-06-02", "development", "Crop Development", 0.48),  # day 32
    ("2026-07-30", "mid_season", "Mid-Season", 1.20),         # day 90
    ("2026-09-03", "late_season", "Late Season", 0.90),       # day 125
    ("2026-09-28", "post_harvest", "Post-Harvest", None),     # day 150
])
def test_current_includes_growth_stage(client, field_a, on_date, stage, label, kc):
    client.post(BASE, json=season_body(**CORN_140))
    resp = client.get(f"{BASE}/current", params={"on_date": on_date})
    assert resp.status_code == 200

    gs = resp.json()["growth_stage"]
    assert (gs["on_date"], gs["stage"], gs["stage_label"]) == (on_date, stage, label)
    assert gs["kc"] == (pytest.approx(kc) if kc is not None else None)


def test_current_growth_stage_details(client, field_a):
    client.post(BASE, json=season_body(**CORN_140))
    body = client.get(f"{BASE}/current", params={"on_date": "2026-06-02"}).json()

    assert body["crop_type"] == "corn"   # season fields are still there
    gs = body["growth_stage"]
    assert gs["day_of_season"] == 32
    assert gs["season_length_days"] == 140
    assert gs["stage_progress"] == pytest.approx(0.2)


def test_current_growth_stage_defaults_to_today(client, field_a):
    client.post(BASE, json=season_body(**CORN_140))
    gs = client.get(f"{BASE}/current").json()["growth_stage"]
    assert gs["on_date"] == date.today().isoformat()


def test_current_with_invalid_on_date_returns_422(client, field_a):
    client.post(BASE, json=season_body(**CORN_140))
    assert client.get(f"{BASE}/current", params={"on_date": "not-a-date"}).status_code == 422


# --- GET /fields/{id}/crops/history -----------------------------------------
def _seed_mixed_seasons(client):
    """3 completed seasons (harvest order differs from planting order), plus
    one cancelled, one planned and one active season."""
    completed_season(client, "wheat", "2024-10-01", "2025-07-01")    # planted 1st, harvested 2nd
    completed_season(client, "potato", "2025-03-01", "2025-06-15")   # planted 2nd, harvested 1st
    completed_season(client, "soybean", "2025-05-01", "2025-09-15")  # planted 3rd, harvested 3rd

    cancelled = client.post(BASE, json=season_body(
        crop_type="tomato", planting_date="2025-04-01", expected_harvest_date="2025-08-01", status="planned",
    )).json()
    client.patch(f"{BASE}/{cancelled['id']}", json={"status": "cancelled"})
    client.post(BASE, json=season_body(crop_type="cotton", planting_date="2027-04-01",
                                       expected_harvest_date="2027-10-01", status="planned"))
    client.post(BASE, json=season_body(crop_type="corn"))   # active


# --- Testing criterion: history returns all past completed seasons ordered by date
def test_history_returns_completed_seasons_ordered_by_harvest_date(client, field_a):
    _seed_mixed_seasons(client)

    resp = client.get(f"{BASE}/history")
    assert resp.status_code == 200
    seasons = resp.json()
    assert [s["crop_type"] for s in seasons] == ["soybean", "wheat", "potato"]   # newest harvest first
    assert all(s["status"] == "completed" for s in seasons)
    assert [s["actual_harvest_date"] for s in seasons] == ["2025-09-15", "2025-07-01", "2025-06-15"]
    assert all(s["final_yield_t_per_ha"] is not None for s in seasons)


def test_history_excludes_active_planned_and_cancelled(client, field_a):
    _seed_mixed_seasons(client)
    crops = {s["crop_type"] for s in client.get(f"{BASE}/history").json()}
    assert crops.isdisjoint({"corn", "cotton", "tomato"})


def test_history_is_empty_when_nothing_completed(client, field_a):
    client.post(BASE, json=season_body())   # only an active season
    assert client.get(f"{BASE}/history").json() == []


@pytest.mark.parametrize("status, crops", [
    ("cancelled", ["tomato"]),
    ("planned", ["cotton"]),
    ("active", ["corn"]),
    ("completed", ["soybean", "wheat", "potato"]),
])
def test_history_status_filter(client, field_a, status, crops):
    _seed_mixed_seasons(client)
    resp = client.get(f"{BASE}/history", params={"status": status})
    assert [s["crop_type"] for s in resp.json()] == crops


def test_history_status_all_lists_every_season(client, field_a):
    _seed_mixed_seasons(client)
    assert len(client.get(f"{BASE}/history", params={"status": "all"}).json()) == 6


def test_history_with_invalid_status_returns_422(client, field_a):
    assert client.get(f"{BASE}/history", params={"status": "harvested"}).status_code == 422


def test_history_empty_for_field_without_seasons(client, field_a):
    resp = client.get(f"{BASE}/history")
    assert resp.status_code == 200
    assert resp.json() == []


def test_history_for_unknown_field_returns_404(client):
    assert client.get("/api/v1/fields/no-such-field/crops/history").status_code == 404
