"""
ADDED (Story 12, Sub-Issue 12.4 — Backend Tests for Crop Cycles & Stage Calculation):
  1. Invalid date sequences  — rejected by the API (422), the database CHECK
     constraint, and the stage calculator.
  2. Overlapping active seasons — a second active season on a field is a 409,
     whether created directly, activated later, or sent concurrently.
  3. Harvest completion transitions — active -> completed lifecycle, final
     states, freeing the field for the next season, and stage calculation
     before / during / after the season.

FIXES (Story 12):
  - [Harvest with yield] Seasons are now completed through
    POST .../crops/{season_id}/harvest (actual date + final yield) instead of
    PATCH; PATCH to "completed" is tested as a 409. Default season dates are
    relative to today, because a harvest date can't be in the future.
  - [Corn mid-season at day 60] Stage-progression boundaries updated for the
    140-day corn reference season (Mid-Season starts on day 60).
  - [History of completed seasons] History now defaults to completed seasons
    only, so state checks here use `?status=all`.

FIXES (Story 5, Sub-Issue 5.3 - RBAC Guard Dependencies & Audit Logging Middleware):
  - These endpoints now require a logged-in user, so this module's `client`
    is the admin-authenticated admin_client from conftest.
"""
import concurrent.futures
from datetime import date, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import CropSeason, Field
from app.services.crop_phenology import compute_growth_stage


@pytest.fixture
def client(admin_client):
    """Story 5.3: endpoints need a logged-in user; act as an admin."""
    return admin_client

BASE = "/api/v1/fields/field-A/crops"

# A season that has just finished: harvest dates up to today are valid.
TODAY = date.today()
PLANTED = TODAY - timedelta(days=150)
EXPECTED_HARVEST = TODAY - timedelta(days=1)


@pytest.fixture
def fields(db_session):
    db_session.add_all([
        Field(field_id="field-A", name="North Block", area_hectares=5.0),
        Field(field_id="field-B", name="South Block", area_hectares=3.0),
    ])
    db_session.commit()


def body(**overrides):
    b = {
        "crop_type": "corn",
        "planting_date": PLANTED.isoformat(),
        "expected_harvest_date": EXPECTED_HARVEST.isoformat(),
        "status": "active",
    }
    b.update(overrides)
    return b


def create(client, base=BASE, **overrides):
    resp = client.post(base, json=body(**overrides))
    assert resp.status_code == 201, resp.text
    return resp.json()


def set_status(client, season_id, new_status, base=BASE):
    return client.patch(f"{base}/{season_id}", json={"status": new_status})


def harvest(client, season_id, base=BASE, actual=EXPECTED_HARVEST, yield_t_ha=9.8):
    return client.post(
        f"{base}/{season_id}/harvest",
        json={"actual_harvest_date": actual.isoformat(), "final_yield_t_per_ha": yield_t_ha},
    )


def create_with_status(client, status):
    """Seasons can only be created planned/active; reach the others via the API."""
    if status in ("planned", "active"):
        return create(client, status=status)
    season = create(client, status="active" if status == "completed" else "planned")
    resp = harvest(client, season["id"]) if status == "completed" else set_status(client, season["id"], "cancelled")
    assert resp.status_code == 200, resp.text
    return resp.json()


# ============================================================================
# 1. Invalid date sequences
# ============================================================================

@pytest.mark.parametrize("planting, harvest", [
    ("2026-09-28", "2026-05-01"),   # harvest months before planting
    ("2026-05-01", "2026-04-30"),   # harvest one day before planting
    ("2026-05-01", "2026-05-01"),   # harvest on the planting day
])
def test_api_rejects_harvest_not_after_planting(client, fields, planting, harvest):
    resp = client.post(BASE, json=body(planting_date=planting, expected_harvest_date=harvest))
    assert resp.status_code == 422
    assert "expected_harvest_date must be after planting_date" in resp.text


def test_api_accepts_one_day_season(client, fields):
    resp = client.post(BASE, json=body(planting_date="2026-05-01", expected_harvest_date="2026-05-02"))
    assert resp.status_code == 201


@pytest.mark.parametrize("override", [
    {"planting_date": "2026-02-30"},          # not a real calendar date
    {"planting_date": "05/01/2026"},          # wrong format
    {"expected_harvest_date": ""},            # empty
    {"planting_date": None},                  # null
])
def test_api_rejects_malformed_dates(client, fields, override):
    assert client.post(BASE, json=body(**override)).status_code == 422


@pytest.mark.parametrize("missing", ["planting_date", "expected_harvest_date"])
def test_api_rejects_missing_dates(client, fields, missing):
    b = body()
    del b[missing]
    assert client.post(BASE, json=b).status_code == 422


def test_rejected_dates_store_nothing(client, fields):
    client.post(BASE, json=body(planting_date="2026-05-01", expected_harvest_date="2026-04-01"))
    assert client.get(f"{BASE}/history?status=all").json() == []


def test_database_check_rejects_bad_dates_even_without_api(db_session, fields):
    db_session.add(CropSeason(
        field_id="field-A", crop_type="corn", status="planned",
        planting_date=date(2026, 9, 1), expected_harvest_date=date(2026, 5, 1),
    ))
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_stage_calculator_rejects_bad_dates():
    with pytest.raises(ValueError, match="expected_harvest_date must be after planting_date"):
        compute_growth_stage("corn", date(2026, 9, 1), date(2026, 5, 1), date(2026, 6, 1))


# ============================================================================
# 2. Conflict on overlapping active seasons
# ============================================================================

def test_second_active_season_returns_409_and_keeps_the_first(client, fields):
    first = create(client)
    resp = client.post(BASE, json=body(crop_type="wheat", planting_date="2026-06-01",
                                       expected_harvest_date="2026-10-15"))
    assert resp.status_code == 409
    assert "already has an active crop season" in resp.json()["detail"]

    assert client.get(f"{BASE}/current").json()["id"] == first["id"]
    assert len(client.get(f"{BASE}/history?status=all").json()) == 1


def test_activating_planned_season_while_one_is_active_returns_409(client, fields):
    create(client)
    planned = create(client, crop_type="wheat", planting_date="2026-10-01",
                     expected_harvest_date="2027-07-01", status="planned")

    resp = set_status(client, planned["id"], "active")
    assert resp.status_code == 409
    assert client.get(f"{BASE}/history?status=all").json()[0]["status"] == "planned"


def test_active_seasons_on_different_fields_do_not_conflict(client, fields):
    create(client)
    create(client, base="/api/v1/fields/field-B/crops")
    assert client.get("/api/v1/fields/field-B/crops/current").status_code == 200


def test_concurrent_activations_allow_exactly_one(client, fields):
    def post(i):
        return client.post(BASE, json=body(planting_date=(PLANTED + timedelta(days=i)).isoformat())).status_code

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        codes = list(pool.map(post, range(10)))

    assert codes.count(201) == 1
    assert codes.count(409) == 9
    active = [s for s in client.get(f"{BASE}/history?status=all").json() if s["status"] == "active"]
    assert len(active) == 1


# ============================================================================
# 3. Harvest completion transitions
# ============================================================================

def test_harvest_marks_season_completed_and_records_yield(client, fields):
    season = create(client)
    resp = harvest(client, season["id"], actual=TODAY - timedelta(days=3), yield_t_ha=10.4)

    assert resp.status_code == 200
    body_ = resp.json()
    assert body_["status"] == "completed"
    assert body_["actual_harvest_date"] == (TODAY - timedelta(days=3)).isoformat()
    assert body_["final_yield_t_per_ha"] == 10.4
    assert client.get(f"{BASE}/current").status_code == 404   # no active season now

    stored = client.get(f"{BASE}/history?status=all").json()[0]
    assert (stored["status"], stored["final_yield_t_per_ha"]) == ("completed", 10.4)


def test_harvest_on_planned_season_returns_409(client, fields):
    season = create(client, status="planned")   # never active -> nothing to harvest
    assert harvest(client, season["id"]).status_code == 409


@pytest.mark.parametrize("status", ["completed", "cancelled"])
def test_harvest_on_finished_season_returns_409(client, fields, status):
    season = create_with_status(client, status)
    resp = harvest(client, season["id"], yield_t_ha=1.0)
    assert resp.status_code == 409
    assert client.get(f"{BASE}/history?status=all").json()[0]["status"] == status


@pytest.mark.parametrize("actual", [PLANTED, PLANTED - timedelta(days=10)])
def test_harvest_on_or_before_planting_returns_422(client, fields, actual):
    season = create(client)
    resp = harvest(client, season["id"], actual=actual)
    assert resp.status_code == 422
    assert client.get(f"{BASE}/current").json()["status"] == "active"   # unchanged


def test_harvest_in_future_returns_422(client, fields):
    season = create(client)
    assert harvest(client, season["id"], actual=TODAY + timedelta(days=1)).status_code == 422


@pytest.mark.parametrize("yield_t_ha", [-0.1, 200.1])
def test_harvest_with_impossible_yield_returns_422(client, fields, yield_t_ha):
    season = create(client)
    assert harvest(client, season["id"], yield_t_ha=yield_t_ha).status_code == 422


def test_harvest_with_zero_yield_is_allowed(client, fields):
    season = create(client)   # e.g. crop failure
    assert harvest(client, season["id"], yield_t_ha=0).json()["final_yield_t_per_ha"] == 0


@pytest.mark.parametrize("missing", ["actual_harvest_date", "final_yield_t_per_ha"])
def test_harvest_missing_field_returns_422(client, fields, missing):
    season = create(client)
    payload = {"actual_harvest_date": TODAY.isoformat(), "final_yield_t_per_ha": 9.8}
    del payload[missing]
    assert client.post(f"{BASE}/{season['id']}/harvest", json=payload).status_code == 422


def test_harvest_may_differ_from_expected_date(client, fields):
    season = create(client)   # expected harvest was yesterday; harvested today
    resp = harvest(client, season["id"], actual=TODAY)
    assert resp.json()["actual_harvest_date"] == TODAY.isoformat()
    assert resp.json()["expected_harvest_date"] == EXPECTED_HARVEST.isoformat()


def test_patch_to_completed_returns_409_pointing_to_harvest(client, fields):
    season = create(client)
    resp = set_status(client, season["id"], "completed")
    assert resp.status_code == 409
    assert "/harvest" in resp.json()["detail"]


def test_completion_frees_field_for_next_season(client, fields):
    first = create(client)
    harvest(client, first["id"])

    nxt = create(client, crop_type="wheat", planting_date="2026-10-01", expected_harvest_date="2027-07-01")
    assert client.get(f"{BASE}/current").json()["id"] == nxt["id"]


def test_planned_season_can_be_activated_after_previous_completes(client, fields):
    first = create(client)
    planned = create(client, crop_type="soybean", planting_date="2027-05-01",
                     expected_harvest_date="2027-09-15", status="planned")
    harvest(client, first["id"])

    assert set_status(client, planned["id"], "active").status_code == 200
    assert client.get(f"{BASE}/current").json()["crop_type"] == "soybean"


def test_full_lifecycle_planned_active_completed(client, fields):
    season = create(client, status="planned")
    assert set_status(client, season["id"], "active").json()["status"] == "active"
    assert harvest(client, season["id"]).json()["status"] == "completed"


@pytest.mark.parametrize("start, target", [
    ("planned", "active"),
    ("planned", "cancelled"),
    ("active", "cancelled"),
])
def test_allowed_transitions(client, fields, start, target):
    season = create_with_status(client, start)
    assert set_status(client, season["id"], target).status_code == 200


@pytest.mark.parametrize("start, target", [
    ("planned", "completed"),     # can't harvest a crop that was never active
    ("planned", "planned"),
    ("active", "planned"),
    ("active", "active"),
    ("active", "completed"),      # must go through /harvest to record yield
    ("completed", "active"),      # a harvested season can't be reopened
    ("completed", "planned"),
    ("completed", "cancelled"),
    ("cancelled", "active"),
    ("cancelled", "completed"),
])
def test_disallowed_transitions_return_409(client, fields, start, target):
    season = create_with_status(client, start)
    resp = set_status(client, season["id"], target)
    assert resp.status_code == 409
    assert client.get(f"{BASE}/history?status=all").json()[0]["status"] == start   # unchanged


@pytest.mark.parametrize("action", [
    lambda c, sid, base: set_status(c, sid, "cancelled", base=base),
    lambda c, sid, base: harvest(c, sid, base=base),
])
def test_unknown_season_returns_404(client, fields, action):
    assert action(client, 9999, BASE).status_code == 404


@pytest.mark.parametrize("action", [
    lambda c, sid, base: set_status(c, sid, "cancelled", base=base),
    lambda c, sid, base: harvest(c, sid, base=base),
])
def test_season_of_another_field_returns_404(client, fields, action):
    other = create(client, base="/api/v1/fields/field-B/crops")
    assert action(client, other["id"], BASE).status_code == 404


def test_transition_with_invalid_status_returns_422(client, fields):
    season = create(client)
    assert set_status(client, season["id"], "harvested").status_code == 422


# --- Stage calculation across the season's lifecycle -------------------------

@pytest.mark.parametrize("day, stage, kc", [
    (-1, "pre_planting", None),
    (0, "initial", 0.30),
    (24, "initial", 0.30),
    (25, "development", 0.30),     # boundary: development starts
    (59, "development", 1.174),    # last development day, just below Kc_mid
    (60, "mid_season", 1.20),      # boundary: Mid-Season starts at day 60
    (109, "mid_season", 1.20),
    (110, "late_season", 1.20),    # boundary: late season starts
    (140, "late_season", 0.60),    # expected harvest day
    (141, "post_harvest", None),
])
def test_stage_progression_through_corn_season(day, stage, kc):
    planted = date(2026, 5, 1)
    result = compute_growth_stage("corn", planted, planted + timedelta(days=140), planted + timedelta(days=day))
    assert result.stage == stage
    assert result.kc == (pytest.approx(kc, abs=1e-3) if kc is not None else None)
