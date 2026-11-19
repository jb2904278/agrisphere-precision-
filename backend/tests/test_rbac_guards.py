"""
ADDED (Story 5, Sub-Issue 5.3 - RBAC Guard Dependencies & Audit Logging Middleware):
Tests for get_current_user, require_roles, the field/device tenant guards,
the admin endpoints and the audit middleware.
  World: farmers Alice (farm A: field A1) and Bob (farm B: field B1),
  agronomist Dana assigned to Alice, buyer Bea, admin Ada, and ORPHAN (a
  field with no farm).
  - 401: no token, expired token, tampered token, deactivated user (Story 5
    testing criterion: protected endpoint without token -> 401).
  - 403: buyer on field management (Story 5 testing criterion), farmer on
    /admin, farmer on another farmer's field, agronomist writing farm data,
    farmer on a farm-less field.
  - Tenant isolation: GET /fields lists only what each user may see;
    owner, assigned agronomist and admin can read; owner and admin write.
  - Roles are read from the database: a role removed by an admin stops
    working immediately even though the JWT still lists it.
  - Story 14 api_tokens still authenticate.
  - Audit log: DELETE /fields/{id} writes an entry with actor id and
    timestamp (Story 5 testing criterion), plus IP, endpoint template,
    method and status; rejected requests (401 / 403) are recorded too;
    GETs aren't; passwords and tokens are redacted; role changes record
    before/after; an audit write failure doesn't break the request.
"""
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.auth import RoleName, hash_token, require_roles
from app.middleware import audit
from app.models import AuditLog, Farm, Field, User, UserRole
from app.services import security
from app.services.security import hash_password

PASSWORD = "Corn-Field#2026-north"


@pytest.fixture
def world(db_session, make_user):
    people = {
        "alice": make_user("alice", "farmer", api_token_hash=hash_token("alice-api-token"),
                           password_hash=hash_password(PASSWORD)),
        "bob": make_user("bob", "farmer"),
        "dana": make_user("dana", "agronomist"),
        "bea": make_user("bea", "buyer"),
        "ada": make_user("ada", "admin"),
    }
    farm_a = Farm(name="Sunny Acres", owner_user_id=people["alice"].id)
    farm_b = Farm(name="Rocky Ridge", owner_user_id=people["bob"].id)
    db_session.add_all([farm_a, farm_b])
    db_session.flush()
    db_session.add_all([
        Field(field_id="A1", name="North", farm_id=farm_a.id),
        Field(field_id="B1", name="Ridge", farm_id=farm_b.id),
        Field(field_id="ORPHAN", name="No farm yet"),
    ])
    from app.models import AgronomistClientAssignment
    db_session.add(AgronomistClientAssignment(agronomist_user_id=people["dana"].id, farmer_user_id=people["alice"].id))
    db_session.commit()
    return {"farm_a": farm_a.id, "farm_b": farm_b.id, **people}


@pytest.fixture
def as_(world, bearer):
    """as_("alice") -> Authorization header for that user."""
    return lambda name: bearer(world[name])


def audit_rows(db_session, **filters):
    db_session.expire_all()
    return db_session.query(AuditLog).filter_by(**filters).order_by(AuditLog.created_at).all()


SEASON = {"crop_type": "corn", "planting_date": "2026-06-01", "expected_harvest_date": "2026-10-19", "status": "active"}


# --- 401: authentication -------------------------------------------------------

@pytest.mark.parametrize("method,url", [
    ("get", "/api/v1/fields"),
    ("get", "/api/v1/fields/A1"),
    ("delete", "/api/v1/fields/A1"),
    ("get", "/api/v1/fields/A1/crops/current"),
    ("get", "/api/v1/fields/A1/recommendations/latest"),
    ("get", "/api/v1/admin/users"),
])
def test_protected_endpoint_without_token_is_401(client, world, method, url):
    res = getattr(client, method)(url)
    assert res.status_code == 401
    assert res.headers["www-authenticate"] == "Bearer"


def test_expired_token_is_401(client, world):
    expired = security.create_access_token(world["alice"], now=datetime.now(timezone.utc) - timedelta(hours=25))
    res = client.get("/api/v1/fields", headers={"Authorization": f"Bearer {expired}"})
    assert res.status_code == 401 and res.json()["detail"] == "Token has expired"


def test_tampered_token_is_401(client, world, as_):
    token = as_("alice")["Authorization"]
    res = client.get("/api/v1/fields", headers={"Authorization": token[:-3] + ("aaa" if token[-3:] != "aaa" else "bbb")})
    assert res.status_code == 401


def test_refresh_token_is_not_accepted_as_access_token(client, world):
    refresh = security.create_refresh_token(world["alice"], uuid.uuid4())
    assert client.get("/api/v1/fields", headers={"Authorization": f"Bearer {refresh}"}).status_code == 401


def test_deactivated_user_with_valid_token_is_401(client, world, as_, db_session):
    headers = as_("alice")
    db_session.get(User, world["alice"].id).is_active = False
    db_session.commit()
    assert client.get("/api/v1/fields", headers=headers).status_code == 401


def test_story14_api_token_still_works(client, world):
    res = client.get("/api/v1/fields", headers={"Authorization": "Bearer alice-api-token"})
    assert res.status_code == 200


def test_login_token_works_end_to_end(client, world):
    token = client.post("/api/v1/auth/login", data={"username": "alice@test.example", "password": PASSWORD}).json()
    res = client.get("/api/v1/fields/A1", headers={"Authorization": f"Bearer {token['access_token']}"})
    assert res.status_code == 200


# --- 403: roles -------------------------------------------------------------------

@pytest.mark.parametrize("method,url,body", [
    ("get", "/api/v1/fields", None),
    ("get", "/api/v1/fields/A1", None),
    ("post", "/api/v1/fields", {"field_id": "X1", "name": "X", "area_hectares": 1}),
    ("delete", "/api/v1/fields/A1", None),
    ("get", "/api/v1/fields/A1/crops/current", None),
    ("post", "/api/v1/fields/A1/crops", SEASON),
    ("get", "/api/v1/fields/A1/recommendations/latest", None),
])
def test_buyer_cannot_use_field_management(client, as_, method, url, body):
    kwargs = {"headers": as_("bea")}
    if body is not None:
        kwargs["json"] = body
    assert getattr(client, method)(url, **kwargs).status_code == 403


@pytest.mark.parametrize("who", ["alice", "dana", "bea"])
def test_non_admin_cannot_call_admin_endpoints(client, world, as_, who):
    assert client.get("/api/v1/admin/users", headers=as_(who)).status_code == 403
    res = client.put(f"/api/v1/admin/users/{world['bob'].id}/roles", json={"roles": ["admin"]}, headers=as_(who))
    assert res.status_code == 403


def test_require_roles_factory_accepts_enum_and_plain_names():
    assert callable(require_roles(RoleName.FARMER, RoleName.AGRONOMIST))
    assert callable(require_roles("buyer"))
    with pytest.raises(ValueError):
        require_roles("superuser")


@pytest.mark.parametrize("who", ["alice", "dana", "bea"])
def test_fleet_wide_tools_are_admin_only(client, as_, who):
    assert client.post("/api/v1/recommendations/batch-run", headers=as_(who)).status_code == 403


# --- tenant isolation ---------------------------------------------------------------

@pytest.mark.parametrize("who,expected", [
    ("alice", ["A1"]),
    ("bob", ["B1"]),
    ("dana", ["A1"]),
    ("ada", ["A1", "B1", "ORPHAN"]),
])
def test_field_list_shows_only_visible_fields(client, as_, who, expected):
    res = client.get("/api/v1/fields", headers=as_(who))
    assert res.status_code == 200
    assert sorted(f["field_id"] for f in res.json()) == expected


@pytest.mark.parametrize("who,field,status", [
    ("alice", "A1", 200), ("dana", "A1", 200), ("ada", "A1", 200),
    ("bob", "A1", 403), ("dana", "B1", 403),
    ("alice", "ORPHAN", 403), ("ada", "ORPHAN", 200),
    ("alice", "NOPE", 404),
])
def test_field_read_access(client, as_, who, field, status):
    assert client.get(f"/api/v1/fields/{field}", headers=as_(who)).status_code == status


@pytest.mark.parametrize("who,status", [("alice", 201), ("ada", 201), ("dana", 403), ("bob", 403)])
def test_field_write_access(client, as_, who, status):
    assert client.post("/api/v1/fields/A1/crops", json=SEASON, headers=as_(who)).status_code == status


def test_agronomist_reads_but_does_not_write_client_data(client, as_):
    assert client.post("/api/v1/fields/A1/crops", json=SEASON, headers=as_("alice")).status_code == 201
    assert client.get("/api/v1/fields/A1/crops/current", headers=as_("dana")).status_code == 200
    assert client.patch("/api/v1/fields/A1/crops/1", json={"status": "cancelled"}, headers=as_("dana")).status_code == 403


def test_farmer_creates_field_on_own_farm_only(client, world, as_):
    body = {"name": "New", "area_hectares": 2.0}
    own = client.post("/api/v1/fields", json={**body, "field_id": "A2", "farm_id": world["farm_a"]}, headers=as_("alice"))
    assert own.status_code == 201 and own.json()["farm_id"] == world["farm_a"]
    other = client.post("/api/v1/fields", json={**body, "field_id": "A3", "farm_id": world["farm_b"]}, headers=as_("alice"))
    assert other.status_code == 403
    no_farm = client.post("/api/v1/fields", json={**body, "field_id": "A4"}, headers=as_("alice"))
    assert no_farm.status_code == 403


def test_farmer_cannot_overwrite_another_farmers_field(client, world, as_):
    res = client.post("/api/v1/fields", json={"field_id": "B1", "name": "Mine now", "area_hectares": 1,
                                              "farm_id": world["farm_a"]}, headers=as_("alice"))
    assert res.status_code == 403


def test_update_without_farm_id_keeps_the_farm(client, world, as_):
    res = client.post("/api/v1/fields", json={"field_id": "A1", "name": "Renamed", "area_hectares": 3},
                      headers=as_("alice"))
    assert res.status_code == 201
    assert res.json()["name"] == "Renamed" and res.json()["farm_id"] == world["farm_a"]


def test_device_routes_follow_the_devices_field(client, as_, make_device):
    make_device("probe-A1", "A1", "probe-secret")
    assert client.post("/api/v1/devices/probe-A1/quarantine", headers=as_("bob")).status_code == 403
    assert client.post("/api/v1/devices/probe-A1/quarantine", headers=as_("dana")).status_code == 403
    assert client.get("/api/v1/devices/probe-A1/health", headers=as_("bob")).status_code == 403
    assert client.get("/api/v1/devices/probe-A1/health", headers=as_("dana")).status_code not in (401, 403)
    assert client.get("/api/v1/devices/unknown-probe/health", headers=as_("alice")).status_code == 404


# --- roles come from the database ------------------------------------------------------

def test_removed_role_stops_working_immediately(client, world, as_):
    alice_headers = as_("alice")                      # JWT still says "farmer"
    res = client.put(f"/api/v1/admin/users/{world['alice'].id}/roles", json={"roles": ["buyer"]}, headers=as_("ada"))
    assert res.status_code == 200 and res.json()["roles"] == ["buyer"]
    assert client.get("/api/v1/fields/A1", headers=alice_headers).status_code == 403


# --- admin endpoints -------------------------------------------------------------------

def test_admin_lists_users_with_roles(client, as_):
    res = client.get("/api/v1/admin/users", headers=as_("ada"))
    assert res.status_code == 200
    roles = {u["email"]: u["roles"] for u in res.json()}
    assert roles["dana@test.example"] == ["agronomist"] and roles["ada@test.example"] == ["admin"]


def test_role_change_records_who_assigned_it(client, world, as_, db_session):
    res = client.put(f"/api/v1/admin/users/{world['bob'].id}/roles",
                     json={"roles": ["farmer", "agronomist"]}, headers=as_("ada"))
    assert res.status_code == 200 and res.json()["roles"] == ["agronomist", "farmer"]
    db_session.expire_all()
    links = db_session.query(UserRole).filter_by(user_id=world["bob"].id).all()
    assert len(links) == 2 and all(link.assigned_by == world["ada"].id for link in links)


def test_admin_cannot_remove_own_admin_role(client, world, as_):
    res = client.put(f"/api/v1/admin/users/{world['ada'].id}/roles", json={"roles": ["farmer"]}, headers=as_("ada"))
    assert res.status_code == 409


@pytest.mark.parametrize("body", [{"roles": []}, {"roles": ["superuser"]}, {"roles": ["farmer", "farmer"]},
                                  {"roles": ["farmer"], "extra": 1}])
def test_invalid_role_update_is_422(client, world, as_, body):
    assert client.put(f"/api/v1/admin/users/{world['bob'].id}/roles", json=body, headers=as_("ada")).status_code == 422


def test_role_change_for_unknown_user_is_404(client, world, as_):
    res = client.put(f"/api/v1/admin/users/{uuid.uuid4()}/roles", json={"roles": ["farmer"]}, headers=as_("ada"))
    assert res.status_code == 404


# --- audit log -------------------------------------------------------------------------

def test_deleting_a_field_is_audited_with_actor_and_timestamp(client, world, as_, db_session):
    res = client.delete("/api/v1/fields/A1", headers=as_("alice"))
    assert res.status_code == 204

    [entry] = audit_rows(db_session, action="field.delete")
    assert entry.actor_user_id == world["alice"].id
    assert entry.created_at is not None
    assert entry.entity_type == "field" and entry.entity_id == "A1"
    assert entry.http_method == "DELETE"
    assert entry.endpoint == "/api/v1/fields/{field_id}"
    assert entry.status_code == 204
    assert entry.ip_address == "testclient"

    db_session.expire_all()
    assert db_session.query(Field).filter_by(field_id="A1").one().is_active is False   # soft delete
    assert "A1" not in [f["field_id"] for f in client.get("/api/v1/fields", headers=as_("alice")).json()]


def test_forbidden_attempt_is_audited(client, world, as_, db_session):
    assert client.delete("/api/v1/fields/A1", headers=as_("bob")).status_code == 403
    [entry] = audit_rows(db_session, action="field.delete")
    assert entry.actor_user_id == world["bob"].id and entry.status_code == 403


def test_unauthenticated_attempt_is_audited_without_actor(client, world, db_session):
    assert client.delete("/api/v1/fields/A1").status_code == 401
    [entry] = audit_rows(db_session, action="field.delete")
    assert entry.actor_user_id is None and entry.status_code == 401


def test_reads_are_not_audited(client, as_, db_session):
    client.get("/api/v1/fields", headers=as_("alice"))
    client.get("/api/v1/fields/A1", headers=as_("alice"))
    assert audit_rows(db_session) == []


def test_payload_is_recorded_and_route_still_gets_the_body(client, world, as_, db_session):
    res = client.post("/api/v1/fields/A1/crops", json=SEASON, headers=as_("alice"))
    assert res.status_code == 201 and res.json()["crop_type"] == "corn"
    [entry] = audit_rows(db_session, endpoint="/api/v1/fields/{field_id}/crops")
    assert entry.action == "POST /api/v1/fields/{field_id}/crops"
    assert entry.details["payload"]["planting_date"] == "2026-06-01"


def test_login_password_and_tokens_are_redacted(client, world, db_session):
    tokens = client.post("/api/v1/auth/login", data={"username": "alice@test.example", "password": PASSWORD}).json()
    client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})

    login_entry = audit_rows(db_session, endpoint="/api/v1/auth/login")[0]
    assert login_entry.details["payload"] == {"username": "alice@test.example", "password": "***"}
    refresh_entry = audit_rows(db_session, endpoint="/api/v1/auth/refresh")[0]
    assert refresh_entry.details["payload"] == {"refresh_token": "***"}
    everything = str([(e.details, e.entity_id) for e in audit_rows(db_session)])
    assert PASSWORD not in everything and tokens["refresh_token"] not in everything


def test_role_change_is_audited_with_before_and_after(client, world, as_, db_session):
    client.put(f"/api/v1/admin/users/{world['bob'].id}/roles", json={"roles": ["buyer"]}, headers=as_("ada"))
    [entry] = audit_rows(db_session, action="user.role_change")
    assert entry.actor_user_id == world["ada"].id
    assert entry.entity_type == "user" and entry.entity_id == str(world["bob"].id)
    assert entry.details["roles_before"] == ["farmer"] and entry.details["roles_after"] == ["buyer"]


def test_large_payload_is_summarised(client, world, as_, db_session):
    body = {**SEASON, "crop_type": "corn" + "x" * 6000}
    client.post("/api/v1/fields/A1/crops", json=body, headers=as_("alice"))
    [entry] = audit_rows(db_session, endpoint="/api/v1/fields/{field_id}/crops")
    assert entry.details["truncated"] is True and entry.details["bytes"] > 6000


def test_audit_failure_does_not_break_the_request(client, world, as_, monkeypatch, db_session):
    def broken_audit_row(**_kw):
        raise RuntimeError("audit database down")
    monkeypatch.setattr(audit.models, "AuditLog", broken_audit_row)   # only the audit write fails
    assert client.delete("/api/v1/fields/A1", headers=as_("alice")).status_code == 204


def test_redact_handles_nested_values():
    data = {"name": "x", "password": "p", "nested": [{"api_token": "t", "keep": 1}], "Refresh_Token": "r"}
    assert audit.redact(data) == {"name": "x", "password": "***", "nested": [{"api_token": "***", "keep": 1}],
                                  "Refresh_Token": "***"}


def test_telemetry_ingest_is_not_audited(client, registered_device, db_session):
    client.post("/api/v1/telemetry/ingest", json={"readings": []},
                headers={"Authorization": "Bearer test-secret-token-abc123"})
    assert audit_rows(db_session, endpoint="/api/v1/telemetry/ingest") == []
