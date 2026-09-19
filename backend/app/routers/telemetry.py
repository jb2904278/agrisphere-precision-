"""
Sub-Issue 1.2 — POST /api/v1/telemetry/ingest
Sub-Issue 1.3 — GET latest / GET history retrieval endpoints
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import schemas, crud, models
from ..database import get_db
from ..auth import verify_bearer_token

router = APIRouter(prefix="/api/v1", tags=["telemetry"])


@router.post("/telemetry/ingest", status_code=status.HTTP_202_ACCEPTED)
def ingest_telemetry(
    payload: schemas.TelemetryIngestRequest,
    device: models.SensorDevice = Depends(verify_bearer_token),
    db: Session = Depends(get_db),
):
    """
    Criterion 1: `verify_bearer_token` runs first as a FastAPI dependency —
    if the token is missing/invalid, this function body never executes and
    the client gets a 401.

    Criterion 3: `payload: schemas.TelemetryIngestRequest` runs Pydantic
    validation before this function body executes — an out-of-range value
    triggers an automatic 422, again before our code runs.

    Criterion 5: this function does the minimum possible work (one INSERT,
    no synchronous downstream calls) to stay under the 100ms budget.
    """
    if payload.device_id != device.device_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer token does not match the device_id in the payload",
        )

    crud.create_reading(db, payload)
    return {"status": "accepted"}


@router.get("/fields/{field_id}/telemetry/latest", response_model=schemas.TelemetryReadingOut)
def latest_telemetry(field_id: str, db: Session = Depends(get_db)):
    reading = crud.get_latest_reading(db, field_id)
    if reading is None:
        raise HTTPException(status_code=404, detail="No readings found for this field")
    return reading


@router.get("/fields/{field_id}/telemetry/history", response_model=list[schemas.TelemetryReadingOut])
def telemetry_history(field_id: str, limit: int = 500, db: Session = Depends(get_db)):
    return crud.get_history(db, field_id, limit)
