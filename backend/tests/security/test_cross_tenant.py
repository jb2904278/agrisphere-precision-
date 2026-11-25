"""
ADDED (Story 5, Sub-Issue 5.4 - Security Test Suite): cross-role 403 and
cross-tenant rejection.
  - Route inventory: every /api/v1 route in the OpenAPI schema, except the
    deliberately public ones (PUBLIC, each with a reason), answers 401
    without a token. A new endpoint someone forgets to guard fails here.
  - Buyers can't reach any data endpoint outside BUYER_ALLOWED (no 2xx, no 500).
  - Farmer Bob gets 403 on every field-scoped and device-scoped route of
    Alice's field, and the response never contains her data.
  - Ids smuggled in the request body (weather forecast field_id, a field
    moved onto someone else's farm) are checked too.
  - Agronomists: an unassigned one can't read, an assigned one can read but
    not write, and a revoked assignment stops access on the next request.
  - Role x action matrix: the expected status for every role on read,
    write, delete, admin and agronomist-only actions (the RBAC spec).
  - Non-admins can't change roles, including their own.

FIXES (Story 5, Sub-Issue 5.5 - Password Complexity Policy & Buyer Market Data):
  - Buyers now have exactly the routes in BUYER_ALLOWED (the anonymized
    market summary, and changing their own password); every other route
    still gives them no 2xx.
  - The role matrix gains a "market" column (buyer and admin only).
"""
import re
import uuid
from datetime import datetime, timezone

import pytest

from app.main import app
from app.models import AgronomistClientAssignment, Farm, Field

pytestmark = pytest.mark.security

SEASON = {"crop_type": "corn", "planting_date": "2026-06-01",
          "expected_harvest_date": "2026-10-19", "status": "active"}

# Routes that are meant to work without a user/device token, and why.
PUBLIC = {
    ("POST", "/api/v1/auth/login"),    # this is how you get a token
    ("POST", "/api/v1/auth/refresh"),  # authenticated by the refresh token in the body
}


def _fill(path: str, field_id: str = "A1") -> str:
    path = path.replace("{field_id}", field_id).replace("{user_id}", str(uuid.uuid4()))
    path = path.replace("{device_id}", "probe-A1")
    return re.sub(r"\{[^}]+\}", "1", path)


def _api_routes():
    for path, operations in app.openapi()["paths"].items():
        if path.startswith("/api/v1"):
            for method in operations:
                yield method.upper(), path


def _protected_routes():
    return sorted(r for r in _api_routes() if r not in PUBLIC)


# --- route inventory ---------------------------------------------------------------------

def test_inventory_finds_the_routes():
    """Guards the guard: if route discovery breaks, the next test would pass vacuously."""
    routes = _protected_routes()
    assert len(routes) >= 30
    assert ("DELETE", "/api/v1/fields/{field_id}") in routes
    assert ("PUT", "/api/v1/admin/users/{user_id}/roles") in routes


def test_public_allowlist_only_lists_real_routes():
    assert PUBLIC <= set(_api_routes())


@pytest.mark.parametrize("method,path", _protected_routes())
def test_every_route_requires_a_token(client, tenants, method, path):
    res = client.request(method, _fill(path))
    assert res.status_code == 401, f"{method} {path} answered {res.status_code} without a token"


# What a buyer is allowed to reach (Story 5: "Buyer accesses anonymized regional market data").
BUYER_ALLOWED = {
    ("GET", "/api/v1/market/regional-summary"),
    ("PUT", "/api/v1/auth/password"),       # their own account only
}


def test_buyer_allowlist_only_lists_real_routes():
    assert BUYER_ALLOWED <= set(_api_routes())


@pytest.mark.parametrize("method,path", [r for r in _protected_routes() if r not in BUYER_ALLOWED])
def test_buyer_reaches_no_data_endpoint(client, tenants, as_, make_device, method, path):
    make_device("probe-A1", "A1", "probe-secret")
    res = client.request(method, _fill(path), headers=as_("bea"))
    assert res.status_code < 500, res.text
    assert not 200 <= res.status_code < 300, f"buyer got {res.status_code} from {method} {path}"
    assert "Alice North Quarter" not in res.text


# --- farmer B against farmer A's field ------------------------------------------------------

FIELD_SCOPED = [
    ("GET", "/api/v1/fields/{field_id}", None),
    ("DELETE", "/api/v1/fields/{field_id}", None),
    ("GET", "/api/v1/fields/{field_id}/historical-analysis", None),
    ("POST", "/api/v1/fields/{field_id}/crops", SEASON),
    ("GET", "/api/v1/fields/{field_id}/crops/current", None),
    ("GET", "/api/v1/fields/{field_id}/crops/history", None),
    ("PATCH", "/api/v1/fields/{field_id}/crops/1", {"status": "cancelled"}),
    ("POST", "/api/v1/fields/{field_id}/crops/1/harvest", {}),
    ("GET", "/api/v1/fields/{field_id}/recommendations/latest", None),
    ("POST", "/api/v1/fields/{field_id}/recommendations/generate", None),
    ("GET", "/api/v1/fields/{field_id}/sensor-health", None),
    ("POST", "/api/v1/fields/{field_id}/yield/predict", {}),
    ("GET", "/api/v1/fields/{field_id}/yield/latest", None),
    ("POST", "/api/v1/fields/{field_id}/yield/what-if", {}),
    ("GET", "/api/v1/fields/{field_id}/inspections", None),
    ("POST", "/api/v1/fields/{field_id}/inspections", {"observations": "aphids"}),
    ("GET", "/api/v1/fields/{field_id}/audit/seasonal", None),
    ("GET", "/api/v1/fields/{field_id}/audit/seasonal/pdf", None),
    ("GET", "/api/v1/fields/{field_id}/audit/seasonal/csv", None),
]
WRITES = {("DELETE", "/api/v1/fields/{field_id}"), ("POST", "/api/v1/fields/{field_id}/crops"),
          ("PATCH", "/api/v1/fields/{field_id}/crops/1"), ("POST", "/api/v1/fields/{field_id}/crops/1/harvest"),
          ("POST", "/api/v1/fields/{field_id}/recommendations/generate"),
          ("POST", "/api/v1/fields/{field_id}/yield/predict"),
          ("POST", "/api/v1/fields/{field_id}/inspections")}
DEVICE_SCOPED = [
    ("GET", "/api/v1/devices/probe-A1/health"),
    ("GET", "/api/v1/devices/probe-A1/anomalies"),
    ("POST", "/api/v1/devices/probe-A1/quarantine"),
    ("POST", "/api/v1/devices/probe-A1/unquarantine"),
]


def _call(client, method, path, body, headers, field_id="A1"):
    kwargs = {"headers": headers}
    if body is not None:
        kwargs["json"] = body
    return client.request(method, _fill(path, field_id), **kwargs)


def test_field_scoped_list_covers_every_field_route():
    """Adding a /fields/{field_id}/... route without a tenant test fails here."""
    listed = {re.sub(r"/crops/1", "/crops/{season_id}", p) for _, p, _ in FIELD_SCOPED}
    discovered = {p for _, p in _api_routes()
                  if p.startswith("/api/v1/fields/{field_id}") and "/telemetry/" not in p}
    assert discovered <= listed, f"untested field routes: {sorted(discovered - listed)}"


@pytest.mark.parametrize("method,path,body", FIELD_SCOPED)
def test_farmer_cannot_touch_another_farmers_field(client, tenants, as_, method, path, body):
    res = _call(client, method, path, body, as_("bob"))
    assert res.status_code == 403, f"{method} {path}: {res.status_code} {res.text}"
    assert "Alice North Quarter" not in res.text


@pytest.mark.parametrize("method,path,body", FIELD_SCOPED)
def test_farmer_cannot_touch_a_field_with_no_farm(client, tenants, as_, method, path, body):
    res = _call(client, method, path, body, as_("alice"), field_id="ORPHAN")
    assert res.status_code == 403, f"{method} {path}: {res.status_code} {res.text}"


@pytest.mark.parametrize("method,url", DEVICE_SCOPED)
def test_farmer_cannot_touch_another_farmers_device(client, tenants, as_, make_device, method, url):
    make_device("probe-A1", "A1", "probe-secret")
    assert client.request(method, url, headers=as_("bob")).status_code == 403


def test_other_farmers_field_is_not_listed(client, tenants, as_):
    res = client.get("/api/v1/fields", headers=as_("bob"))
    assert res.status_code == 200
    assert [f["field_id"] for f in res.json()] == ["B1"]
    assert "Alice North Quarter" not in res.text


def test_probe_token_of_one_field_cannot_read_another_fields_telemetry(client, tenants, make_device):
    make_device("probe-B1", "B1", "bob-probe-secret")
    res = client.get("/api/v1/fields/A1/telemetry/latest", headers={"Authorization": "Bearer bob-probe-secret"})
    assert res.status_code == 403


# --- ids smuggled in the body ---------------------------------------------------------------

@pytest.mark.parametrize("field_id", ["A1", "ORPHAN"])
def test_weather_forecast_body_field_id_is_checked(client, tenants, as_, field_id):
    body = {"field_id": field_id, "forecast_date": "2026-07-01T00:00:00Z", "et0_mm": 4.2}
    assert client.post("/api/v1/weather/forecast", json=body, headers=as_("bob")).status_code == 403


def test_farmer_cannot_move_own_field_onto_another_farm(client, tenants, as_):
    body = {"field_id": "A1", "name": "Moved", "area_hectares": 1, "farm_id": tenants["farm_b"]}
    assert client.post("/api/v1/fields", json=body, headers=as_("alice")).status_code == 403
    assert client.get("/api/v1/fields/A1", headers=as_("bob")).status_code == 403   # still Alice's


def test_farmer_cannot_create_a_field_on_another_farm(client, tenants, as_):
    body = {"field_id": "B9", "name": "Sneaky", "area_hectares": 1, "farm_id": tenants["farm_b"]}
    assert client.post("/api/v1/fields", json=body, headers=as_("alice")).status_code == 403


# --- agronomists ---------------------------------------------------------------------------

READS = [(m, p, b) for m, p, b in FIELD_SCOPED if (m, p) not in WRITES]
WRITE_CALLS = [(m, p, b) for m, p, b in FIELD_SCOPED
               if (m, p) in WRITES and not p.endswith("/inspections")]   # inspections are agronomist writes


@pytest.mark.parametrize("method,path,body", READS)
def test_unassigned_agronomist_cannot_read(client, tenants, as_, method, path, body):
    assert _call(client, method, path, body, as_("omar")).status_code == 403


@pytest.mark.parametrize("method,path,body", READS)
def test_assigned_agronomist_can_read(client, tenants, as_, method, path, body):
    assert _call(client, method, path, body, as_("dana")).status_code not in (401, 403)


@pytest.mark.parametrize("method,path,body", WRITE_CALLS)
def test_assigned_agronomist_cannot_write_farm_data(client, tenants, as_, method, path, body):
    assert _call(client, method, path, body, as_("dana")).status_code == 403


def test_revoked_assignment_stops_access_on_the_next_request(client, tenants, as_, db_session):
    headers = as_("dana")
    assert client.get("/api/v1/fields/A1", headers=headers).status_code == 200
    row = db_session.query(AgronomistClientAssignment).filter_by(agronomist_user_id=tenants["dana"].id).one()
    row.revoked_at = datetime.now(timezone.utc)
    db_session.commit()
    assert client.get("/api/v1/fields/A1", headers=headers).status_code == 403
    assert client.get("/api/v1/fields", headers=headers).json() == []


# --- role x action matrix ---------------------------------------------------------------------

ACTIONS = {
    "list_fields": ("GET", "/api/v1/fields", None),
    "read_field": ("GET", "/api/v1/fields/A1", None),
    "write_field": ("POST", "/api/v1/fields/A1/crops", SEASON),
    "delete_field": ("DELETE", "/api/v1/fields/A1", None),
    "list_users": ("GET", "/api/v1/admin/users", None),
    "portfolio": ("GET", "/api/v1/agronomist/portfolio", None),
    "benchmark": ("GET", "/api/v1/anomalies/benchmark", None),
    "market": ("GET", "/api/v1/market/regional-summary", None),
}
MATRIX = {
    #          list  read  write delete users portfolio benchmark market
    "alice": (200,  200,  201,  204,   403,  403,      403,      403),
    "dana":  (200,  200,  403,  403,   403,  200,      403,      403),
    "omar":  (200,  403,  403,  403,   403,  200,      403,      403),
    "bea":   (403,  403,  403,  403,   403,  403,      403,      200),
    "ada":   (200,  200,  201,  204,   200,  403,      200,      200),
}
CASES = [(who, action, expected)
         for who, row in MATRIX.items()
         for action, expected in zip(ACTIONS, row)]


@pytest.mark.parametrize("who,action,expected", CASES)
def test_role_action_matrix(client, tenants, as_, who, action, expected):
    method, url, body = ACTIONS[action]
    res = _call(client, method, url, body, as_(who))
    assert res.status_code == expected, f"{who} {action}: {res.status_code} {res.text}"


def test_extra_roles_add_permissions_but_buyer_role_never_removes_them(client, tenants, as_, make_user, bearer, db_session):
    both = make_user("carl", "farmer", "buyer")
    farm = Farm(name="Carl's", owner_user_id=both.id)
    db_session.add(farm)
    db_session.flush()
    db_session.add(Field(field_id="C1", name="Carl field", farm_id=farm.id))
    db_session.commit()
    assert client.get("/api/v1/fields/C1", headers=bearer(both)).status_code == 200
    assert client.get("/api/v1/fields/A1", headers=bearer(both)).status_code == 403


# --- role management --------------------------------------------------------------------------

@pytest.mark.parametrize("who", ["alice", "dana", "omar", "bea"])
def test_non_admin_cannot_grant_themselves_admin(client, tenants, as_, who):
    res = client.put(f"/api/v1/admin/users/{tenants[who].id}/roles", json={"roles": ["admin"]}, headers=as_(who))
    assert res.status_code == 403
    assert client.get("/api/v1/admin/users", headers=as_(who)).status_code == 403
