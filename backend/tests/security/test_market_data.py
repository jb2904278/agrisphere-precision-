"""
ADDED (Story 5, Sub-Issue 5.5 - Password Complexity Policy & Buyer Market Data):
GET /api/v1/market/regional-summary (Story 5: "Buyer accesses anonymized
regional market data").
  Market world: Ontario has 3 farmers growing corn (one with two farms)
  plus one farmer growing soybean; Quebec has one farmer with two farms.
  - Buyer and admin get 200; farmer / agronomist 403; no token 401.
  - Numbers: farm / field counts, area, area-weighted yield of each field's
    *latest* forecast, p50 tonnage, harvest window.
  - Anonymity: groups with fewer than 3 distinct farmers are suppressed
    (one farmer with several farms still counts once); no field ids, field
    or farm names, owner ids or emails appear anywhere in the response.
  - Inactive fields and fields without a farm aren't counted.
  - crop_type / region filters.
"""
from datetime import date, datetime, timedelta, timezone

import pytest

from app.models import CropYieldForecast, Farm, Field

pytestmark = pytest.mark.security

URL = "/api/v1/market/regional-summary"
T0 = datetime(2026, 7, 1, tzinfo=timezone.utc)


def forecast(field_id, crop, y, tonnage, when=T0, start=date(2026, 9, 20), end=date(2026, 10, 10)):
    return CropYieldForecast(
        field_id=field_id, forecast_date=when, crop_type=crop,
        predicted_yield_t_per_ha=y, yield_p10_t_per_ha=y * 0.8, yield_p50_t_per_ha=y,
        yield_p90_t_per_ha=y * 1.2, total_tonnage_p10=tonnage * 0.8, total_tonnage_p50=tonnage,
        total_tonnage_p90=tonnage * 1.2, harvest_window_start_date=start, harvest_window_end_date=end,
        estimated_maturity_date=end, accumulated_gdd=1200, target_maturity_gdd=1500, drought_stress_index=0.1,
    )


@pytest.fixture
def market(db_session, make_user):
    f = {n: make_user(n, "farmer") for n in ("ann", "ben", "cat", "dan", "eve")}
    farms = {
        "ann1": Farm(name="Ann Secret Acres", owner_user_id=f["ann"].id, location="  ontario "),
        "ann2": Farm(name="Ann Back Forty", owner_user_id=f["ann"].id, location="Ontario"),
        "ben": Farm(name="Ben Hollow", owner_user_id=f["ben"].id, location="ONTARIO"),
        "cat": Farm(name="Cat Meadow", owner_user_id=f["cat"].id, location="Ontario"),
        "dan": Farm(name="Dan Soy Plot", owner_user_id=f["dan"].id, location="Ontario"),
        "eve1": Farm(name="Eve North", owner_user_id=f["eve"].id, location="Quebec"),
        "eve2": Farm(name="Eve South", owner_user_id=f["eve"].id, location="Quebec"),
    }
    db_session.add_all(farms.values())
    db_session.flush()
    fields = [
        Field(field_id="ANN-1", name="Ann North", farm_id=farms["ann1"].id, crop_type="corn", area_hectares=10),
        Field(field_id="ANN-2", name="Ann South", farm_id=farms["ann2"].id, crop_type="corn", area_hectares=10),
        Field(field_id="BEN-1", name="Ben Field", farm_id=farms["ben"].id, crop_type="corn", area_hectares=20),
        Field(field_id="CAT-1", name="Cat Field", farm_id=farms["cat"].id, crop_type="Corn", area_hectares=40),
        Field(field_id="CAT-OLD", name="Cat Retired", farm_id=farms["cat"].id, crop_type="corn",
              area_hectares=500, is_active=False),
        Field(field_id="DAN-1", name="Dan Soy", farm_id=farms["dan"].id, crop_type="soybean", area_hectares=15),
        Field(field_id="EVE-1", name="Eve A", farm_id=farms["eve1"].id, crop_type="wheat", area_hectares=30),
        Field(field_id="EVE-2", name="Eve B", farm_id=farms["eve2"].id, crop_type="wheat", area_hectares=30),
        Field(field_id="LOOSE", name="No farm", crop_type="corn", area_hectares=999),
    ]
    db_session.add_all(fields)
    db_session.flush()
    db_session.add_all([
        forecast("ANN-1", "corn", 8.0, 80.0, start=date(2026, 9, 15)),
        forecast("ANN-1", "corn", 2.0, 20.0, when=T0 - timedelta(days=30)),   # older: ignored
        forecast("BEN-1", "corn", 10.0, 200.0, end=date(2026, 10, 25)),
        forecast("CAT-1", "corn", 11.0, 440.0),
        forecast("CAT-OLD", "corn", 99.0, 9999.0),                              # inactive field
        forecast("DAN-1", "soybean", 3.0, 45.0),
    ])
    db_session.commit()
    return f


@pytest.fixture
def buyer(make_user, bearer):
    return bearer(make_user("bea", "buyer"))


def get(client, headers, **params):
    res = client.get(URL, headers=headers, params=params)
    assert res.status_code == 200, res.text
    return res.json()


# --- access -----------------------------------------------------------------------------------

def test_buyer_and_admin_can_read_market_data(client, market, buyer, make_user, bearer):
    assert client.get(URL, headers=buyer).status_code == 200
    assert client.get(URL, headers=bearer(make_user("ada", "admin"))).status_code == 200


@pytest.mark.parametrize("role", ["farmer", "agronomist"])
def test_other_roles_get_403(client, market, make_user, bearer, role):
    res = client.get(URL, headers=bearer(make_user("someone", role)))
    assert res.status_code == 403
    assert res.json()["detail"] == "Market data is available to buyers and admins only"


def test_no_token_is_401(client, market):
    assert client.get(URL).status_code == 401


# --- numbers ------------------------------------------------------------------------------------

def test_ontario_corn_is_aggregated(client, market, buyer):
    body = get(client, buyer)
    assert body["min_farmers_per_group"] == 3
    [row] = [r for r in body["regions"] if r["region"] == "Ontario" and r["crop_type"] == "corn"]
    assert row["farm_count"] == 4                 # ann x2, ben, cat
    assert row["field_count"] == 4                # inactive CAT-OLD not counted
    assert row["total_area_ha"] == 80.0           # 10 + 10 + 20 + 40
    assert row["forecast_field_count"] == 3       # ANN-2 has no forecast
    # area-weighted latest yields: (8*10 + 10*20 + 11*40) / 70
    assert row["avg_predicted_yield_t_per_ha"] == round((80 + 200 + 440) / 70, 2)
    assert row["expected_tonnage_p50"] == 720.0
    assert row["harvest_window_start"] == "2026-09-15"
    assert row["harvest_window_end"] == "2026-10-25"


def test_region_names_are_normalised(client, market, buyer):
    regions = {r["region"] for r in get(client, buyer)["regions"]}
    assert regions == {"Ontario"}


# --- anonymity ------------------------------------------------------------------------------------

def test_small_groups_are_suppressed(client, market, buyer):
    body = get(client, buyer)
    keys = {(r["region"], r["crop_type"]) for r in body["regions"]}
    assert ("Ontario", "soybean") not in keys    # one farmer
    assert ("Quebec", "wheat") not in keys       # one farmer with two farms
    assert body["suppressed_groups"] == 2


def test_nothing_identifying_is_returned(client, market, buyer):
    text = client.get(URL, headers=buyer).text
    for secret in ("ANN-1", "BEN-1", "CAT-1", "Ann North", "Ann Secret Acres", "Ben Hollow", "LOOSE",
                   "@test.example", str(market["ann"].id), "farm_id", "field_id", "owner"):
        assert secret not in text, secret


def test_fields_without_a_farm_are_not_counted(client, market, buyer):
    rows = get(client, buyer)["regions"]
    assert all(r["total_area_ha"] < 999 for r in rows)
    assert "Unspecified" not in {r["region"] for r in rows}


def test_empty_database_gives_an_empty_summary(client, buyer):
    body = get(client, buyer)
    assert body["regions"] == [] and body["suppressed_groups"] == 0


# --- filters ----------------------------------------------------------------------------------------

def test_crop_filter(client, market, buyer):
    assert [r["crop_type"] for r in get(client, buyer, crop_type="CORN")["regions"]] == ["corn"]
    body = get(client, buyer, crop_type="wheat")
    assert body["regions"] == [] and body["suppressed_groups"] == 1


def test_region_filter(client, market, buyer):
    assert get(client, buyer, region="quebec")["regions"] == []
    assert len(get(client, buyer, region="ontario")["regions"]) == 1


def test_market_reads_are_not_audited(client, market, buyer, db_session):
    from app.models import AuditLog
    client.get(URL, headers=buyer)
    assert db_session.query(AuditLog).count() == 0
