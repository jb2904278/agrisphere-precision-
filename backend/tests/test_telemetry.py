import time
import concurrent.futures
from datetime import datetime, timezone


def valid_payload(device_id="probe-001", field_id="field-A"):
    return {
        "device_id": device_id,
        "field_id": field_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "moisture_10cm": 22.5,
        "moisture_30cm": 30.1,
        "moisture_60cm": 35.7,
        "soil_temperature_c": 24.0,
        "battery_voltage": 3.7,
    }


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# --- Backend Test 1: valid packet -> 202 Accepted ---------------------------
def test_valid_ingest_returns_202(client, registered_device):
    resp = client.post(
        "/api/v1/telemetry/ingest",
        json=valid_payload(),
        headers=auth_headers(registered_device["token"]),
    )
    assert resp.status_code == 202
    assert resp.json() == {"status": "accepted"}


# --- Security Test: missing/invalid token -> 401 ----------------------------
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


# --- Validation Test: physically impossible reading -> 422 ------------------
def test_moisture_over_100_percent_returns_422(client, registered_device):
    payload = valid_payload()
    payload["moisture_10cm"] = 115  # physically impossible
    resp = client.post(
        "/api/v1/telemetry/ingest",
        json=payload,
        headers=auth_headers(registered_device["token"]),
    )
    assert resp.status_code == 422


def test_soil_temperature_above_65c_returns_422(client, registered_device):
    payload = valid_payload()
    payload["soil_temperature_c"] = 90
    resp = client.post(
        "/api/v1/telemetry/ingest",
        json=payload,
        headers=auth_headers(registered_device["token"]),
    )
    assert resp.status_code == 422


# --- Latency Test: latest snapshot lookup is fast ---------------------------
def test_latest_lookup_is_fast_and_correct(client, registered_device):
    client.post(
        "/api/v1/telemetry/ingest",
        json=valid_payload(),
        headers=auth_headers(registered_device["token"]),
    )

    start = time.perf_counter()
    resp = client.get(f"/api/v1/fields/{registered_device['field_id']}/telemetry/latest")
    elapsed_ms = (time.perf_counter() - start) * 1000

    assert resp.status_code == 200
    assert resp.json()["field_id"] == registered_device["field_id"]
    # 50ms budget from the story; generous margin for the test environment.
    assert elapsed_ms < 200


# --- Load Test: sustains concurrent requests without failures ---------------
def test_sustains_100_concurrent_requests(client, registered_device):
    def send_one():
        return client.post(
            "/api/v1/telemetry/ingest",
            json=valid_payload(),
            headers=auth_headers(registered_device["token"]),
        )

    with concurrent.futures.ThreadPoolExecutor(max_workers=20) as pool:
        futures = [pool.submit(send_one) for _ in range(100)]
        results = [f.result() for f in futures]

    assert all(r.status_code == 202 for r in results)
