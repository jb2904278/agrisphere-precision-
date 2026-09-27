"""
FIXES (Story 1 audit):
  - [Fix #9] Latest-lookup test now enforces the story's 50ms budget and
    checks all 3 soil depths (was 200ms, field_id only).
  - [Fix #8] New benchmark: 50 concurrent ingest requests, each under 150ms
    (runs on PostgreSQL only; skipped on the SQLite fallback).
  - [Load-test fix] 100-concurrent test now runs 100 workers at once, checks
    every reading was stored, and asserts no pooled connections leaked.
  - [Optional fix] New auth tests: inactive device, expired token, token for a
    different field (ingest + reads), and reads without a token.
  - [Fix #4 / #5 / #6 / strict typing] New tests for batch ingest, duplicate
    packets, string-typed numbers, naive timestamps, history start/end
    filtering and hourly/daily rollups.
"""
import time
import concurrent.futures
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func

from app.database import SessionLocal, engine
from app.models import TelemetryReading

BASE_TS = datetime(2026, 9, 27, 10, 0, tzinfo=timezone.utc)


def valid_payload(device_id="probe-001", field_id="field-A", ts=None):
    return {
        "device_id": device_id,
        "field_id": field_id,
        "timestamp": (ts or datetime.now(timezone.utc)).isoformat(),
        "moisture_10cm": 22.5,
        "moisture_30cm": 30.1,
        "moisture_60cm": 35.7,
        "soil_temperature_c": 24.0,
        "battery_voltage": 3.7,
    }


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def ingest(client, device, payload):
    return client.post("/api/v1/telemetry/ingest", json=payload, headers=auth_headers(device["token"]))


def stored_count() -> int:
    db = SessionLocal()
    try:
        return db.query(func.count()).select_from(TelemetryReading).scalar()
    finally:
        db.close()


# --- Backend Test 1: valid packet -> 202 Accepted ---------------------------
def test_valid_ingest_returns_202(client, registered_device):
    resp = ingest(client, registered_device, valid_payload())
    assert resp.status_code == 202
    assert resp.json() == {"status": "accepted", "received": 1}


# --- Batch ingest: array of packets -> one batch insert ---------------------
def test_batch_ingest_stores_all_readings(client, registered_device):
    batch = [valid_payload(ts=BASE_TS + timedelta(minutes=15 * i)) for i in range(4)]
    resp = ingest(client, registered_device, batch)
    assert resp.status_code == 202
    assert resp.json()["received"] == 4
    assert stored_count() == 4


def test_duplicate_packet_is_ignored(client, registered_device):
    packet = valid_payload(ts=BASE_TS)
    assert ingest(client, registered_device, packet).status_code == 202
    assert ingest(client, registered_device, packet).status_code == 202  # device retry
    assert stored_count() == 1


def test_empty_batch_returns_422(client, registered_device):
    assert ingest(client, registered_device, []).status_code == 422


# --- Security Test: missing/invalid/expired token -> 401 --------------------
def test_missing_token_returns_401(client, registered_device):
    resp = client.post("/api/v1/telemetry/ingest", json=valid_payload())
    assert resp.status_code == 401


def test_invalid_token_returns_401(client, registered_device):
    resp = client.post(
        "/api/v1/telemetry/ingest",
        json=valid_payload(),
        headers=auth_headers("this-is-not-a-real-token"),
    )
    assert resp.status_code == 401


def test_expired_token_returns_401(client, make_device):
    device = make_device(
        "probe-old", "field-A", "expired-token",
        token_expires_at=datetime.now(timezone.utc) - timedelta(days=1),
    )
    resp = ingest(client, device, valid_payload(device_id="probe-old"))
    assert resp.status_code == 401
    assert "expired" in resp.json()["detail"]


def test_inactive_device_returns_401(client, make_device):
    device = make_device("probe-off", "field-A", "inactive-token", is_active=False)
    resp = ingest(client, device, valid_payload(device_id="probe-off"))
    assert resp.status_code == 401


def test_packet_for_another_field_returns_403(client, registered_device):
    resp = ingest(client, registered_device, valid_payload(field_id="field-B"))
    assert resp.status_code == 403


# --- Validation Test: physically impossible reading -> 422 ------------------
def test_moisture_over_100_percent_returns_422(client, registered_device):
    payload = valid_payload()
    payload["moisture_10cm"] = 115  # physically impossible
    resp = ingest(client, registered_device, payload)
    assert resp.status_code == 422


def test_soil_temperature_above_65c_returns_422(client, registered_device):
    payload = valid_payload()
    payload["soil_temperature_c"] = 90
    resp = ingest(client, registered_device, payload)
    assert resp.status_code == 422


# --- Strict typing: no silent coercion or unknown fields -> 422 -------------
def test_string_number_returns_422(client, registered_device):
    payload = valid_payload()
    payload["moisture_30cm"] = "30.1"
    resp = ingest(client, registered_device, payload)
    assert resp.status_code == 422
    assert resp.json()["detail"][0]["loc"][-1] == "moisture_30cm"


def test_naive_timestamp_returns_422(client, registered_device):
    payload = valid_payload()
    payload["timestamp"] = "2026-09-27T10:00:00"
    assert ingest(client, registered_device, payload).status_code == 422


def test_unknown_field_returns_422(client, registered_device):
    payload = valid_payload()
    payload["moisture_90cm"] = 40.0
    assert ingest(client, registered_device, payload).status_code == 422


def test_missing_battery_voltage_returns_422(client, registered_device):
    payload = valid_payload()
    del payload["battery_voltage"]
    assert ingest(client, registered_device, payload).status_code == 422


# --- Latency Test: latest snapshot lookup is fast ---------------------------
def test_latest_lookup_is_fast_and_correct(client, registered_device):
    ingest(client, registered_device, valid_payload(ts=BASE_TS))
    newest = valid_payload(ts=BASE_TS + timedelta(minutes=15))
    newest.update(moisture_10cm=18.0, moisture_30cm=26.0, moisture_60cm=31.5)
    ingest(client, registered_device, newest)

    url = f"/api/v1/fields/{registered_device['field_id']}/telemetry/latest"
    headers = auth_headers(registered_device["token"])
    client.get(url, headers=headers)  # warm-up (first request pays one-off startup cost)

    start = time.perf_counter()
    resp = client.get(url, headers=headers)
    elapsed_ms = (time.perf_counter() - start) * 1000

    assert resp.status_code == 200
    body = resp.json()
    assert body["field_id"] == registered_device["field_id"]
    assert (body["moisture_10cm"], body["moisture_30cm"], body["moisture_60cm"]) == (18.0, 26.0, 31.5)
    assert elapsed_ms < 50


# --- Read endpoints are secured ---------------------------------------------
def test_latest_without_token_returns_401(client, registered_device):
    resp = client.get(f"/api/v1/fields/{registered_device['field_id']}/telemetry/latest")
    assert resp.status_code == 401


def test_history_with_other_fields_token_returns_403(client, registered_device, make_device):
    other = make_device("probe-B", "field-B", "field-b-token")
    resp = client.get(
        f"/api/v1/fields/{registered_device['field_id']}/telemetry/history",
        headers=auth_headers(other["token"]),
    )
    assert resp.status_code == 403


# --- History: start/end range + hourly/daily rollups ------------------------
def _seed_history(client, device):
    offsets = [timedelta(minutes=0), timedelta(minutes=15), timedelta(minutes=45),
               timedelta(hours=1, minutes=30), timedelta(days=1)]
    batch = []
    for i, off in enumerate(offsets):
        p = valid_payload(ts=BASE_TS + off)
        p["moisture_10cm"] = 10.0 + i * 10  # 10, 20, 30, 40, 50
        batch.append(p)
    assert ingest(client, device, batch).status_code == 202


def _history(client, device, **params):
    return client.get(
        f"/api/v1/fields/{device['field_id']}/telemetry/history",
        params=params,
        headers=auth_headers(device["token"]),
    )


def test_history_filters_by_start_and_end(client, registered_device):
    _seed_history(client, registered_device)
    resp = _history(
        client, registered_device,
        start=(BASE_TS + timedelta(minutes=10)).isoformat(),
        end=(BASE_TS + timedelta(hours=2)).isoformat(),
    )
    assert resp.status_code == 200
    readings = resp.json()["readings"]
    assert [r["moisture_10cm"] for r in readings] == [40.0, 30.0, 20.0]  # newest first


def test_history_start_after_end_returns_422(client, registered_device):
    resp = _history(
        client, registered_device,
        start=(BASE_TS + timedelta(hours=1)).isoformat(),
        end=BASE_TS.isoformat(),
    )
    assert resp.status_code == 422


def test_history_hourly_rollup(client, registered_device):
    _seed_history(client, registered_device)
    resp = _history(client, registered_device, aggregation="hourly")
    assert resp.status_code == 200
    buckets = resp.json()["buckets"]
    summary = [(b["bucket_start"][:13], b["reading_count"], b["avg_moisture_10cm"]) for b in buckets]
    assert summary == [
        ("2026-09-28T10", 1, 50.0),
        ("2026-09-27T11", 1, 40.0),
        ("2026-09-27T10", 3, 20.0),  # avg(10, 20, 30)
    ]


def test_history_daily_rollup(client, registered_device):
    _seed_history(client, registered_device)
    resp = _history(client, registered_device, aggregation="daily")
    assert resp.status_code == 200
    buckets = resp.json()["buckets"]
    summary = [(b["bucket_start"][:10], b["reading_count"], b["avg_moisture_10cm"]) for b in buckets]
    assert summary == [("2026-09-28", 1, 50.0), ("2026-09-27", 4, 25.0)]


# --- Benchmark: 50 concurrent ingest requests, each under 150ms -------------
# SQLite allows one writer at a time, so 50 simultaneous inserts queue behind
# each other (~15ms each) and can never all finish in 150ms. The budget is a
# Postgres target: run with DATABASE_URL pointing at a *throwaway* Postgres DB
# (the fixtures drop all tables after each test).
@pytest.mark.skipif(engine.dialect.name == "sqlite", reason="latency benchmark requires PostgreSQL")
def test_50_concurrent_requests_each_under_150ms(client, registered_device):
    ingest(client, registered_device, valid_payload(ts=BASE_TS - timedelta(days=1)))  # warm-up

    def send_one(i):
        start = time.perf_counter()
        resp = ingest(client, registered_device, valid_payload(ts=BASE_TS + timedelta(seconds=i)))
        return resp.status_code, (time.perf_counter() - start) * 1000

    with concurrent.futures.ThreadPoolExecutor(max_workers=50) as pool:
        results = list(pool.map(send_one, range(50)))

    assert all(code == 202 for code, _ in results)
    slowest_ms = max(ms for _, ms in results)
    assert slowest_ms < 150, f"slowest request took {slowest_ms:.1f}ms"


# --- Load Test: 100 concurrent requests without pool exhaustion -------------
def test_sustains_100_concurrent_requests(client, registered_device):
    def send_one(i):
        return ingest(client, registered_device, valid_payload(ts=BASE_TS + timedelta(seconds=i)))

    with concurrent.futures.ThreadPoolExecutor(max_workers=100) as pool:
        results = list(pool.map(send_one, range(100)))

    assert all(r.status_code == 202 for r in results)
    assert stored_count() == 100
    # Every request returned its connection to the pool (no leaks).
    assert engine.pool.checkedout() == 0
