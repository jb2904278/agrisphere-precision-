"""
Sub-Issue 3.3 — Detailed Automated Batch Pipeline Tests.

Tests:
1. Daily batch scoring completes for 100 fields in under 30 seconds.
2. Inactive fields (is_active=False) are properly skipped.
3. Diverse mix of crops, growth stages, and weather situations correctly handled.
4. Empty database gracefully handled without errors.
"""
import time
from datetime import datetime, timezone
import pytest

from app.models import Field, WeatherForecast, TelemetryReading, IrrigationRecommendation
from app.services.batch_pipeline import run_daily_batch_scoring


def test_batch_scoring_skips_inactive_fields(db_session):
    """Ensures inactive fields are not scored in daily automated batch."""
    now = datetime.now(timezone.utc)
    active_field = Field(
        field_id="active-field-1",
        name="Active Field",
        area_hectares=2.0,
        crop_type="corn",
        is_active=True,
    )
    inactive_field = Field(
        field_id="inactive-field-2",
        name="Inactive Field",
        area_hectares=3.0,
        crop_type="wheat",
        is_active=False,
    )
    db_session.add_all([active_field, inactive_field])
    db_session.commit()

    resp = run_daily_batch_scoring(db_session, timestamp=now)
    assert resp.fields_processed == 1
    assert resp.recommendations_generated == 1

    # Check database records
    recs = db_session.query(IrrigationRecommendation).all()
    assert len(recs) == 1
    assert recs[0].field_id == "active-field-1"


def test_batch_scoring_empty_database(db_session):
    """Graceful zero-result handling when no fields exist."""
    resp = run_daily_batch_scoring(db_session)
    assert resp.fields_processed == 0
    assert resp.recommendations_generated == 0
    assert resp.irrigate_count == 0
    assert resp.do_not_irrigate_count == 0
    assert resp.duration_seconds >= 0.0


def test_batch_scoring_performance_and_distribution(db_session):
    """
    Criterion 4:
    Benchmark test validating that 100 fields with mixed crops and sensors
    complete in under 30 seconds with expected decision distribution.
    """
    now = datetime.now(timezone.utc)
    crops = ["corn", "wheat", "tomato", "potato", "soybean"]
    stages = ["initial", "development", "mid_season", "late_season"]

    fields = []
    telemetry = []
    weather = []

    for i in range(100):
        fid = f"perf-field-{i:03d}"
        fields.append(
            Field(
                field_id=fid,
                name=f"Performance Field {i}",
                area_hectares=1.0 + (i % 10) * 0.5,
                crop_type=crops[i % len(crops)],
                growth_stage=stages[i % len(stages)],
                field_capacity=32.0,
                wilting_point=14.0,
                root_depth_m=0.6,
                is_active=True,
            )
        )
        # Alternate wet / dry conditions
        moisture = 28.0 if i % 2 == 0 else 14.5
        telemetry.append(
            TelemetryReading(
                device_id=f"perf-probe-{i:03d}",
                field_id=fid,
                timestamp=now,
                moisture_10cm=moisture,
                moisture_30cm=moisture,
                moisture_60cm=moisture,
            )
        )
        weather.append(
            WeatherForecast(
                field_id=fid,
                forecast_date=now,
                et0_mm=5.0,
                rainfall_mm_24h=20.0 if i % 5 == 0 else 0.0,
                rain_prob_24h=90.0 if i % 5 == 0 else 10.0,
            )
        )

    db_session.bulk_save_objects(fields)
    db_session.bulk_save_objects(telemetry)
    db_session.bulk_save_objects(weather)
    db_session.commit()

    start = time.perf_counter()
    resp = run_daily_batch_scoring(db_session, timestamp=now)
    elapsed = time.perf_counter() - start

    assert resp.fields_processed == 100
    assert resp.recommendations_generated == 100
    assert resp.irrigate_count > 0
    assert resp.do_not_irrigate_count > 0
    assert elapsed < 30.0, f"Execution took {elapsed:.2f}s, expected < 30s"
