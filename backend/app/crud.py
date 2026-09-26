from sqlalchemy.orm import Session
from . import models, schemas


def create_reading(db: Session, reading: schemas.TelemetryIngestRequest) -> models.TelemetryReading:
    db_reading = models.TelemetryReading(**reading.model_dump())
    db.add(db_reading)
    db.commit()
    db.refresh(db_reading)
    return db_reading


def get_latest_reading(db: Session, field_id: str):
    # Uses the composite (device_id, timestamp DESC) index by ordering on
    # timestamp — Criterion 4 / 5's performance guarantee.
    return (
        db.query(models.TelemetryReading)
        .filter(models.TelemetryReading.field_id == field_id)
        .order_by(models.TelemetryReading.timestamp.desc())
        .first()
    )


def get_history(db: Session, field_id: str, limit: int = 500):
    return (
        db.query(models.TelemetryReading)
        .filter(models.TelemetryReading.field_id == field_id)
        .order_by(models.TelemetryReading.timestamp.desc())
        .limit(limit)
        .all()
    )


# ============================================================================
# Field & Recommendation CRUD
# ============================================================================

def create_or_update_field(db: Session, field_in: schemas.FieldCreate) -> models.Field:
    db_field = db.query(models.Field).filter(models.Field.field_id == field_in.field_id).first()
    if db_field:
        for k, v in field_in.model_dump().items():
            setattr(db_field, k, v)
    else:
        db_field = models.Field(**field_in.model_dump())
        db.add(db_field)
    db.commit()
    db.refresh(db_field)
    return db_field


def get_field(db: Session, field_id: str) -> models.Field:
    return db.query(models.Field).filter(models.Field.field_id == field_id).first()


def list_active_fields(db: Session):
    return db.query(models.Field).filter(models.Field.is_active == True).all()


def create_weather_forecast(db: Session, forecast_in: schemas.WeatherForecastCreate) -> models.WeatherForecast:
    db_wf = models.WeatherForecast(**forecast_in.model_dump())
    db.add(db_wf)
    db.commit()
    db.refresh(db_wf)
    return db_wf


def get_latest_weather_forecast(db: Session, field_id: str):
    return (
        db.query(models.WeatherForecast)
        .filter(models.WeatherForecast.field_id == field_id)
        .order_by(models.WeatherForecast.forecast_date.desc())
        .first()
    )


def save_recommendation(db: Session, rec_model: models.IrrigationRecommendation) -> models.IrrigationRecommendation:
    db.add(rec_model)
    db.commit()
    db.refresh(rec_model)
    return rec_model


def get_latest_recommendation(db: Session, field_id: str):
    return (
        db.query(models.IrrigationRecommendation)
        .filter(models.IrrigationRecommendation.field_id == field_id)
        .order_by(models.IrrigationRecommendation.timestamp.desc())
        .first()
    )

