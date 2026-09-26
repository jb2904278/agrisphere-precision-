"""
Fields and Weather Router — Management endpoints for field agronomic configuration and weather data.
"""
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app import crud, schemas

router = APIRouter(prefix="/api/v1", tags=["fields_and_weather"])


@router.post(
    "/fields",
    response_model=schemas.FieldOut,
    status_code=status.HTTP_201_CREATED,
    summary="Register or update a field with its agronomic parameters",
)
def create_or_update_field(field_in: schemas.FieldCreate, db: Session = Depends(get_db)):
    return crud.create_or_update_field(db, field_in)


@router.get(
    "/fields",
    response_model=List[schemas.FieldOut],
    status_code=status.HTTP_200_OK,
    summary="List all active fields",
)
def list_fields(db: Session = Depends(get_db)):
    return crud.list_active_fields(db)


@router.get(
    "/fields/{field_id}",
    response_model=schemas.FieldOut,
    status_code=status.HTTP_200_OK,
    summary="Get field configuration by ID",
)
def get_field(field_id: str, db: Session = Depends(get_db)):
    field = crud.get_field(db, field_id)
    if not field:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Field '{field_id}' not found.",
        )
    return field


@router.post(
    "/weather/forecast",
    response_model=schemas.WeatherForecastOut,
    status_code=status.HTTP_201_CREATED,
    summary="Record daily weather forecast & ET0 data for a field",
)
def create_weather_forecast(forecast_in: schemas.WeatherForecastCreate, db: Session = Depends(get_db)):
    return crud.create_weather_forecast(db, forecast_in)
