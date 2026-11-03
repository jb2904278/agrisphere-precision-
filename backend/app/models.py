"""
Sub-Issue 1.1 — PostgreSQL time-series schema.

FIXES (Story 1 audit):
  - [Fix #3] telemetry_readings now uses a COMPOSITE PRIMARY KEY
    (device_id, timestamp) instead of a surrogate `id` column. One probe can
    only report one reading per instant, so a retried packet is a duplicate
    and is ignored at insert time (see crud.create_readings).
  - [Fix #2] Added the (field_id, timestamp DESC) B-tree index required by
    Sub-Issue 1.1. The latest/history endpoints filter by field_id, so this
    is the index they actually use. The redundant single-column field_id
    index was removed.
  - [Optional fix] sensor_devices.token_expires_at (nullable) lets a probe's
    bearer token expire; NULL means "never expires".
  The matching schema change for existing databases is migration 0003.

ADDED (Story 12, Sub-Issue 12.1):
  - CropSeason / crop_seasons: one row per planting cycle on a field
    (crop_type, planting_date, expected_harvest_date, status), with a
    foreign key to fields.field_id.
  - Unique PARTIAL index ux_crop_seasons_one_active_per_field: a field can
    have at most ONE season with status 'active'; any number of planned /
    completed / cancelled seasons are allowed.
  - CHECK constraints: status must be a known value, and
    expected_harvest_date must be after planting_date.
  The matching migration is 0004.

FIXES (Story 12):
  - [Harvest with yield] crop_seasons.actual_harvest_date and
    final_yield_t_per_ha (tonnes per hectare). CHECKs: yield >= 0, actual
    harvest after planting, and a 'completed' season must have both values. The matching migration is 0005.

sensor_devices: one row per physical IoT probe, holding a HASH of its bearer
token (never the raw token) so a leaked database dump doesn't leak live
credentials.

telemetry_readings: one row per reading. The composite index on
(device_id, timestamp DESC) is what Criterion 4 requires — it guarantees
"latest reading for a device" is a single index seek, not a table scan.
"""
from sqlalchemy import (
    Column, Integer, String, Float, Date, DateTime, Boolean, Index,
    ForeignKey, CheckConstraint, text,
)
from sqlalchemy.sql import func
from .database import Base


class SensorDevice(Base):
    __tablename__ = "sensor_devices"

    id = Column(Integer, primary_key=True, index=True)
    device_id = Column(String, unique=True, nullable=False, index=True)
    field_id = Column(String, nullable=False, index=True)
    bearer_token_hash = Column(String, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    # NULL = token never expires
    token_expires_at = Column(DateTime(timezone=True), nullable=True)
    
    # Story 11 (Sub-Issue 11.2 & AC 2/3): Sensor health, battery, & quarantine status
    is_quarantined = Column(Boolean, default=False, nullable=False)
    quarantine_reason = Column(String, nullable=True)
    quarantined_at = Column(DateTime(timezone=True), nullable=True)
    health_index = Column(Float, default=100.0, nullable=False)  # 0.0 to 100.0%
    battery_health_status = Column(String, default="NORMAL", nullable=False)  # NORMAL, DEGRADED, CRITICAL_BATTERY
    estimated_battery_days_remaining = Column(Float, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())


class TelemetryReading(Base):
    __tablename__ = "telemetry_readings"

    # Composite primary key: one reading per device per timestamp
    device_id = Column(String, primary_key=True)
    timestamp = Column(DateTime(timezone=True), primary_key=True)
    field_id = Column(String, nullable=False)

    # Criterion 2 — multi-depth volumetric water content
    moisture_10cm = Column(Float, nullable=False)
    moisture_30cm = Column(Float, nullable=False)
    moisture_60cm = Column(Float, nullable=False)

    soil_temperature_c = Column(Float, nullable=True)
    battery_voltage = Column(Float, nullable=True)

    # Story 11 (AC 2): Untrusted telemetry readings are quarantined
    is_quarantined = Column(Boolean, default=False, nullable=False)
    anomaly_flag = Column(String, nullable=True)  # e.g., FLATLINE, SPIKE, LOW_BATTERY, RAPID_OSCILLATION

    __table_args__ = (
        # Criterion 4: composite index, timestamp descending -> O(1)-ish lookup
        # of "latest reading for device_id".
        Index("ix_device_timestamp_desc", "device_id", timestamp.desc()),
        # Sub-Issue 1.1: per-field latest / history range scans
        Index("ix_field_timestamp_desc", "field_id", timestamp.desc()),
    )


class SensorAnomalyEvent(Base):
    """
    Story 11 (Sub-Issue 11.1 & AC 2/5) — Audit log of detected sensor hardware anomalies.
    Tracks flatlines, spikes, oscillations, and critical battery drops with severity
    and actionable troubleshooting guidance.
    """
    __tablename__ = "sensor_anomaly_events"

    id = Column(Integer, primary_key=True, index=True)
    device_id = Column(String, nullable=False, index=True)
    field_id = Column(String, nullable=False, index=True)
    timestamp = Column(DateTime(timezone=True), nullable=False)
    
    anomaly_type = Column(String, nullable=False)  # FLATLINE, SPIKE, RAPID_OSCILLATION, LOW_BATTERY
    severity = Column(String, nullable=False)      # WARNING, CRITICAL
    metric_name = Column(String, nullable=False)   # moisture_10cm, moisture_30cm, moisture_60cm, battery_voltage
    observed_value = Column(Float, nullable=False)
    expected_baseline = Column(Float, nullable=True)
    z_score = Column(Float, nullable=True)
    details = Column(String, nullable=True)
    troubleshooting_recommendation = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_anomaly_device_timestamp_desc", "device_id", timestamp.desc()),
        Index("ix_anomaly_field_timestamp_desc", "field_id", timestamp.desc()),
    )


class Field(Base):
    """
    Sub-Issue 3.1 & 3.3 — Field configuration and agronomic parameters.
    Stores crop type, soil moisture thresholds (field capacity, wilting point),
    effective root-zone depth, and irrigation hardware flow rates.
    """
    __tablename__ = "fields"

    id = Column(Integer, primary_key=True, index=True)
    field_id = Column(String, unique=True, nullable=False, index=True)
    name = Column(String, nullable=False)
    area_hectares = Column(Float, nullable=False, default=1.0)
    crop_type = Column(String, nullable=False, default="corn")
    growth_stage = Column(String, nullable=False, default="mid_season")  # initial, development, mid_season, late_season
    soil_type = Column(String, nullable=False, default="loam")
    field_capacity = Column(Float, nullable=False, default=32.0)  # Volumetric water % (e.g., 32%)
    wilting_point = Column(Float, nullable=False, default=14.0)   # Volumetric water % (e.g., 14%)
    root_depth_m = Column(Float, nullable=False, default=0.6)     # Zr in meters
    mad_depletion_fraction = Column(Float, nullable=False, default=0.50)  # Management Allowed Depletion (p)
    irrigation_flow_rate_lph = Column(Float, nullable=False, default=25000.0)  # Liters per hour pump capacity
    application_efficiency = Column(Float, nullable=False, default=0.90)  # Distribution uniformity / efficiency
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


CROP_SEASON_STATUSES = ("planned", "active", "completed", "cancelled")


class CropSeason(Base):
    """
    Sub-Issue 12.1 — Crop planting cycle on a field.
    planting_date anchors the phenological growth-stage calculation; the
    single 'active' season per field is the one whose crop drives Kc.
    """
    __tablename__ = "crop_seasons"

    id = Column(Integer, primary_key=True, index=True)
    field_id = Column(String, ForeignKey("fields.field_id"), nullable=False)
    crop_type = Column(String, nullable=False)
    planting_date = Column(Date, nullable=False)
    expected_harvest_date = Column(Date, nullable=False)
    status = Column(String, nullable=False, default="planned", server_default="planned")
    # Filled in when the season is harvested (status -> completed)
    actual_harvest_date = Column(Date, nullable=True)
    final_yield_t_per_ha = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        CheckConstraint(
            "status IN (" + ", ".join(f"'{s}'" for s in CROP_SEASON_STATUSES) + ")",
            name="ck_crop_seasons_status",
        ),
        CheckConstraint(
            "expected_harvest_date > planting_date",
            name="ck_crop_seasons_harvest_after_planting",
        ),
        CheckConstraint(
            "final_yield_t_per_ha IS NULL OR final_yield_t_per_ha >= 0",
            name="ck_crop_seasons_yield_non_negative",
        ),
        CheckConstraint(
            "actual_harvest_date IS NULL OR actual_harvest_date > planting_date",
            name="ck_crop_seasons_actual_harvest_after_planting",
        ),
        CheckConstraint(
            "status <> 'completed' OR "
            "(actual_harvest_date IS NOT NULL AND final_yield_t_per_ha IS NOT NULL)",
            name="ck_crop_seasons_completed_has_harvest",
        ),
        # At most one active season per field (partial unique index)
        Index(
            "ux_crop_seasons_one_active_per_field",
            "field_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
            sqlite_where=text("status = 'active'"),
        ),
        # Season history per field, newest first
        Index("ix_crop_seasons_field_planting_desc", "field_id", planting_date.desc()),
    )


class WeatherForecast(Base):
    """
    Sub-Issue 3.1 & 3.2 — Weather data and short-term rainfall forecasts.
    Provides daily reference evapotranspiration (ET0) and 24h/48h rainfall predictions.
    """
    __tablename__ = "weather_forecasts"

    id = Column(Integer, primary_key=True, index=True)
    field_id = Column(String, nullable=False, index=True)
    forecast_date = Column(DateTime(timezone=True), nullable=False)
    et0_mm = Column(Float, nullable=False, default=4.5)  # Reference evapotranspiration (mm/day)
    rainfall_mm_24h = Column(Float, nullable=False, default=0.0)
    rain_prob_24h = Column(Float, nullable=False, default=0.0)  # 0 to 100%
    rainfall_mm_48h = Column(Float, nullable=False, default=0.0)
    rain_prob_48h = Column(Float, nullable=False, default=0.0)  # 0 to 100%
    temperature_c = Column(Float, nullable=True)
    humidity_pct = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_weather_field_date_desc", "field_id", forecast_date.desc()),
    )


class IrrigationRecommendation(Base):
    """
    Sub-Issue 3.1, 3.2, 3.3 — Daily Automated Irrigation Recommendations.
    Specifies exact action (IRRIGATE / DO_NOT_IRRIGATE), depth in mm,
    volume in liters, and pump run duration in hours, with complete
    scientific explanation breakdown.
    """
    __tablename__ = "irrigation_recommendations"

    id = Column(Integer, primary_key=True, index=True)
    field_id = Column(String, nullable=False, index=True)
    timestamp = Column(DateTime(timezone=True), nullable=False)

    # Core Recommendation Action
    action = Column(String, nullable=False)  # "IRRIGATE" or "DO_NOT_IRRIGATE"
    recommended_depth_mm = Column(Float, nullable=False)
    recommended_volume_liters = Column(Float, nullable=False)
    pump_runtime_hours = Column(Float, nullable=False)

    # Scientific Explanation Breakdown
    explanation_root_depletion_dr = Column(Float, nullable=False)
    explanation_today_etc = Column(Float, nullable=False)
    explanation_forecast_rain_credit = Column(Float, nullable=False)
    explanation_net_water_need = Column(Float, nullable=False)
    explanation_summary = Column(String, nullable=True)

    # Audit & Status Flags
    is_fallback = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_rec_field_timestamp_desc", "field_id", timestamp.desc()),
    )


class CropYieldForecast(Base):
    """
    Story 7 (Sub-Issue 7.4) — Weekly ML Crop Yield Predictions & Confidence Intervals.
    Persists forecasted yield in metric tonnes per hectare (t/ha), total field tonnage,
    P10/P50/P90 quantile bounds, and thermal maturity dates.
    """
    __tablename__ = "crop_yield_forecasts"

    id = Column(Integer, primary_key=True, index=True)
    field_id = Column(String, ForeignKey("fields.field_id"), nullable=False, index=True)
    crop_season_id = Column(Integer, ForeignKey("crop_seasons.id"), nullable=True)
    forecast_date = Column(DateTime(timezone=True), nullable=False)
    
    crop_type = Column(String, nullable=False)
    predicted_yield_t_per_ha = Column(Float, nullable=False)
    yield_p10_t_per_ha = Column(Float, nullable=False)
    yield_p50_t_per_ha = Column(Float, nullable=False)
    yield_p90_t_per_ha = Column(Float, nullable=False)
    
    total_tonnage_p10 = Column(Float, nullable=False)
    total_tonnage_p50 = Column(Float, nullable=False)
    total_tonnage_p90 = Column(Float, nullable=False)
    
    harvest_window_start_date = Column(Date, nullable=False)
    harvest_window_end_date = Column(Date, nullable=False)
    estimated_maturity_date = Column(Date, nullable=False)
    
    accumulated_gdd = Column(Float, nullable=False)
    target_maturity_gdd = Column(Float, nullable=False)
    drought_stress_index = Column(Float, nullable=False)
    
    inference_latency_ms = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_yield_field_date_desc", "field_id", forecast_date.desc()),
    )


