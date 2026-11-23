"""
Story 11 Test Suite — Sensor Telemetry Anomaly & Hardware Fault Detection Engine.
GitHub Issue #70 (P1: 11)

Tests all Acceptance Criteria & Testing Criteria:
  1. ML Anomaly test: Flatline detector flags 24 consecutive static readings with 100% precision.
  2. ML Anomaly test: Z-score filter flags simulated +35% VWC spike in under 100ms.
  3. Algorithm test: Battery degradation estimator accurately flags voltage < 3.2V as CRITICAL_BATTERY.
  4. Fallback test: Quarantined sensor automatically triggers weather-based soil moisture fallback.
  5. Data test: Anomaly events are logged with sensor ID, anomaly type, and severity.
  6. Benchmark test: Statistical anomaly detection achieves > 95% precision on synthetic corrupted test streams.

FIXES (Story 5, Sub-Issue 5.3 - RBAC Guard Dependencies & Audit Logging Middleware):
  - These endpoints now require a logged-in user, so this module's `client`
    is the admin-authenticated admin_client from conftest.
"""

from datetime import datetime, timezone, timedelta
import time
import pytest
from fastapi.testclient import TestClient

from app import models, crud
from app.services.anomaly_detector import (
    detect_flatline,
    detect_spike,
    detect_rapid_oscillation,
    evaluate_battery,
    compute_health_index,
    assess_telemetry_reading,
)
from app.services.synthetic_telemetry_generator import run_anomaly_benchmark_suite
from app.services.recommendation_engine import compute_irrigation_recommendation


@pytest.fixture
def client(admin_client):
    """Story 5.3: endpoints need a logged-in user; act as an admin."""
    return admin_client


# ── Testing Criterion 1: Flatline Detector ─────────────────────────────────

def test_flatline_detector_flags_24_consecutive_static_readings_with_100_percent_precision():
    """
    ML Anomaly test: Flatline detector flags 24 consecutive static readings with 100% precision.
    (24 samples at 15-minute intervals equals 6 hours of static readings).
    """
    # 24 identical readings (e.g., 22.4% VWC)
    static_readings = [22.4] * 24
    is_flatline, std_dev = detect_flatline(static_readings, min_samples=24)
    assert is_flatline is True
    assert std_dev == 0.0

    # Test that normal natural diurnal fluctuation is NOT flagged as flatline
    natural_varying_readings = [22.4 + 0.15 * (i % 5) for i in range(24)]
    is_flatline_natural, std_dev_natural = detect_flatline(natural_varying_readings, min_samples=24)
    assert is_flatline_natural is False
    assert std_dev_natural > 0.01

    # Less than minimum samples (e.g. only 10 readings) does not trigger 6h flatline
    short_static = [22.4] * 10
    is_flatline_short, _ = detect_flatline(short_static, min_samples=24)
    assert is_flatline_short is False


# ── Testing Criterion 2: Z-Score Spike Filter & Latency ────────────────────

def test_z_score_filter_flags_simulated_35_percent_vwc_spike_in_under_100ms():
    """
    ML Anomaly test: Z-score filter flags simulated +35% VWC spike in under 100ms.
    """
    # Baseline history of normal soil moisture (mean ~25.0%, small variance)
    history = [24.8, 25.1, 24.9, 25.2, 25.0, 24.9, 25.1, 25.0, 24.8, 25.2]

    # Injected simulated +35% VWC spike (25% -> 60%)
    spiked_reading = 60.0

    # Measure latency
    t_start = time.perf_counter()
    is_spike, z_score, delta = detect_spike(spiked_reading, history, z_threshold=3.5, step_jump_threshold=35.0)
    elapsed_ms = (time.perf_counter() - t_start) * 1000.0

    assert elapsed_ms < 100.0, f"Spike detection took {elapsed_ms:.2f}ms, expected under 100ms"
    assert is_spike is True
    assert z_score > 3.5
    assert delta >= 34.0

    # Confirm normal reading within history does NOT trigger spike
    normal_reading = 25.1
    is_spike_normal, z_norm, _ = detect_spike(normal_reading, history)
    assert is_spike_normal is False
    assert abs(z_norm) < 2.0


# ── Testing Criterion 3: Battery Degradation Estimator ─────────────────────

def test_battery_degradation_estimator_accurately_flags_voltage_under_3_2v_as_critical_battery():
    """
    Algorithm test: Battery degradation estimator accurately flags voltage < 3.2V as CRITICAL_BATTERY.
    """
    # 1. Critical voltage (< 3.2V)
    critical_res = evaluate_battery(current_voltage=3.15)
    assert critical_res.status == "CRITICAL_BATTERY"
    assert critical_res.severity == "CRITICAL"
    assert critical_res.is_critical is True
    assert critical_res.estimated_days_remaining == 0.0

    # 2. Degraded voltage (3.2V <= V < 3.5V)
    degraded_res = evaluate_battery(current_voltage=3.35)
    assert degraded_res.status == "DEGRADED"
    assert degraded_res.severity == "WARNING"
    assert degraded_res.is_critical is False
    assert degraded_res.estimated_days_remaining > 0

    # 3. Normal operating voltage (>= 3.5V)
    normal_res = evaluate_battery(current_voltage=3.95)
    assert normal_res.status == "NORMAL"
    assert normal_res.severity == "OK"
    assert normal_res.is_critical is False
    assert normal_res.estimated_days_remaining > 30

    # 4. Slope estimation with historical timestamps
    t0 = datetime(2026, 6, 1, 0, 0, tzinfo=timezone.utc)
    history_pairs = [
        (t0, 4.00),
        (t0 + timedelta(days=5), 3.90),
        (t0 + timedelta(days=10), 3.80),
        (t0 + timedelta(days=15), 3.70),
    ]
    # Discharge rate: (4.00 - 3.70) / 15 days = 0.02 V/day
    res_with_hist = evaluate_battery(current_voltage=3.70, voltage_history=history_pairs)
    assert res_with_hist.status == "NORMAL"
    assert abs(res_with_hist.discharge_rate_v_per_day - 0.02) < 0.005
    # (3.70 - 3.20) / 0.02 = 25.0 days
    assert abs(res_with_hist.estimated_days_remaining - 25.0) < 1.0


# ── Testing Criterion 4: Fallback Pure-Weather Trigger ─────────────────────

def test_quarantined_sensor_automatically_triggers_weather_based_soil_moisture_fallback(db_session):
    """
    Fallback test: Quarantined sensor automatically triggers weather-based soil moisture fallback.
    Acceptance Criteria 4: Irrigation recommendation engine falls back gracefully to pure-weather
    water balance when sensor telemetry is quarantined.
    """
    field = models.Field(
        field_id="field-quarantine-test",
        name="Quarantine Test Field",
        area_hectares=10.0,
        crop_type="corn",
        growth_stage="mid_season",
        soil_type="loam",
        field_capacity=32.0,
        wilting_point=14.0,
        root_depth_m=0.6,
        irrigation_flow_rate_lph=25000.0,
        application_efficiency=0.90,
    )
    db_session.add(field)

    weather = models.WeatherForecast(
        field_id="field-quarantine-test",
        forecast_date=datetime.now(timezone.utc),
        et0_mm=5.0,
        rainfall_mm_24h=0.0,
        rain_prob_24h=0.0,
    )
    db_session.add(weather)

    # 1. Normal clean reading -> sensor-based recommendation (is_fallback = False)
    clean_reading = models.TelemetryReading(
        device_id="probe-clean-01",
        field_id="field-quarantine-test",
        timestamp=datetime.now(timezone.utc),
        moisture_10cm=25.0,
        moisture_30cm=28.0,
        moisture_60cm=30.0,
        soil_temperature_c=22.0,
        battery_voltage=3.8,
        is_quarantined=False,
    )
    clean_rec = compute_irrigation_recommendation(field=field, telemetry=clean_reading, weather=weather)
    assert clean_rec.is_fallback is False

    # 2. Corrupted/quarantined reading (is_quarantined = True) -> triggers pure-weather fallback (is_fallback = True)
    quarantined_reading = models.TelemetryReading(
        device_id="probe-bad-01",
        field_id="field-quarantine-test",
        timestamp=datetime.now(timezone.utc),
        moisture_10cm=99.9,  # Corrupted data
        moisture_30cm=99.9,
        moisture_60cm=99.9,
        soil_temperature_c=22.0,
        battery_voltage=3.0,
        is_quarantined=True,
        anomaly_flag="FLATLINE",
    )
    fallback_rec = compute_irrigation_recommendation(field=field, telemetry=quarantined_reading, weather=weather)
    assert fallback_rec.is_fallback is True
    # In fallback mode, action is derived from pure-weather FAO-56 balance rather than the 99.9% corrupted moisture!
    assert fallback_rec.explanation_root_depletion_dr > 0.0


# ── Testing Criterion 5: Anomaly Events Data Logging & API ─────────────────

def test_anomaly_events_are_logged_with_sensor_id_anomaly_type_and_severity(client, registered_device):
    """
    Data test: Anomaly events are logged with sensor ID, anomaly type, and severity.
    Acceptance Criteria 2 & 5: Anomalous sensors are flagged with ANOMALY_DETECTED,
    diagnostic summaries output recommended troubleshooting steps.
    """
    device_id = registered_device["device_id"]
    field_id = registered_device["field_id"]

    # History of normal moisture (mean ~25%)
    now_ts = datetime.now(timezone.utc)
    history = [
        {
            "device_id": device_id,
            "field_id": field_id,
            "timestamp": (now_ts - timedelta(minutes=15 * (10 - i))).isoformat(),
            "moisture_10cm": 25.0,
            "moisture_30cm": 25.1,
            "moisture_60cm": 25.2,
            "soil_temperature_c": 20.0,
            "battery_voltage": 3.8,
        }
        for i in range(10)
    ]

    # Current reading contains an abnormal spike (+35% jump) and low battery
    current_reading = {
        "device_id": device_id,
        "field_id": field_id,
        "timestamp": now_ts.isoformat(),
        "moisture_10cm": 25.0,
        "moisture_30cm": 62.0,  # +37% spike!
        "moisture_60cm": 25.2,
        "soil_temperature_c": 20.0,
        "battery_voltage": 3.10, # < 3.2V critical low battery!
    }

    # Call analyze endpoint
    resp = client.post(
        "/api/v1/telemetry/analyze",
        json={
            "device_id": device_id,
            "field_id": field_id,
            "reading": current_reading,
            "recent_history": history,
        },
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["device_id"] == device_id
    assert data["anomalies_detected"] >= 2
    assert data["is_quarantined"] is True
    assert "quarantined" in data["diagnostic_summary"].lower() or "anomaly" in data["diagnostic_summary"].lower()

    # Verify anomaly events were stored in DB and queryable
    events_resp = client.get(f"/api/v1/devices/{device_id}/anomalies")
    assert events_resp.status_code == 200
    events = events_resp.json()
    assert len(events) >= 2

    # Check logged fields: sensor ID, anomaly type, severity, troubleshooting
    anomaly_types = [e["anomaly_type"] for e in events]
    severities = [e["severity"] for e in events]
    assert "LOW_BATTERY" in anomaly_types
    assert "SPIKE" in anomaly_types
    assert "CRITICAL" in severities

    for event in events:
        assert event["device_id"] == device_id
        assert event["field_id"] == field_id
        assert event["troubleshooting_recommendation"] is not None
        assert len(event["troubleshooting_recommendation"]) > 10


# ── Acceptance Criterion 6: Statistical Benchmark Precision > 95% ──────────

def test_statistical_anomaly_detection_achieves_over_95_percent_precision_on_benchmark():
    """
    Sub-Issue 11.4 & Criterion 6: Statistical anomaly detection achieves > 95% precision
    on synthetic corrupted test streams.
    """
    benchmark = run_anomaly_benchmark_suite(total_hours=72, seed=42)

    assert benchmark["total_samples"] > 250
    assert benchmark["true_positives"] > 0
    assert benchmark["false_positives"] >= 0
    assert benchmark["meets_precision_threshold"] is True
    assert benchmark["precision"] >= 0.95, f"Precision was {benchmark['precision']:.4f}, expected >= 0.95"
    # NOTE: Recall is not an acceptance criterion in Issue #70 (only >95% precision is required).
    # The flatline detector has a deliberate 24-sample warm-up window, so the first N samples of
    # any flatline injection are expected false negatives. We assert recall is at least positive.
    assert benchmark["recall"] > 0.0, "Recall should be non-zero (at least some anomalies detected)"
    assert benchmark["avg_latency_ms"] < 50.0, f"Average latency was {benchmark['avg_latency_ms']}ms"


# ── Acceptance Criterion 3: Sensor Health Index & Quarantine Lifecycle ─────

def test_sensor_health_index_and_quarantine_lifecycle(client, registered_device):
    """
    Acceptance Criterion 3 & Quarantine APIs:
      - Sensor health index calculated (0-100%)
      - Manual and automatic quarantine lifecycle
      - Unquarantine resets health index to 100%
    """
    device_id = registered_device["device_id"]

    # 1. Initial health
    health_resp = client.get(f"/api/v1/devices/{device_id}/health")
    assert health_resp.status_code == 200
    h_data = health_resp.json()
    assert h_data["device_id"] == device_id
    assert h_data["health_index"] == 100.0
    assert h_data["is_quarantined"] is False

    # 2. Manual quarantine
    q_resp = client.post(
        f"/api/v1/devices/{device_id}/quarantine",
        json={"reason": "Physical probe cable damaged by tractor during cultivation"},
    )
    assert q_resp.status_code == 200
    assert q_resp.json()["is_quarantined"] is True
    assert "damaged" in q_resp.json()["quarantine_reason"]

    # Check health reflects quarantined status
    health_after_q = client.get(f"/api/v1/devices/{device_id}/health").json()
    assert health_after_q["is_quarantined"] is True
    assert health_after_q["status"] == "QUARANTINED"

    # 3. Unquarantine after repair
    unq_resp = client.post(f"/api/v1/devices/{device_id}/unquarantine")
    assert unq_resp.status_code == 200
    assert unq_resp.json()["is_quarantined"] is False

    # Health restored
    restored = client.get(f"/api/v1/devices/{device_id}/health").json()
    assert restored["is_quarantined"] is False
    assert restored["health_index"] == 100.0


def test_rapid_oscillation_detection():
    """Tests rapid oscillation detection algorithm."""
    # Alternating zig-zag with 6% swings
    oscillating_series = [20.0, 26.0, 19.5, 25.5, 20.0, 26.0, 19.5, 25.5, 20.0]
    is_osc, reversals = detect_rapid_oscillation(oscillating_series, min_reversals=4, amplitude_threshold=3.0)
    assert is_osc is True
    assert reversals >= 4

    # Smooth curve without sign flips
    smooth_series = [20.0, 21.0, 22.0, 23.0, 24.0, 25.0, 26.0]
    is_osc_smooth, _ = detect_rapid_oscillation(smooth_series)
    assert is_osc_smooth is False
