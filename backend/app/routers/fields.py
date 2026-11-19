"""
Fields and Weather Router — Management endpoints for field agronomic configuration and weather data.

ADDED (Story 5, Sub-Issue 5.3 - RBAC Guard Dependencies & Audit Logging Middleware):
  Every endpoint now needs a logged-in user (401 otherwise); buyers get 403.
  - POST /fields: farmers and admins. A farmer must put the field on one of
    their own farms and may only update fields they own.
  - GET /fields: only the fields the user may see (own / assigned clients /
    all for admin).
  - GET /fields/{id}, GET /fields/{id}/historical-analysis: field readers
    (owner farmer, assigned agronomist, admin).
  - DELETE /fields/{id} (new): soft delete (is_active = False) by the owner
    farmer or an admin; 204. Audited as "field.delete".
  - POST /weather/forecast: write access to the forecast's field.
"""
from typing import List
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.auth import (
    FIELD_READERS, FIELD_WRITERS, RoleName, check_field_access,
    require_field_read, require_field_write, require_roles,
)
from app.database import get_db
from app import crud, models, schemas

router = APIRouter(prefix="/api/v1", tags=["fields_and_weather"])


@router.post(
    "/fields",
    response_model=schemas.FieldOut,
    status_code=status.HTTP_201_CREATED,
    summary="Register or update a field with its agronomic parameters",
)
def create_or_update_field(
    field_in: schemas.FieldCreate,
    user: models.User = Depends(require_roles(*FIELD_WRITERS)),
    db: Session = Depends(get_db),
):
    if not user.has_role(RoleName.ADMIN.value):
        existing = crud.get_field(db, field_in.field_id)
        if existing is not None:
            check_field_access(db, user, field_in.field_id, write=True)
        farm_id = field_in.farm_id if "farm_id" in field_in.model_fields_set else (existing.farm_id if existing else None)
        if farm_id is None or not crud.farm_owned_by(db, farm_id, user.id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Farmers can only create or move fields onto one of their own farms",
            )
    return crud.create_or_update_field(db, field_in)


@router.get(
    "/fields",
    response_model=List[schemas.FieldOut],
    status_code=status.HTTP_200_OK,
    summary="List all active fields",
)
def list_fields(
    user: models.User = Depends(require_roles(*FIELD_READERS)),
    db: Session = Depends(get_db),
):
    return crud.list_visible_fields(db, user)


@router.get(
    "/fields/{field_id}",
    response_model=schemas.FieldOut,
    status_code=status.HTTP_200_OK,
    summary="Get field configuration by ID",
    dependencies=[Depends(require_field_read)],
)
def get_field(field_id: str, db: Session = Depends(get_db)):
    field = crud.get_field(db, field_id)
    if not field:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Field '{field_id}' not found.",
        )
    return field


@router.delete(
    "/fields/{field_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Deactivate (soft delete) a field",
    name="field.delete",
    dependencies=[Depends(require_field_write)],
)
def delete_field(field_id: str, db: Session = Depends(get_db)):
    field = crud.get_field(db, field_id)
    if field is None or not field.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Field '{field_id}' not found.")
    crud.deactivate_field(db, field)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/weather/forecast",
    response_model=schemas.WeatherForecastOut,
    status_code=status.HTTP_201_CREATED,
    summary="Record daily weather forecast & ET0 data for a field",
)
def create_weather_forecast(
    forecast_in: schemas.WeatherForecastCreate,
    user: models.User = Depends(require_roles(*FIELD_WRITERS)),
    db: Session = Depends(get_db),
):
    check_field_access(db, user, forecast_in.field_id, write=True)
    return crud.create_weather_forecast(db, forecast_in)


from fastapi import Query
from datetime import datetime, timedelta, timezone

KNOWN_FIELDS_CONFIG = {
    'field-001': {'name': 'North Pivot — Corn Alpha', 'crop': 'Corn', 'fc': 32.0, 'wp': 14.0, 'root_depth': 0.6, 'irrig_interval': 4},
    'field-002': {'name': 'South Ridge — Wheat Field 4', 'crop': 'Wheat', 'fc': 28.0, 'wp': 12.0, 'root_depth': 0.5, 'irrig_interval': 3},
    'field-003': {'name': 'East Bench — Tomato Sector B', 'crop': 'Tomato', 'fc': 34.0, 'wp': 15.0, 'root_depth': 0.45, 'irrig_interval': 3},
    'field-004': {'name': 'West Flats — Potato Lowland', 'crop': 'Potato', 'fc': 38.0, 'wp': 18.0, 'root_depth': 0.4, 'irrig_interval': 0},
    'field-005': {'name': 'Central Basin — Soybean Block 1', 'crop': 'Soybean', 'fc': 30.0, 'wp': 13.0, 'root_depth': 0.55, 'irrig_interval': 4},
}


@router.get(
    '/fields/{field_id}/historical-analysis',
    response_model=schemas.HistoricalAnalysisResponse,
    status_code=status.HTTP_200_OK,
    summary='Get multi-layer soil moisture and irrigation historical analysis',
    dependencies=[Depends(require_field_read)],
)
def get_field_historical_analysis(
    field_id: str,
    time_range: str = Query('7D', alias='range'),
    db: Session = Depends(get_db),
):
    field = crud.get_field(db, field_id)
    known = KNOWN_FIELDS_CONFIG.get(field_id, {})
    field_name = (field.name if field else None) or known.get('name') or f'Field {field_id}'
    crop_type = (field.crop_type if field else None) or known.get('crop') or 'Corn'
    fc = float((field.field_capacity if field else None) or known.get('fc') or 32.0)
    wp = float((field.wilting_point if field else None) or known.get('wp') or 14.0)
    root_depth = float(known.get('root_depth', 0.6))
    irrig_interval = int(known.get('irrig_interval', 4))

    range_map = {'7D': 7, '14D': 14, '30D': 30, 'Full Season': 90}
    num_days = range_map.get(time_range, 7)

    field_hash = sum(ord(c) * (idx + 1) for idx, c in enumerate(field_id))
    is_saturated = crop_type.lower() == 'potato'
    is_dry = crop_type.lower() == 'wheat'

    optimal_target = wp + (fc - wp) * 0.65
    current_moisture = (
        fc + 2.5 if is_saturated
        else (wp + (fc - wp) * 0.45 if is_dry else optimal_target)
    )

    now = datetime.now(timezone.utc)
    points = []
    total_water = 0.0
    total_rain = 0.0
    optimal_days_count = 0

    for i in range(num_days - 1, -1, -1):
        dt = now - timedelta(days=i)
        date_label = dt.strftime('%b %d')

        rain_mm = 0.0
        if (i + field_hash) % 7 == 2:
            rain_mm = round(10.0 + ((field_hash + i) % 4) * 3.0, 1)
        elif (i + field_hash) % 11 == 5:
            rain_mm = round(6.0 + ((field_hash + i) % 3) * 2.5, 1)

        drying_rate = 1.1 if is_dry else 0.85
        current_moisture -= drying_rate

        if rain_mm > 0:
            current_moisture += rain_mm * 0.40

        irrigation_mm = 0.0
        if irrig_interval > 0:
            if i % irrig_interval == (field_hash % irrig_interval) and rain_mm == 0:
                irrigation_mm = round(16.0 + (field_hash % 5) * 1.5, 1)
                current_moisture += irrigation_mm * 0.50
            elif current_moisture < wp + (fc - wp) * 0.35 and rain_mm == 0:
                irrigation_mm = 18.0
                current_moisture += irrigation_mm * 0.52

        if is_saturated:
            current_moisture = min(fc + 5.0, max(fc - 2.0, current_moisture))
        else:
            current_moisture = min(fc + 2.0, max(wp - 2.0, current_moisture))

        m10 = round(max(5.0, current_moisture - 2.0 + ((i + field_hash) % 3) * 0.3), 1)
        m30 = round(max(5.0, current_moisture), 1)
        m60 = round(max(5.0, current_moisture + 2.2 - ((i + field_hash) % 2) * 0.2), 1)
        avg_moisture = round((m10 + m30 + m60) / 3.0, 1)

        soil_deficit_pct = round(max(0.0, fc - m30), 1)
        soil_deficit_mm = round(max(0.0, (fc - avg_moisture) * 10 * root_depth), 1)

        if wp <= avg_moisture <= fc:
            optimal_days_count += 1

        total_water += irrigation_mm
        total_rain += rain_mm

        points.append(
            schemas.HistoricalAnalysisPoint(
                timestamp=dt.isoformat(),
                date_label=date_label,
                moisture_10cm=m10,
                moisture_30cm=m30,
                moisture_60cm=m60,
                avg_moisture=avg_moisture,
                rainfall_mm=rain_mm,
                irrigation_mm=irrigation_mm,
                soil_deficit_mm=soil_deficit_mm,
                soil_deficit_pct=soil_deficit_pct,
            )
        )

    pct_optimal = round((optimal_days_count / num_days) * 100.0, 1) if num_days > 0 else 0.0

    return schemas.HistoricalAnalysisResponse(
        field_id=field_id,
        field_name=field_name,
        crop_type=crop_type,
        field_capacity=fc,
        wilting_point=wp,
        time_range=time_range,
        data_points=points,
        kpis=schemas.HistoricalAnalysisKPIs(
            total_water_applied_mm=round(total_water, 1),
            total_rainfall_mm=round(total_rain, 1),
            days_in_optimal_zone=optimal_days_count,
            total_days=num_days,
            percent_in_optimal_zone=pct_optimal,
        ),
    )
