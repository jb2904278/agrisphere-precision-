"""
Story 11 Router — API endpoints for Sensor Telemetry Anomaly Detection,
Health Status, Troubleshooting Diagnostics, and Hardware Quarantine.

ADDED (Story 5, Sub-Issue 5.3 - RBAC Guard Dependencies & Audit Logging Middleware):
  Every endpoint needs a logged-in user (401 otherwise) and the right role
  (403 otherwise, e.g. buyers). Reads: owner farmer, assigned agronomist or
  admin. Writes: owner farmer or admin. Fleet-wide tools: admin only.
  Guards: require_admin, require_device_read, require_device_write, require_field_read (app/auth.py).
"""

from app.auth import require_admin, require_device_read, require_device_write, require_field_read
from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app import crud, models, schemas
from app.services.anomaly_detector import assess_telemetry_reading, evaluate_battery
from app.services.synthetic_telemetry_generator import run_anomaly_benchmark_suite

router = APIRouter(prefix="/api/v1", tags=["sensor-anomalies"])


@router.get(
    "/devices/{device_id}/health",
    dependencies=[Depends(require_device_read)],
    response_model=schemas.SensorHealthStatusOut,
    summary="Get sensor health index, battery lifetime estimate, and quarantine status",
)
def get_device_health(device_id: str, db: Session = Depends(get_db)):
    device = crud.get_device_by_id(db, device_id)
    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device '{device_id}' does not exist.",
        )

    # Fetch recent readings to compute live health assessment
    recent_readings = crud.get_recent_readings_for_device(db, device_id, limit=30)
    latest_reading = recent_readings[-1] if recent_readings else None

    if latest_reading:
        reading_dict = {
            "timestamp": latest_reading.timestamp,
            "moisture_10cm": latest_reading.moisture_10cm,
            "moisture_30cm": latest_reading.moisture_30cm,
            "moisture_60cm": latest_reading.moisture_60cm,
            "battery_voltage": latest_reading.battery_voltage or 3.7,
        }
        history_dicts = [
            {
                "timestamp": r.timestamp,
                "moisture_10cm": r.moisture_10cm,
                "moisture_30cm": r.moisture_30cm,
                "moisture_60cm": r.moisture_60cm,
                "battery_voltage": r.battery_voltage or 3.7,
            }
            for r in recent_readings[:-1]
        ]
        voltage_history = [
            (r.timestamp, r.battery_voltage or 3.7) for r in recent_readings if r.battery_voltage is not None
        ]

        assessment = assess_telemetry_reading(
            device_id=device.device_id,
            field_id=device.field_id,
            current_reading=reading_dict,
            recent_history=history_dicts,
            voltage_history=voltage_history,
        )

        # Sync persisted state if updated
        if assessment.is_quarantined and not device.is_quarantined:
            crud.quarantine_device(db, device_id, assessment.quarantine_reason or "Automated Anomaly Quarantine")
        crud.update_device_health(
            db,
            device_id,
            assessment.health_index,
            assessment.battery_evaluation.status,
            assessment.battery_evaluation.estimated_days_remaining,
        )
    else:
        # Fallback evaluation based on stored device state
        battery_res = evaluate_battery(3.7)
        assessment = assess_telemetry_reading(
            device_id=device.device_id,
            field_id=device.field_id,
            current_reading={"battery_voltage": 3.7, "moisture_10cm": 25.0, "moisture_30cm": 28.0, "moisture_60cm": 30.0},
        )

    # Load recorded anomaly events from DB
    db_anomalies = crud.list_anomaly_events(db, device_id=device_id, limit=10)

    return schemas.SensorHealthStatusOut(
        device_id=device.device_id,
        field_id=device.field_id,
        timestamp=datetime.now(timezone.utc),
        health_index=device.health_index,
        status="QUARANTINED" if device.is_quarantined else assessment.status,
        battery_evaluation=schemas.BatteryEvaluationOut(
            current_voltage=assessment.battery_evaluation.current_voltage,
            status=device.battery_health_status,
            severity=assessment.battery_evaluation.severity,
            estimated_days_remaining=device.estimated_battery_days_remaining or assessment.battery_evaluation.estimated_days_remaining,
            discharge_rate_v_per_day=assessment.battery_evaluation.discharge_rate_v_per_day,
            is_critical=assessment.battery_evaluation.is_critical,
        ),
        anomalies=[schemas.SensorAnomalyEventOut.model_validate(a) for a in db_anomalies],
        is_quarantined=device.is_quarantined,
        quarantine_reason=device.quarantine_reason,
        diagnostic_summary=assessment.diagnostic_summary,
    )


@router.get(
    "/devices/{device_id}/anomalies",
    dependencies=[Depends(require_device_read)],
    response_model=List[schemas.SensorAnomalyEventOut],
    summary="Get recorded anomaly events and troubleshooting recommendations for a sensor",
)
def get_device_anomalies(
    device_id: str,
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    device = crud.get_device_by_id(db, device_id)
    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device '{device_id}' does not exist.",
        )
    return crud.list_anomaly_events(db, device_id=device_id, limit=limit)


@router.get(
    "/fields/{field_id}/sensor-health",
    dependencies=[Depends(require_field_read)],
    response_model=List[schemas.SensorDeviceHealthOut],
    summary="List health indices and quarantine statuses for all sensors in a field",
)
def get_field_sensor_health(field_id: str, db: Session = Depends(get_db)):
    devices = db.query(models.SensorDevice).filter(models.SensorDevice.field_id == field_id).all()
    return devices


@router.post(
    "/devices/{device_id}/quarantine",
    dependencies=[Depends(require_device_write)],
    response_model=schemas.QuarantineActionResponse,
    summary="Quarantine a sensor device due to hardware failure",
)
def quarantine_sensor(
    device_id: str,
    payload: schemas.QuarantineActionRequest,
    db: Session = Depends(get_db),
):
    device = crud.quarantine_device(db, device_id, payload.reason)
    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device '{device_id}' does not exist.",
        )
    return schemas.QuarantineActionResponse(
        device_id=device.device_id,
        is_quarantined=True,
        quarantine_reason=device.quarantine_reason,
        quarantined_at=device.quarantined_at,
        message=f"Device '{device_id}' has been quarantined. Recommendation engine will fall back to weather models.",
    )


@router.post(
    "/devices/{device_id}/unquarantine",
    dependencies=[Depends(require_device_write)],
    response_model=schemas.QuarantineActionResponse,
    summary="Unquarantine a sensor device after repair or replacement",
)
def unquarantine_sensor(device_id: str, db: Session = Depends(get_db)):
    device = crud.unquarantine_device(db, device_id)
    if not device:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Device '{device_id}' does not exist.",
        )
    return schemas.QuarantineActionResponse(
        device_id=device.device_id,
        is_quarantined=False,
        quarantine_reason=None,
        quarantined_at=None,
        message=f"Device '{device_id}' unquarantined successfully. Health index reset to 100%.",
    )


@router.post(
    "/telemetry/analyze",
    dependencies=[Depends(require_admin)],
    response_model=schemas.TelemetryAnalyzeResponse,
    summary="Analyze telemetry packet for anomalies and log detected events",
)
def analyze_telemetry_stream(
    payload: schemas.TelemetryAnalyzeRequest,
    db: Session = Depends(get_db),
):
    reading_dict = {
        "timestamp": payload.reading.timestamp,
        "moisture_10cm": payload.reading.moisture_10cm,
        "moisture_30cm": payload.reading.moisture_30cm,
        "moisture_60cm": payload.reading.moisture_60cm,
        "battery_voltage": payload.reading.battery_voltage,
    }
    history_dicts = [
        {
            "timestamp": h.timestamp,
            "moisture_10cm": h.moisture_10cm,
            "moisture_30cm": h.moisture_30cm,
            "moisture_60cm": h.moisture_60cm,
            "battery_voltage": h.battery_voltage,
        }
        for h in (payload.recent_history or [])
    ]

    assessment = assess_telemetry_reading(
        device_id=payload.device_id,
        field_id=payload.field_id,
        current_reading=reading_dict,
        recent_history=history_dicts,
    )

    # Persist detected anomaly events into database
    logged_events = []
    for a in assessment.anomalies:
        evt = models.SensorAnomalyEvent(
            device_id=payload.device_id,
            field_id=payload.field_id,
            timestamp=assessment.timestamp,
            anomaly_type=a.anomaly_type,
            severity=a.severity,
            metric_name=a.metric_name,
            observed_value=a.observed_value,
            expected_baseline=a.expected_baseline,
            z_score=a.z_score,
            details=a.details,
            troubleshooting_recommendation=a.troubleshooting_recommendation,
        )
        saved = crud.create_anomaly_event(db, evt)
        logged_events.append(schemas.SensorAnomalyEventOut.model_validate(saved))

    # Auto-quarantine device if critical anomaly detected
    if assessment.is_quarantined:
        crud.quarantine_device(db, payload.device_id, assessment.quarantine_reason or "Automated Anomaly Detection")

    return schemas.TelemetryAnalyzeResponse(
        device_id=payload.device_id,
        field_id=payload.field_id,
        health_index=assessment.health_index,
        status=assessment.status,
        is_quarantined=assessment.is_quarantined,
        anomalies_detected=len(assessment.anomalies),
        anomalies=logged_events,
        diagnostic_summary=assessment.diagnostic_summary,
    )


@router.get(
    "/anomalies/benchmark",
    dependencies=[Depends(require_admin)],
    summary="Execute synthetic corrupted telemetry benchmark suite (Precision > 95% verification)",
)
def run_benchmark():
    """Runs Sub-Issue 11.4 synthetic benchmark suite."""
    return run_anomaly_benchmark_suite(total_hours=72)
