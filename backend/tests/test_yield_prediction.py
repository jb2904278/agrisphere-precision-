"""
Story 7 Test Suite — ML Crop Yield Prediction & Harvest Maturity Model.
GitHub Issue #31 (P1: 07)

Tests all Acceptance Criteria & Testing Criteria:
  1. ML model test: Trained model achieves R2 >= 0.80 and RMSE < 0.8 t/ha on test split.
  2. ML model test: Prediction intervals satisfy P10 < P50 < P90 for all evaluation records.
  3. Feature test: Cumulative GDD function correctly computes thermal units above base temperature.
  4. Inference test: Model inference executes in under 50ms per field.
  5. Sensitivity test: Simulating drought stress results in monotonic reduction in predicted yield.
  6. API integration tests: POST /fields/{field_id}/yield/predict, GET .../latest, and POST .../what-if.

FIXES (Story 5, Sub-Issue 5.3 - RBAC Guard Dependencies & Audit Logging Middleware):
  - These endpoints now require a logged-in user, so this module's `client`
    is the admin-authenticated admin_client from conftest.
"""

from datetime import date, datetime, timedelta, timezone
import time
import pytest
from fastapi.testclient import TestClient

from app import models, crud
from app.services.yield_feature_pipeline import (
    CROP_AGRONOMIC_PROFILES,
    AgronomicFeatureVector,
    compute_daily_gdd,
    compute_cumulative_gdd,
    compute_drought_stress_index,
    extract_field_agronomic_features,
)
from app.services.yield_predictor import (
    YieldPredictionEngine,
    generate_synthetic_agronomic_dataset,
    get_yield_prediction_engine,
)


@pytest.fixture
def client(admin_client):
    """Story 5.3: endpoints need a logged-in user; act as an admin."""
    return admin_client


# ── Testing Criterion 1: Model Performance Test ─────────────────────────────

def test_ml_model_achieves_r2_above_80_and_rmse_below_08():
    """
    ML model test: Trained model achieves R2 >= 0.80 and RMSE < 0.8 t/ha on test split.
    (Issue #31 Acceptance & Testing Criterion).
    """
    engine = YieldPredictionEngine(random_state=42)
    metrics = engine.train_models(n_samples=1200)

    r2 = metrics["r2"]
    rmse = metrics["rmse"]

    print(f"Evaluated Test Split: R2 = {r2:.4f}, RMSE = {rmse:.4f} t/ha")
    assert r2 >= 0.80, f"Expected R2 >= 0.80, got {r2}"
    assert rmse < 0.80, f"Expected RMSE < 0.80 t/ha, got {rmse}"


# ── Testing Criterion 2: Prediction Intervals Monotonic Ordering ───────────

def test_prediction_intervals_satisfy_monotonic_ordering_p10_lt_p50_lt_p90():
    """
    ML model test: Prediction intervals satisfy P10 < P50 < P90 for all evaluation records.
    Validates across 50 diverse evaluation field configurations.
    """
    engine = get_yield_prediction_engine()

    crops = ["corn", "wheat", "soybean", "potato", "tomato"]
    soils = ["sand", "loam", "clay", "silt_loam"]
    stages = ["development", "mid_season", "late_season"]

    test_records_count = 0

    for crop in crops:
        for soil in soils:
            for stage in stages:
                gdd_target = CROP_AGRONOMIC_PROFILES[crop]["gdd_target"]
                feat = AgronomicFeatureVector(
                    crop_type=crop,
                    accumulated_gdd=gdd_target * 0.80,
                    gdd_target=gdd_target,
                    gdd_completion_ratio=0.80,
                    drought_stress_index=6.5,
                    days_below_mad=5,
                    days_elapsed=80,
                    mean_temperature_c=22.5,
                    total_rainfall_mm=280.0,
                    soil_type=soil,
                    field_capacity=32.0,
                    wilting_point=14.0,
                    growth_stage=stage,
                    projected_late_season_temp_c=21.0,
                    projected_late_season_rainfall_mm=20.0,
                )

                pred = engine.predict(feat, field_id="eval-field", field_area_ha=25.0)

                # Strict monotonic check: P10 < P50 < P90
                assert pred.yield_p10_t_per_ha < pred.yield_p50_t_per_ha, (
                    f"P10 ({pred.yield_p10_t_per_ha}) must be strictly less than P50 ({pred.yield_p50_t_per_ha})"
                )
                assert pred.yield_p50_t_per_ha < pred.yield_p90_t_per_ha, (
                    f"P50 ({pred.yield_p50_t_per_ha}) must be strictly less than P90 ({pred.yield_p90_t_per_ha})"
                )

                # Total field tonnage must also satisfy monotonic order
                assert pred.total_tonnage_p10 < pred.total_tonnage_p50
                assert pred.total_tonnage_p50 < pred.total_tonnage_p90

                test_records_count += 1

    assert test_records_count >= 50, "Expected at least 50 test configurations evaluated"


# ── Testing Criterion 3: Cumulative GDD Calculation Test ───────────────────

def test_cumulative_gdd_correctly_computes_thermal_units_above_base_temperature():
    """
    Feature test: Cumulative GDD function correctly computes thermal units above base temperature.
    - Corn base temperature = 10.0°C.
    - Day with T_max = 26°C, T_min = 14°C: T_mean = 20°C -> GDD = 20 - 10 = 10.0 GDD.
    - Day with T_max = 8°C, T_min = 4°C: Below T_base -> GDD = 0.0 (no negative credit).
    """
    # Daily GDD test
    assert compute_daily_gdd(t_max=26.0, t_min=14.0, t_base=10.0) == 10.0
    assert compute_daily_gdd(t_max=8.0, t_min=4.0, t_base=10.0) == 0.0
    assert compute_daily_gdd(t_max=32.0, t_min=18.0, t_base=10.0, t_upper=30.0) == 14.0

    # Cumulative GDD across a 4-day sequence:
    # Day 1: (26, 14) -> 10.0 GDD
    # Day 2: (24, 16) -> 10.0 GDD
    # Day 3: (10, 6)  -> 0.0 GDD (cold snap)
    # Day 4: (28, 12) -> 10.0 GDD
    temps = [(26.0, 14.0), (24.0, 16.0), (10.0, 6.0), (28.0, 12.0)]
    cum_gdd = compute_cumulative_gdd(temps, crop_type="corn")
    assert cum_gdd == 30.0, f"Expected 30.0 GDD, got {cum_gdd}"

    # Wheat with base temperature 4.0°C
    # Day 3: (10, 6) -> Mean 8°C -> GDD = 8 - 4 = 4.0 GDD
    wheat_gdd = compute_cumulative_gdd([(10.0, 6.0)], crop_type="wheat")
    assert wheat_gdd == 4.0, f"Expected 4.0 GDD for wheat, got {wheat_gdd}"


# ── Testing Criterion 4: Inference Latency Test ─────────────────────────────

def test_model_inference_executes_in_under_50ms_per_field():
    """
    Inference test: Model inference executes in under 50ms per field.
    Benchmarks 25 consecutive inference requests.
    """
    engine = get_yield_prediction_engine()

    feat = AgronomicFeatureVector(
        crop_type="corn",
        accumulated_gdd=1250.0,
        gdd_target=1500.0,
        gdd_completion_ratio=0.833,
        drought_stress_index=2.5,
        days_below_mad=2,
        days_elapsed=95,
        mean_temperature_c=23.0,
        total_rainfall_mm=320.0,
        soil_type="loam",
        field_capacity=32.0,
        wilting_point=14.0,
        growth_stage="mid_season",
        projected_late_season_temp_c=22.0,
        projected_late_season_rainfall_mm=25.0,
    )

    # Warm-up inference pass
    _ = engine.predict(feat, field_id="warmup-field", field_area_ha=50.0)

    latencies = []
    for _ in range(25):
        t0 = time.perf_counter()
        pred = engine.predict(feat, field_id="perf-field", field_area_ha=50.0)
        dur_ms = (time.perf_counter() - t0) * 1000.0
        latencies.append(dur_ms)

    avg_latency = sum(latencies) / len(latencies)
    max_latency = max(latencies)
    print(f"Inference Latency: avg = {avg_latency:.2f} ms, max = {max_latency:.2f} ms")

    assert avg_latency < 50.0, f"Average latency {avg_latency:.2f} ms exceeded 50ms limit"
    assert max_latency < 50.0, f"Max latency {max_latency:.2f} ms exceeded 50ms limit"


# ── Testing Criterion 5: Sensitivity Monotonic Drought Reduction ────────────

def test_simulating_drought_stress_results_in_monotonic_reduction_in_predicted_yield():
    """
    Sensitivity test: Simulating drought stress results in monotonic reduction in predicted yield.
    Increases drought stress from 0 to 30 units and validates that predicted yield decreases.
    """
    engine = get_yield_prediction_engine()

    drought_levels = [0.0, 5.0, 10.0, 18.0, 25.0, 32.0]
    predicted_yields = []

    for stress in drought_levels:
        feat = AgronomicFeatureVector(
            crop_type="corn",
            accumulated_gdd=1350.0,
            gdd_target=1500.0,
            gdd_completion_ratio=0.90,
            drought_stress_index=stress,
            days_below_mad=int(stress * 0.9),
            days_elapsed=105,
            mean_temperature_c=24.0,
            total_rainfall_mm=max(100.0, 400.0 - stress * 8.0),
            soil_type="loam",
            field_capacity=32.0,
            wilting_point=14.0,
            growth_stage="late_season",
            projected_late_season_temp_c=23.0,
            projected_late_season_rainfall_mm=max(5.0, 30.0 - stress),
        )
        pred = engine.predict(feat, field_id="stress-field", field_area_ha=10.0)
        predicted_yields.append(pred.predicted_yield_t_per_ha)

    print("Drought Stress vs Yield:", list(zip(drought_levels, predicted_yields)))

    # Verify monotonic non-increasing sequence (y[i] >= y[i+1])
    for i in range(len(predicted_yields) - 1):
        assert predicted_yields[i] >= predicted_yields[i + 1], (
            f"Expected monotonic decrease: drought {drought_levels[i]} -> {predicted_yields[i]} t/ha, "
            f"drought {drought_levels[i+1]} -> {predicted_yields[i+1]} t/ha"
        )

    # Net yield under severe drought must be meaningfully lower than unstressed yield
    assert predicted_yields[0] > predicted_yields[-1] + 1.0


# ── API Integration Tests ───────────────────────────────────────────────────

def test_api_predict_field_yield_endpoint(client: TestClient, db_session):
    """
    Tests POST /api/v1/fields/{field_id}/yield/predict.
    Validates response schemas, confidence intervals, and harvest window.
    """
    field = models.Field(
        field_id="field-yield-01",
        name="North Pivot Corn",
        area_hectares=45.0,
        crop_type="corn",
        growth_stage="mid_season",
        soil_type="loam",
        field_capacity=32.0,
        wilting_point=14.0,
    )
    db_session.add(field)
    db_session.commit()

    resp = client.post(
        "/api/v1/fields/field-yield-01/yield/predict",
        json={
            "accumulated_gdd_override": 1150.0,
            "drought_stress_override": 3.0,
            "mean_temp_override": 23.5,
            "rainfall_override": 290.0,
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["field_id"] == "field-yield-01"
    assert data["crop_type"] == "corn"
    assert data["predicted_yield_t_per_ha"] > 0
    assert data["confidence_intervals"]["p10_pessimistic"] < data["confidence_intervals"]["p50_median"]
    assert data["confidence_intervals"]["p50_median"] < data["confidence_intervals"]["p90_optimistic"]
    assert data["total_field_tonnage"]["field_area_ha"] == 45.0
    assert data["total_field_tonnage"]["tonnage_p10"] < data["total_field_tonnage"]["tonnage_p90"]
    assert "start_date" in data["harvest_window"]
    assert "end_date" in data["harvest_window"]
    assert len(data["key_drivers"]) >= 1


def test_api_what_if_sensitivity_endpoint(client: TestClient, db_session):
    """
    Tests POST /api/v1/fields/{field_id}/yield/what-if.
    Validates climate scenarios (+10% rainfall, heatwave, drought).
    """
    field = models.Field(
        field_id="field-yield-02",
        name="South Basin Wheat",
        area_hectares=30.0,
        crop_type="wheat",
        growth_stage="mid_season",
        soil_type="clay_loam",
        field_capacity=36.0,
        wilting_point=18.0,
    )
    db_session.add(field)
    db_session.commit()

    resp = client.post(
        "/api/v1/fields/field-yield-02/yield/what-if",
        json={"rainfall_shift_pct": 10.0, "temperature_shift_c": 2.0},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["field_id"] == "field-yield-02"
    assert len(data["scenarios"]) >= 3

    # Check for drought scenario
    drought_scenarios = [s for s in data["scenarios"] if "Drought" in s["scenario_name"] or s["rainfall_shift_pct"] < 0]
    assert len(drought_scenarios) >= 1
    assert drought_scenarios[0]["delta_yield_t_per_ha"] <= 0


def test_api_get_latest_yield_forecast_endpoint(client: TestClient, db_session):
    """
    Tests GET /api/v1/fields/{field_id}/yield/latest.
    """
    field = models.Field(
        field_id="field-yield-03",
        name="East Orchard",
        area_hectares=15.0,
        crop_type="soybean",
        growth_stage="development",
        soil_type="silt_loam",
        field_capacity=34.0,
        wilting_point=15.0,
    )
    db_session.add(field)
    db_session.commit()

    resp = client.get("/api/v1/fields/field-yield-03/yield/latest")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["field_id"] == "field-yield-03"
    assert data["predicted_yield_t_per_ha"] > 0


def test_api_predict_nonexistent_field_returns_404(client: TestClient):
    """
    Tests 404 response when querying yield prediction for non-existent field.
    """
    resp = client.post("/api/v1/fields/non-existent-field/yield/predict")
    assert resp.status_code == 404
    assert "does not exist" in resp.json()["detail"]
