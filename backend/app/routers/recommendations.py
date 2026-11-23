"""
Recommendation Router — API endpoints for daily automated irrigation recommendations.

ADDED (Story 5, Sub-Issue 5.3 - RBAC Guard Dependencies & Audit Logging Middleware):
  Every endpoint needs a logged-in user (401 otherwise) and the right role
  (403 otherwise, e.g. buyers). Reads: owner farmer, assigned agronomist or
  admin. Writes: owner farmer or admin. Fleet-wide tools: admin only.
  Guards: require_admin, require_field_read, require_field_write (app/auth.py).
"""
from app.auth import require_admin, require_field_read, require_field_write
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app import crud, models, schemas
from app.services.recommendation_engine import compute_irrigation_recommendation
from app.services.batch_pipeline import run_daily_batch_scoring

router = APIRouter(prefix="/api/v1", tags=["recommendations"])


@router.get(
    "/fields/{field_id}/recommendations/latest",
    dependencies=[Depends(require_field_read)],
    response_model=schemas.RecommendationOut,
    status_code=status.HTTP_200_OK,
    summary="Get latest irrigation recommendation for a field",
)
def get_latest_recommendation(field_id: str, db: Session = Depends(get_db)):
    rec = crud.get_latest_recommendation(db, field_id)
    if not rec:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No recommendation found for field '{field_id}'. Run batch scoring or generate one.",
        )
    return rec


@router.post(
    "/fields/{field_id}/recommendations/generate",
    dependencies=[Depends(require_field_write)],
    response_model=schemas.RecommendationOut,
    status_code=status.HTTP_201_CREATED,
    summary="Generate on-demand irrigation recommendation with scientific explanation",
)
def generate_recommendation_for_field(
    field_id: str,
    payload: schemas.RecommendationGenerateRequest = schemas.RecommendationGenerateRequest(),
    db: Session = Depends(get_db),
):
    field = crud.get_field(db, field_id)
    if not field:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Field '{field_id}' does not exist.",
        )

    telemetry = crud.get_latest_reading(db, field_id)
    weather = crud.get_latest_weather_forecast(db, field_id)

    rec_result = compute_irrigation_recommendation(
        field=field,
        telemetry=telemetry,
        weather=weather,
        soil_moisture_override=payload.soil_moisture_override,
        et0_override=payload.et0_override,
        rainfall_24h_override=payload.rainfall_24h_override,
        rain_prob_24h_override=payload.rain_prob_24h_override,
    )

    rec_model = models.IrrigationRecommendation(
        field_id=field.field_id,
        timestamp=datetime.now(timezone.utc),
        action=rec_result.action,
        recommended_depth_mm=rec_result.recommended_depth_mm,
        recommended_volume_liters=rec_result.recommended_volume_liters,
        pump_runtime_hours=rec_result.pump_runtime_hours,
        explanation_root_depletion_dr=rec_result.explanation_root_depletion_dr,
        explanation_today_etc=rec_result.explanation_today_etc,
        explanation_forecast_rain_credit=rec_result.explanation_forecast_rain_credit,
        explanation_net_water_need=rec_result.explanation_net_water_need,
        explanation_summary=rec_result.explanation_summary,
        is_fallback=rec_result.is_fallback,
    )

    saved_rec = crud.save_recommendation(db, rec_model)
    return saved_rec


@router.post(
    "/recommendations/batch-run",
    dependencies=[Depends(require_admin)],
    response_model=schemas.BatchScoringResponse,
    status_code=status.HTTP_200_OK,
    summary="Execute daily automated batch scoring pipeline across all active fields",
)
def run_batch_scoring(db: Session = Depends(get_db)):
    return run_daily_batch_scoring(db)
