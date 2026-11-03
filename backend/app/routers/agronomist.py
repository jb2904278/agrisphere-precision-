"""
ADDED (Story 14, Sub-Issue 14.2 - Agronomist Portfolio):
  GET /api/v1/agronomist/portfolio
  - Auth: user bearer token; 401 without a valid token, 403 if the user is
    not an agronomist.
  - Returns every active field of the agronomist's actively assigned client
    farmers, each with a live Urgency Score (app/services/urgency_score.py)
    computed from the newest telemetry, forecast and inspection note.
  - Sorted by urgency_score descending (ties: field_id ascending, so the
    order is stable); rank starts at 1. No assigned clients -> empty list.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import crud, models, schemas
from app.auth import require_agronomist
from app.database import get_db
from app.services.urgency_score import compute_urgency_score

router = APIRouter(prefix="/api/v1/agronomist", tags=["agronomist"])


@router.get(
    "/portfolio",
    response_model=schemas.PortfolioResponse,
    summary="Assigned client fields ranked by live Urgency Score",
)
def get_portfolio(
    agronomist: models.User = Depends(require_agronomist),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    rows = crud.list_assigned_fields(db, agronomist.id)
    field_ids = [f.field_id for f, _farm, _farmer in rows]

    readings = crud.latest_readings_by_field(db, field_ids)
    forecasts = crud.latest_forecasts_by_field(db, field_ids)
    notes = crud.latest_inspection_notes_by_field(db, field_ids)

    scored = []
    for field, farm, farmer in rows:
        result = compute_urgency_score(
            field=field,
            telemetry=readings.get(field.field_id),
            weather=forecasts.get(field.field_id),
            latest_note=notes.get(field.field_id),
            now=now,
        )
        scored.append((field, farm, farmer, result))

    scored.sort(key=lambda item: (-item[3].urgency_score, item[0].field_id))

    return schemas.PortfolioResponse(
        agronomist_user_id=agronomist.id,
        generated_at=now,
        total_fields=len(scored),
        fields=[
            schemas.PortfolioFieldOut(
                rank=rank,
                field_id=field.field_id,
                field_name=field.name,
                crop_type=field.crop_type,
                farm_id=farm.id,
                farm_name=farm.name,
                farmer_user_id=farmer.id,
                farmer_name=farmer.full_name,
                urgency_score=r.urgency_score,
                urgency_level=r.urgency_level,
                breakdown=schemas.UrgencyBreakdownOut(
                    water_stress=r.water_stress,
                    crop_health=r.crop_health,
                    data_risk=r.data_risk,
                ),
                recommended_action=r.recommended_action,
                net_water_need_mm=r.net_water_need_mm,
                current_moisture_pct=r.current_moisture_pct,
                latest_reading_at=r.latest_reading_at,
                latest_inspection_at=r.latest_inspection_at,
                reasons=r.reasons,
            )
            for rank, (field, farm, farmer, r) in enumerate(scored, start=1)
        ],
    )
