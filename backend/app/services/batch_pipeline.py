"""
Sub-Issue 3.3 — Automated Daily Batch Scoring Cron Pipeline.

Acceptance Criteria:
- Platform runs daily automated scoring at 04:00 AM computing irrigation recommendation
  for each active field.
- Completes for 100 test fields in under 30 seconds.
- High-throughput execution using batch querying and bulk database writes.
"""
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.models import Field, WeatherForecast, TelemetryReading, IrrigationRecommendation
from app.services.recommendation_engine import compute_irrigation_recommendation
from app.schemas import BatchScoringResponse


def run_daily_batch_scoring(
    db: Session,
    timestamp: Optional[datetime] = None,
) -> BatchScoringResponse:
    """
    Executes the automated daily scoring pipeline across all active fields.
    Optimized for high throughput to easily process hundreds of fields in seconds.
    """
    start_time = time.perf_counter()
    run_timestamp = timestamp or datetime.now(timezone.utc)

    # 1. Fetch all active fields
    active_fields: List[Field] = (
        db.query(Field)
        .filter(Field.is_active == True)
        .all()
    )

    if not active_fields:
        elapsed = time.perf_counter() - start_time
        return BatchScoringResponse(
            fields_processed=0,
            recommendations_generated=0,
            irrigate_count=0,
            do_not_irrigate_count=0,
            duration_seconds=round(elapsed, 4),
            timestamp=run_timestamp,
        )

    field_ids = [f.field_id for f in active_fields]

    # 2. Optimized retrieval of latest telemetry readings
    # Query latest reading for active fields
    # In SQLite/Postgres, we can fetch latest per field
    latest_telemetry_map: Dict[str, TelemetryReading] = {}
    readings = (
        db.query(TelemetryReading)
        .filter(TelemetryReading.field_id.in_(field_ids))
        .order_by(TelemetryReading.field_id, desc(TelemetryReading.timestamp))
        .all()
    )
    for r in readings:
        if r.field_id not in latest_telemetry_map:
            latest_telemetry_map[r.field_id] = r

    # 3. Optimized retrieval of latest weather forecasts
    latest_weather_map: Dict[str, WeatherForecast] = {}
    forecasts = (
        db.query(WeatherForecast)
        .filter(WeatherForecast.field_id.in_(field_ids))
        .order_by(WeatherForecast.field_id, desc(WeatherForecast.forecast_date))
        .all()
    )
    for w in forecasts:
        if w.field_id not in latest_weather_map:
            latest_weather_map[w.field_id] = w

    # 4. Compute recommendations
    recommendation_records: List[IrrigationRecommendation] = []
    irrigate_count = 0
    do_not_irrigate_count = 0

    for field in active_fields:
        telemetry = latest_telemetry_map.get(field.field_id)
        weather = latest_weather_map.get(field.field_id)

        rec = compute_irrigation_recommendation(
            field=field,
            telemetry=telemetry,
            weather=weather,
        )

        if rec.action == "IRRIGATE":
            irrigate_count += 1
        else:
            do_not_irrigate_count += 1

        db_rec = IrrigationRecommendation(
            field_id=field.field_id,
            timestamp=run_timestamp,
            action=rec.action,
            recommended_depth_mm=rec.recommended_depth_mm,
            recommended_volume_liters=rec.recommended_volume_liters,
            pump_runtime_hours=rec.pump_runtime_hours,
            explanation_root_depletion_dr=rec.explanation_root_depletion_dr,
            explanation_today_etc=rec.explanation_today_etc,
            explanation_forecast_rain_credit=rec.explanation_forecast_rain_credit,
            explanation_net_water_need=rec.explanation_net_water_need,
            explanation_summary=rec.explanation_summary,
            is_fallback=rec.is_fallback,
        )
        recommendation_records.append(db_rec)

    # 5. Bulk insert recommendations for maximum performance
    db.bulk_save_objects(recommendation_records)
    db.commit()

    duration = time.perf_counter() - start_time

    return BatchScoringResponse(
        fields_processed=len(active_fields),
        recommendations_generated=len(recommendation_records),
        irrigate_count=irrigate_count,
        do_not_irrigate_count=do_not_irrigate_count,
        duration_seconds=round(duration, 4),
        timestamp=run_timestamp,
    )


if __name__ == "__main__":
    from app.database import SessionLocal
    db = SessionLocal()
    try:
        res = run_daily_batch_scoring(db)
        print(f"[04:00 AM Cron] Processed {res.fields_processed} fields in {res.duration_seconds}s: "
              f"{res.irrigate_count} IRRIGATE, {res.do_not_irrigate_count} DO_NOT_IRRIGATE")
    finally:
        db.close()
