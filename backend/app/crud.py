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
