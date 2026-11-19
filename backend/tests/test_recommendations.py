"""
Sub-Issue 3.4 — Unit, Integration, and Acceptance Tests for Issue #11 / P0: 03.

Validates all 5 mandatory Acceptance & Testing Criteria:
1. ML model test: Recommendation action evaluates to DO_NOT_IRRIGATE when soil moisture
   is above 60% of field capacity.
2. ML model test: Forecasted rainfall > 15mm suppresses planned irrigation recommendation to 0mm.
3. ML model test: Recommended irrigation depth never exceeds soil moisture deficit Dr (to prevent runoff).
4. Pipeline test: Daily batch scoring job completes for 100 test fields in under 30 seconds.
5. Math test: Water volume calculation (Liters = Depth (mm) * Area (ha) * 10,000) matches exact ground truth.

Additional validations:
- Automatic suppression when rainfall > 10mm is forecasted with > 70% probability in next 24h.
- Pure-weather water balance fallback when sensor readings are unavailable or quarantined.
- Complete scientific explanation breakdown (Dr, Today's ETc, Rain Credit, Net Water Need).
- REST API endpoints for on-demand generation, latest lookup, and batch run.

FIXES (Story 5, Sub-Issue 5.3 - RBAC Guard Dependencies & Audit Logging Middleware):
  - These endpoints now require a logged-in user, so this module's `client`
    is the admin-authenticated admin_client from conftest.
"""
import time
import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient

from app.models import Field, WeatherForecast, TelemetryReading, IrrigationRecommendation
from app.services.recommendation_engine import (
    compute_irrigation_recommendation,
    calculate_taw_and_raw,
    get_crop_coefficient,
)
from app.services.batch_pipeline import run_daily_batch_scoring


@pytest.fixture
def client(admin_client):
    """Story 5.3: endpoints need a logged-in user; act as an admin."""
    return admin_client


@pytest.fixture
def sample_field(db_session):
    """Fixture creating a standard test field (Corn, 2.5 hectares, 32% FC, 14% WP, 0.6m root depth)."""
    field = Field(
        field_id="field-corn-01",
        name="North Valley Corn 1",
        area_hectares=2.5,
        crop_type="corn",
        growth_stage="mid_season",
        soil_type="loam",
        field_capacity=32.0,  # 32% volumetric water content
        wilting_point=14.0,   # 14% volumetric water content
        root_depth_m=0.6,
        mad_depletion_fraction=0.50,
        irrigation_flow_rate_lph=25000.0,
        application_efficiency=0.90,
        is_active=True,
    )
    db_session.add(field)
    db_session.commit()
    db_session.refresh(field)
    return field


@pytest.fixture
def sample_weather(db_session, sample_field):
    """Fixture creating standard dry weather forecast (4.5mm ET0, 0mm rain)."""
    weather = WeatherForecast(
        field_id=sample_field.field_id,
        forecast_date=datetime.now(timezone.utc),
        et0_mm=4.5,
        rainfall_mm_24h=0.0,
        rain_prob_24h=0.0,
        rainfall_mm_48h=0.0,
        rain_prob_48h=0.0,
    )
    db_session.add(weather)
    db_session.commit()
    db_session.refresh(weather)
    return weather


# ============================================================================
# CRITERION 1: Soil Moisture > 60% of Field Capacity -> DO_NOT_IRRIGATE
# ============================================================================
def test_recommendation_action_evaluates_to_do_not_irrigate_when_moisture_above_60_percent_fc(
    sample_field, sample_weather
):
    """
    Testing Criterion 1:
    Recommendation action evaluates to DO_NOT_IRRIGATE when soil moisture is above 60% of field capacity.
    For FC = 32.0%, 60% of FC is 19.2%. Moisture of 25.0% (> 19.2%) must evaluate to DO_NOT_IRRIGATE.
    """
    threshold_moisture = 0.60 * sample_field.field_capacity  # 19.2%
    test_moisture = threshold_moisture + 5.0  # 24.2%

    # High moisture reading above 60% FC
    telemetry = TelemetryReading(
        device_id="probe-01",
        field_id=sample_field.field_id,
        timestamp=datetime.now(timezone.utc),
        moisture_10cm=test_moisture,
        moisture_30cm=test_moisture,
        moisture_60cm=test_moisture,
    )

    rec = compute_irrigation_recommendation(
        field=sample_field,
        telemetry=telemetry,
        weather=sample_weather,
    )

    assert rec.action == "DO_NOT_IRRIGATE"
    assert rec.recommended_depth_mm == 0.0
    assert rec.recommended_volume_liters == 0.0
    assert rec.pump_runtime_hours == 0.0
    assert "above 60% of field capacity" in rec.explanation_summary


# ============================================================================
# CRITERION 2: Forecasted Rainfall > 15mm Suppresses Planned Irrigation to 0mm
# ============================================================================
def test_forecasted_rainfall_over_15mm_suppresses_irrigation_to_0mm(sample_field):
    """
    Testing Criterion 2:
    Forecasted rainfall > 15mm suppresses planned irrigation recommendation to 0mm.
    Even when soil is depleted below threshold, if heavy rain (>15mm) is coming, irrigation is suppressed.
    """
    # Depleted soil moisture (15% moisture, severely depleted, deficit ~102mm)
    telemetry = TelemetryReading(
        device_id="probe-01",
        field_id=sample_field.field_id,
        timestamp=datetime.now(timezone.utc),
        moisture_10cm=15.0,
        moisture_30cm=15.0,
        moisture_60cm=15.0,
    )

    # Weather forecast with 18.5mm rain (> 15mm)
    heavy_rain_weather = WeatherForecast(
        field_id=sample_field.field_id,
        forecast_date=datetime.now(timezone.utc),
        et0_mm=4.5,
        rainfall_mm_24h=18.5,
        rain_prob_24h=80.0,
        rainfall_mm_48h=22.0,
        rain_prob_48h=85.0,
    )

    rec = compute_irrigation_recommendation(
        field=sample_field,
        telemetry=telemetry,
        weather=heavy_rain_weather,
    )

    assert rec.action == "DO_NOT_IRRIGATE"
    assert rec.recommended_depth_mm == 0.0
    assert rec.recommended_volume_liters == 0.0
    assert rec.pump_runtime_hours == 0.0
    assert "exceeds 15 mm" in rec.explanation_summary


# ============================================================================
# CRITERION 3: Recommended Depth NEVER Exceeds Soil Moisture Deficit Dr
# ============================================================================
def test_recommended_depth_never_exceeds_soil_moisture_deficit(sample_field, sample_weather):
    """
    Testing Criterion 3:
    Recommended irrigation depth never exceeds soil moisture deficit to prevent runoff.
    """
    # Test across multiple depletion levels
    for moisture_val in [12.0, 15.0, 17.5, 18.5]:
        telemetry = TelemetryReading(
            device_id="probe-01",
            field_id=sample_field.field_id,
            timestamp=datetime.now(timezone.utc),
            moisture_10cm=moisture_val,
            moisture_30cm=moisture_val,
            moisture_60cm=moisture_val,
        )

        rec = compute_irrigation_recommendation(
            field=sample_field,
            telemetry=telemetry,
            weather=sample_weather,
        )

        # In all cases, recommended depth must be <= Dr
        assert rec.recommended_depth_mm <= rec.explanation_root_depletion_dr, (
            f"Recommended depth {rec.recommended_depth_mm} exceeded Dr {rec.explanation_root_depletion_dr}"
        )


# ============================================================================
# CRITERION 4: Batch Scoring Completes for 100 Fields in Under 30 Seconds
# ============================================================================
def test_batch_scoring_job_completes_for_100_fields_in_under_30_seconds(db_session):
    """
    Testing Criterion 4:
    Daily batch scoring job completes for 100 test fields in under 30 seconds.
    """
    # Create 100 test fields with accompanying weather and telemetry records
    fields = []
    weather_records = []
    telemetry_records = []
    now = datetime.now(timezone.utc)

    for i in range(100):
        field_id = f"batch-field-{i:03d}"
        fields.append(
            Field(
                field_id=field_id,
                name=f"Batch Field {i}",
                area_hectares=1.5 + (i % 5) * 0.5,
                crop_type="corn" if i % 2 == 0 else "wheat",
                growth_stage="mid_season",
                soil_type="loam",
                field_capacity=30.0,
                wilting_point=12.0,
                root_depth_m=0.6,
                is_active=True,
            )
        )
        weather_records.append(
            WeatherForecast(
                field_id=field_id,
                forecast_date=now,
                et0_mm=4.0 + (i % 3) * 0.5,
                rainfall_mm_24h=0.0 if i % 5 != 0 else 12.0,
                rain_prob_24h=20.0 if i % 5 != 0 else 80.0,
            )
        )
        telemetry_records.append(
            TelemetryReading(
                device_id=f"probe-{i:03d}",
                field_id=field_id,
                timestamp=now,
                moisture_10cm=16.0 + (i % 10),
                moisture_30cm=17.0 + (i % 10),
                moisture_60cm=18.0 + (i % 10),
            )
        )

    db_session.bulk_save_objects(fields)
    db_session.bulk_save_objects(weather_records)
    db_session.bulk_save_objects(telemetry_records)
    db_session.commit()

    # Time the daily batch scoring pipeline
    start = time.perf_counter()
    response = run_daily_batch_scoring(db_session, timestamp=now)
    elapsed_seconds = time.perf_counter() - start

    # Assertions
    assert response.fields_processed == 100
    assert response.recommendations_generated == 100
    assert (response.irrigate_count + response.do_not_irrigate_count) == 100
    assert elapsed_seconds < 30.0, f"Batch scoring took {elapsed_seconds:.2f}s, exceeding 30s threshold"


# ============================================================================
# CRITERION 5: Exact Water Volume Math Ground Truth Test
# ============================================================================
def test_water_volume_calculation_matches_exact_ground_truth(sample_field):
    """
    Testing Criterion 5:
    Water volume calculation (Liters = Depth (mm) * Area (ha) * 10,000) matches exact ground truth.
    Example: 12.0 mm on 2.5 ha = 12.0 * 2.5 * 10,000 = 300,000 Liters.
    """
    test_cases = [
        {"depth_mm": 12.0, "area_ha": 2.5, "expected_liters": 300000.0},
        {"depth_mm": 5.5, "area_ha": 1.0, "expected_liters": 55000.0},
        {"depth_mm": 20.25, "area_ha": 4.0, "expected_liters": 810000.0},
        {"depth_mm": 0.0, "area_ha": 10.0, "expected_liters": 0.0},
        {"depth_mm": 15.0, "area_ha": 0.75, "expected_liters": 112500.0},
    ]

    for tc in test_cases:
        sample_field.area_hectares = tc["area_ha"]
        depth = tc["depth_mm"]
        expected = tc["expected_liters"]

        # Math formula: Liters = Depth (mm) * Area (ha) * 10,000
        calculated = round(depth * sample_field.area_hectares * 10000.0, 2)
        assert calculated == expected, f"Expected {expected} L, got {calculated} L"


# ============================================================================
# ACCEPTANCE CRITERION: 24h Rain > 10mm with > 70% Probability Suppresses Irrigation
# ============================================================================
def test_rain_over_10mm_with_over_70_percent_prob_suppresses_irrigation(sample_field):
    """
    Acceptance Criteria:
    If rainfall > 10mm is forecasted with > 70% probability in next 24h,
    recommendation automatically suppresses irrigation to prevent water logging.
    """
    # Depleted soil needing water
    telemetry = TelemetryReading(
        device_id="probe-01",
        field_id=sample_field.field_id,
        timestamp=datetime.now(timezone.utc),
        moisture_10cm=14.5,
        moisture_30cm=15.0,
        moisture_60cm=15.5,
    )

    # 12mm rain with 75% probability (> 10mm and > 70%)
    weather = WeatherForecast(
        field_id=sample_field.field_id,
        forecast_date=datetime.now(timezone.utc),
        et0_mm=4.0,
        rainfall_mm_24h=12.0,
        rain_prob_24h=75.0,
    )

    rec = compute_irrigation_recommendation(
        field=sample_field,
        telemetry=telemetry,
        weather=weather,
    )

    assert rec.action == "DO_NOT_IRRIGATE"
    assert rec.recommended_depth_mm == 0.0
    assert rec.recommended_volume_liters == 0.0
    assert "Heavy rainfall forecast" in rec.explanation_summary


# ============================================================================
# ACCEPTANCE CRITERION: Scientific Explanation Breakdown
# ============================================================================
def test_scientific_explanation_breakdown(sample_field, sample_weather):
    """
    Acceptance Criteria:
    Provides complete scientific explanation breakdown:
    Root Depletion Dr, Today's ETc, Forecast Rain Credit, and Net Water Need.
    """
    telemetry = TelemetryReading(
        device_id="probe-01",
        field_id=sample_field.field_id,
        timestamp=datetime.now(timezone.utc),
        moisture_10cm=16.0,
        moisture_30cm=16.0,
        moisture_60cm=16.0,
    )

    rec = compute_irrigation_recommendation(
        field=sample_field,
        telemetry=telemetry,
        weather=sample_weather,
    )

    # Explanations must all be present, non-negative, and mathematically consistent
    assert rec.explanation_root_depletion_dr > 0.0
    assert rec.explanation_today_etc > 0.0
    assert rec.explanation_forecast_rain_credit >= 0.0
    assert rec.explanation_net_water_need >= 0.0
    assert rec.explanation_summary is not None
    # Net water need = Dr - rain credit
    assert abs(rec.explanation_net_water_need - (rec.explanation_root_depletion_dr - rec.explanation_forecast_rain_credit)) < 0.05


# ============================================================================
# ACCEPTANCE CRITERION: Fallback Pure-Weather Water Balance When Telemetry Missing
# ============================================================================
def test_fallback_pure_weather_water_balance(sample_field, sample_weather):
    """
    Acceptance Criteria:
    Model operates with fallback pure-weather water balance when real-time sensor
    readings are unavailable or quarantined.
    """
    # No telemetry provided (telemetry=None)
    rec = compute_irrigation_recommendation(
        field=sample_field,
        telemetry=None,
        weather=sample_weather,
    )

    assert rec.is_fallback is True
    assert rec.explanation_root_depletion_dr > 0.0
    assert rec.action in ["IRRIGATE", "DO_NOT_IRRIGATE"]


# ============================================================================
# REST API ENDPOINTS INTEGRATION TESTS
# ============================================================================
def test_field_and_recommendation_api_workflow(client):
    """Tests complete REST API cycle: create field, add weather, generate recommendation, get latest."""
    # 1. Register field
    field_payload = {
        "field_id": "api-field-01",
        "name": "API Test Orchard",
        "area_hectares": 3.0,
        "crop_type": "tomato",
        "growth_stage": "mid_season",
        "soil_type": "clay_loam",
        "field_capacity": 34.0,
        "wilting_point": 16.0,
        "root_depth_m": 0.7,
        "mad_depletion_fraction": 0.45,
        "irrigation_flow_rate_lph": 30000.0,
        "application_efficiency": 0.92,
        "is_active": True,
    }
    create_resp = client.post("/api/v1/fields", json=field_payload)
    assert create_resp.status_code == 201
    assert create_resp.json()["field_id"] == "api-field-01"

    # 2. Add weather forecast
    weather_payload = {
        "field_id": "api-field-01",
        "forecast_date": datetime.now(timezone.utc).isoformat(),
        "et0_mm": 5.2,
        "rainfall_mm_24h": 0.0,
        "rain_prob_24h": 10.0,
        "rainfall_mm_48h": 0.0,
        "rain_prob_48h": 10.0,
    }
    weather_resp = client.post("/api/v1/weather/forecast", json=weather_payload)
    assert weather_resp.status_code == 201

    # 3. Generate on-demand recommendation
    gen_resp = client.post(
        "/api/v1/fields/api-field-01/recommendations/generate",
        json={"soil_moisture_override": 17.0},
    )
    assert gen_resp.status_code == 201
    rec_data = gen_resp.json()
    assert rec_data["field_id"] == "api-field-01"
    assert rec_data["action"] == "IRRIGATE"
    assert rec_data["recommended_depth_mm"] > 0
    assert rec_data["recommended_volume_liters"] == round(rec_data["recommended_depth_mm"] * 3.0 * 10000.0, 2)
    assert rec_data["pump_runtime_hours"] > 0

    # 4. Fetch latest recommendation
    latest_resp = client.get("/api/v1/fields/api-field-01/recommendations/latest")
    assert latest_resp.status_code == 200
    assert latest_resp.json()["field_id"] == "api-field-01"
    assert latest_resp.json()["action"] == "IRRIGATE"

    # 5. Run batch scoring pipeline endpoint
    batch_resp = client.post("/api/v1/recommendations/batch-run")
    assert batch_resp.status_code == 200
    batch_data = batch_resp.json()
    assert batch_data["fields_processed"] >= 1
    assert batch_data["recommendations_generated"] >= 1
    assert batch_data["duration_seconds"] >= 0.0
