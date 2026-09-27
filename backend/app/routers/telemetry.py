"""
Sub-Issue 1.2 — POST /api/v1/telemetry/ingest
Sub-Issue 1.3 — GET latest / GET history retrieval endpoints

FIXES (Story 1 audit):
  - [Fix #4] Ingest accepts one packet OR a JSON array of up to 500 packets
    and stores them with a single batch INSERT. Every packet must match the
    token's device_id (401) and that device's registered field_id (403).
  - [Fix #7] GET latest/history now require a device bearer token for the
    requested field (401 without a valid token, 403 for another field's token).
  - [Fix #5] GET history takes optional `start` / `end` timestamps
    (timezone-aware, ISO 8601); start after end returns 422.
  - [Fix #6] GET history takes `aggregation=raw|hourly|daily`; hourly/daily
    return averaged rollup buckets instead of individual readings.
"""
from datetime import timezone
from typing import Literal, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from pydantic import AwareDatetime
from sqlalchemy.orm import Session

from .. import schemas, crud, models
from ..database import get_db
from ..auth import verify_bearer_token, require_field_access

router = APIRouter(prefix="/api/v1", tags=["telemetry"])


@router.post(
    "/telemetry/ingest",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=schemas.TelemetryIngestAccepted,
)
def ingest_telemetry(
    payload: schemas.TelemetryIngestBatch = Body(...),
    device: models.SensorDevice = Depends(verify_bearer_token),
    db: Session = Depends(get_db),
):
    """
    Criterion 1: `verify_bearer_token` runs first as a FastAPI dependency —
    if the token is missing/invalid, this function body never executes and
    the client gets a 401.

    Criterion 3: `payload` runs Pydantic validation before this function
    body executes — an out-of-range value triggers an automatic 422, again
    before our code runs.

    Criterion 5: this function does the minimum possible work (one batch
    INSERT, no synchronous downstream calls) to stay under the 100ms budget.
    """
    readings = payload if isinstance(payload, list) else [payload]

    for reading in readings:
        if reading.device_id != device.device_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Bearer token does not match the device_id in the payload",
            )
        if reading.field_id != device.field_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Device '{device.device_id}' is not registered to field '{reading.field_id}'",
            )

    crud.create_readings(db, readings)
    return {"status": "accepted", "received": len(readings)}


@router.get(
    "/fields/{field_id}/telemetry/latest",
    response_model=schemas.TelemetryReadingOut,
    dependencies=[Depends(require_field_access)],
)
def latest_telemetry(field_id: str, db: Session = Depends(get_db)):
    reading = crud.get_latest_reading(db, field_id)
    if reading is None:
        raise HTTPException(status_code=404, detail="No readings found for this field")
    return reading


@router.get(
    "/fields/{field_id}/telemetry/history",
    response_model=schemas.TelemetryHistoryOut,
    dependencies=[Depends(require_field_access)],
)
def telemetry_history(
    field_id: str,
    start: Optional[AwareDatetime] = Query(None, description="Inclusive range start (ISO 8601 with timezone)"),
    end: Optional[AwareDatetime] = Query(None, description="Inclusive range end (ISO 8601 with timezone)"),
    aggregation: Literal["raw", "hourly", "daily"] = Query("raw"),
    limit: int = Query(500, ge=1, le=5000),
    db: Session = Depends(get_db),
):
    # Stored timestamps are UTC (see schemas.TelemetryIngestRequest)
    start = start.astimezone(timezone.utc) if start else None
    end = end.astimezone(timezone.utc) if end else None
    if start and end and start > end:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="`start` must be earlier than or equal to `end`",
        )

    result = {"field_id": field_id, "aggregation": aggregation, "start": start, "end": end}
    if aggregation == "raw":
        result["readings"] = crud.get_history(db, field_id, start, end, limit)
    else:
        result["buckets"] = crud.get_history_buckets(db, field_id, aggregation, start, end, limit)
    return result
