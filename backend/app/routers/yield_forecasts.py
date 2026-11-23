"""
Yield Forecast Router — FastAPI endpoints for ML Crop Yield Prediction & What-If Analysis.
Story 7 (GitHub Issue #31).

ADDED (Story 5, Sub-Issue 5.3 - RBAC Guard Dependencies & Audit Logging Middleware):
  Every endpoint needs a logged-in user (401 otherwise) and the right role
  (403 otherwise, e.g. buyers). Reads: owner farmer, assigned agronomist or
  admin. Writes: owner farmer or admin. Fleet-wide tools: admin only.
  Guards: require_field_read, require_field_write (app/auth.py).
"""

from app.auth import require_field_read, require_field_write
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field as PydanticField
from sqlalchemy.orm import Session

from app.database import get_db
from app import crud, models, schemas
from app.services.yield_feature_pipeline import (
    CROP_AGRONOMIC_PROFILES,
    SOIL_WATER_CAPACITIES,
    AgronomicFeatureVector,
    extract_field_agronomic_features,
)
from app.services.yield_predictor import (
    YieldPredictionEngine,
    get_yield_prediction_engine,
)

router = APIRouter(prefix="/api/v1", tags=["yield-predictions"])


class YieldPredictRequest(BaseModel):
    accumulated_gdd_override: Optional[float] = None
    drought_stress_override: Optional[float] = None
    days_elapsed_override: Optional[int] = None
    mean_temp_override: Optional[float] = None
    rainfall_override: Optional[float] = None
    projected_temp_c: Optional[float] = 22.0
    projected_rain_mm: Optional[float] = 25.0


class WhatIfRequest(BaseModel):
    rainfall_shift_pct: Optional[float] = None
    temperature_shift_c: Optional[float] = None


def _build_features_for_field(
    db: Session,
    field: models.Field,
    payload: Optional[YieldPredictRequest] = None,
) -> AgronomicFeatureVector:
    """
    Constructs feature vector for a field from active crop season,
    telemetry history, and weather forecasts.
    """
    crop_type = field.crop_type or "corn"
    soil_type = field.soil_type or "loam"
    field_cap = field.field_capacity or 32.0
    wilt_pt = field.wilting_point or 14.0
    growth_stage = field.growth_stage or "mid_season"
    mad_fraction = field.mad_depletion_fraction or 0.50

    # Check active season if exists
    active_season = crud.get_active_crop_season(db, field.field_id)
    if active_season:
        crop_type = active_season.crop_type

    # Gather historical temperatures and moistures if available
    recent_readings = (
        db.query(models.TelemetryReading)
        .filter(models.TelemetryReading.field_id == field.field_id)
        .order_by(models.TelemetryReading.timestamp.asc())
        .limit(100)
        .all()
    )
    moistures = [
        (r.moisture_10cm + r.moisture_30cm + r.moisture_60cm) / 3.0
        for r in recent_readings
        if not r.is_quarantined
    ]

    recent_weather = (
        db.query(models.WeatherForecast)
        .filter(models.WeatherForecast.field_id == field.field_id)
        .order_by(models.WeatherForecast.forecast_date.asc())
        .limit(30)
        .all()
    )
    temperatures = [
        (w.temperature_c or 22.0, (w.temperature_c or 22.0) - 8.0)
        for w in recent_weather
    ]
    rainfalls = [w.rainfall_mm_24h for w in recent_weather]

    # Synthesize baseline features
    features = extract_field_agronomic_features(
        crop_type=crop_type,
        soil_type=soil_type,
        field_capacity=field_cap,
        wilting_point=wilt_pt,
        growth_stage=growth_stage,
        daily_temperatures=temperatures,
        daily_moistures=moistures,
        daily_rainfalls=rainfalls,
        projected_temp_c=payload.projected_temp_c if payload and payload.projected_temp_c else 22.0,
        projected_rain_mm=payload.projected_rain_mm if payload and payload.projected_rain_mm else 25.0,
        mad_fraction=mad_fraction,
    )

    # Apply overrides if provided in request
    if payload:
        if payload.accumulated_gdd_override is not None:
            features.accumulated_gdd = payload.accumulated_gdd_override
            features.gdd_completion_ratio = min(1.2, features.accumulated_gdd / features.gdd_target)
        if payload.drought_stress_override is not None:
            features.drought_stress_index = payload.drought_stress_override
        if payload.days_elapsed_override is not None:
            features.days_elapsed = payload.days_elapsed_override
        if payload.mean_temp_override is not None:
            features.mean_temperature_c = payload.mean_temp_override
        if payload.rainfall_override is not None:
            features.total_rainfall_mm = payload.rainfall_override

    return features


@router.post(
    "/fields/{field_id}/yield/predict",
    dependencies=[Depends(require_field_write)],
    response_model=schemas.CropYieldForecastOut,
    status_code=status.HTTP_200_OK,
    summary="Predict crop yield and harvest maturity window for a field",
)
def predict_field_crop_yield(
    field_id: str,
    payload: Optional[YieldPredictRequest] = None,
    db: Session = Depends(get_db),
):
    field = crud.get_field(db, field_id)
    if not field:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Field '{field_id}' does not exist.",
        )

    features = _build_features_for_field(db, field, payload)
    engine = get_yield_prediction_engine()

    prediction = engine.predict(
        features=features,
        field_id=field.field_id,
        field_area_ha=field.area_hectares,
        current_date=date.today(),
    )

    # Persist forecast to database
    forecast_record = models.CropYieldForecast(
        field_id=field.field_id,
        crop_season_id=None,
        forecast_date=datetime.now(timezone.utc),
        crop_type=prediction.crop_type,
        predicted_yield_t_per_ha=prediction.predicted_yield_t_per_ha,
        yield_p10_t_per_ha=prediction.yield_p10_t_per_ha,
        yield_p50_t_per_ha=prediction.yield_p50_t_per_ha,
        yield_p90_t_per_ha=prediction.yield_p90_t_per_ha,
        total_tonnage_p10=prediction.total_tonnage_p10,
        total_tonnage_p50=prediction.total_tonnage_p50,
        total_tonnage_p90=prediction.total_tonnage_p90,
        harvest_window_start_date=date.fromisoformat(prediction.harvest_window_start),
        harvest_window_end_date=date.fromisoformat(prediction.harvest_window_end),
        estimated_maturity_date=date.fromisoformat(prediction.estimated_maturity_date),
        accumulated_gdd=prediction.accumulated_gdd,
        target_maturity_gdd=prediction.target_maturity_gdd,
        drought_stress_index=prediction.drought_stress_index,
        inference_latency_ms=prediction.inference_latency_ms,
    )
    crud.create_yield_forecast(db, forecast_record)

    return schemas.CropYieldForecastOut(
        field_id=prediction.field_id,
        crop_type=prediction.crop_type,
        forecast_date=forecast_record.forecast_date,
        predicted_yield_t_per_ha=prediction.predicted_yield_t_per_ha,
        confidence_intervals=schemas.YieldConfidenceIntervalOut(
            p10_pessimistic=prediction.yield_p10_t_per_ha,
            p50_median=prediction.yield_p50_t_per_ha,
            p90_optimistic=prediction.yield_p90_t_per_ha,
        ),
        total_field_tonnage=schemas.TotalFieldTonnageOut(
            field_area_ha=prediction.field_area_ha,
            tonnage_p10=prediction.total_tonnage_p10,
            tonnage_p50=prediction.total_tonnage_p50,
            tonnage_p90=prediction.total_tonnage_p90,
        ),
        harvest_window=schemas.HarvestWindowOut(
            start_date=prediction.harvest_window_start,
            end_date=prediction.harvest_window_end,
            estimated_maturity_date=prediction.estimated_maturity_date,
        ),
        accumulated_gdd=prediction.accumulated_gdd,
        target_maturity_gdd=prediction.target_maturity_gdd,
        gdd_completion_ratio=prediction.gdd_completion_ratio,
        drought_stress_index=prediction.drought_stress_index,
        days_below_mad=prediction.days_below_mad,
        inference_latency_ms=prediction.inference_latency_ms,
        key_drivers=[
            schemas.KeyDriverOut(
                driver=d["driver"],
                effect=d["effect"],
                details=d["details"],
            )
            for d in prediction.key_drivers
        ],
    )


@router.get(
    "/fields/{field_id}/yield/latest",
    dependencies=[Depends(require_field_read)],
    response_model=schemas.CropYieldForecastOut,
    status_code=status.HTTP_200_OK,
    summary="Get the most recent crop yield prediction for a field",
)
def get_latest_field_yield_forecast(
    field_id: str,
    db: Session = Depends(get_db),
):
    field = crud.get_field(db, field_id)
    if not field:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Field '{field_id}' does not exist.",
        )

    forecast = crud.get_latest_yield_forecast(db, field_id)
    if not forecast:
        # Generate on the fly
        return predict_field_crop_yield(field_id=field_id, payload=None, db=db)

    gdd_ratio = min(1.2, forecast.accumulated_gdd / max(1.0, forecast.target_maturity_gdd))

    return schemas.CropYieldForecastOut(
        field_id=forecast.field_id,
        crop_type=forecast.crop_type,
        forecast_date=forecast.forecast_date,
        predicted_yield_t_per_ha=forecast.predicted_yield_t_per_ha,
        confidence_intervals=schemas.YieldConfidenceIntervalOut(
            p10_pessimistic=forecast.yield_p10_t_per_ha,
            p50_median=forecast.yield_p50_t_per_ha,
            p90_optimistic=forecast.yield_p90_t_per_ha,
        ),
        total_field_tonnage=schemas.TotalFieldTonnageOut(
            field_area_ha=field.area_hectares,
            tonnage_p10=forecast.total_tonnage_p10,
            tonnage_p50=forecast.total_tonnage_p50,
            tonnage_p90=forecast.total_tonnage_p90,
        ),
        harvest_window=schemas.HarvestWindowOut(
            start_date=forecast.harvest_window_start_date.isoformat(),
            end_date=forecast.harvest_window_end_date.isoformat(),
            estimated_maturity_date=forecast.estimated_maturity_date.isoformat(),
        ),
        accumulated_gdd=forecast.accumulated_gdd,
        target_maturity_gdd=forecast.target_maturity_gdd,
        gdd_completion_ratio=round(gdd_ratio, 3),
        drought_stress_index=forecast.drought_stress_index,
        days_below_mad=0,
        inference_latency_ms=forecast.inference_latency_ms,
        key_drivers=[],
    )


@router.post(
    "/fields/{field_id}/yield/what-if",
    dependencies=[Depends(require_field_read)],
    response_model=schemas.WhatIfSensitivityResponse,
    status_code=status.HTTP_200_OK,
    summary="Simulate 'What-If' sensitivity analysis for weather and drought shifts",
)
def simulate_field_what_if(
    field_id: str,
    payload: Optional[WhatIfRequest] = None,
    db: Session = Depends(get_db),
):
    field = crud.get_field(db, field_id)
    if not field:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Field '{field_id}' does not exist.",
        )

    features = _build_features_for_field(db, field)
    engine = get_yield_prediction_engine()

    custom_rain = [payload.rainfall_shift_pct] if payload and payload.rainfall_shift_pct is not None else None
    custom_temp = [payload.temperature_shift_c] if payload and payload.temperature_shift_c is not None else None

    baseline = engine.predict(features, field_id=field.field_id, field_area_ha=field.area_hectares)
    scenarios = engine.simulate_what_if_analysis(
        features=features,
        field_id=field.field_id,
        field_area_ha=field.area_hectares,
        custom_rainfall_shifts=custom_rain,
        custom_temp_shifts=custom_temp,
    )

    return schemas.WhatIfSensitivityResponse(
        field_id=field.field_id,
        crop_type=features.crop_type,
        baseline_yield_t_per_ha=baseline.predicted_yield_t_per_ha,
        baseline_tonnage=baseline.total_tonnage_p50,
        scenarios=[
            schemas.WhatIfScenarioOut(
                scenario_name=s.scenario_name,
                description=s.description,
                rainfall_shift_pct=s.rainfall_shift_pct,
                temperature_shift_c=s.temperature_shift_c,
                predicted_yield_t_per_ha=s.predicted_yield_t_per_ha,
                delta_yield_t_per_ha=s.delta_yield_t_per_ha,
                pct_yield_change=s.pct_yield_change,
                total_field_tonnage=s.total_field_tonnage,
            )
            for s in scenarios
        ],
    )

