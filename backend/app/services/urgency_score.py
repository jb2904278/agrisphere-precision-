"""
ADDED (Story 14, Sub-Issue 14.2 - Agronomist Portfolio Urgency Score):
  Live 0-100 Urgency Score for one field, used to rank an agronomist's
  client fields (GET /api/v1/agronomist/portfolio). It is computed at
  request time from the newest data, never stored, so it is always "live".

  urgency = 100 * (0.60 * water_stress
                 + 0.25 * crop_health
                 + 0.15 * data_risk)

  - water_stress (0-1): net water need after the forecast rain credit,
    divided by total available water (TAW). Reuses the FAO-56 engine
    (compute_irrigation_recommendation), so it agrees with the field's
    irrigation recommendation. 0 = soil at field capacity or rain covers
    the deficit, 1 = soil at wilting point.
  - crop_health (0-1): max(pest_severity, disease_severity) / 5 from the
    field's newest inspection note, if that note is no older than
    NOTE_LOOKBACK_DAYS. Older notes don't count (the situation may have changed).
  - data_risk (0-1): 1.0 when there is no trustworthy reading (no telemetry,
    or the newest reading is quarantined / flagged, so the engine fell
    back to a weather-only estimate), 0.5 when the newest reading is older
    than STALE_TELEMETRY_HOURS, otherwise 0.

  Levels: CRITICAL >= 70, HIGH >= 50, MODERATE >= 25, otherwise LOW.
"""
from dataclasses import dataclass, field as dc_field
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from app.models import Field, FieldInspectionNote, TelemetryReading, WeatherForecast
from app.models import SEVERITY_MAX
from app.services.recommendation_engine import (
    calculate_taw_and_raw,
    compute_irrigation_recommendation,
)

WEIGHT_WATER = 0.60
WEIGHT_CROP_HEALTH = 0.25
WEIGHT_DATA = 0.15

STALE_TELEMETRY_HOURS = 24
NOTE_LOOKBACK_DAYS = 30

LEVEL_THRESHOLDS = (("CRITICAL", 70.0), ("HIGH", 50.0), ("MODERATE", 25.0))


@dataclass
class UrgencyResult:
    urgency_score: float          # 0-100
    urgency_level: str            # CRITICAL / HIGH / MODERATE / LOW
    water_stress: float           # 0-1
    crop_health: float            # 0-1
    data_risk: float              # 0-1
    recommended_action: str       # IRRIGATE / DO_NOT_IRRIGATE (from the FAO-56 engine)
    root_depletion_dr_mm: float
    net_water_need_mm: float
    total_available_water_mm: float
    current_moisture_pct: Optional[float]
    latest_reading_at: Optional[datetime]
    latest_inspection_at: Optional[datetime]
    reasons: List[str] = dc_field(default_factory=list)


def _as_utc(value: Optional[datetime]) -> Optional[datetime]:
    """SQLite returns naive datetimes; stored values are UTC."""
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def urgency_level(score: float) -> str:
    for level, threshold in LEVEL_THRESHOLDS:
        if score >= threshold:
            return level
    return "LOW"


def compute_urgency_score(
    field: Field,
    telemetry: Optional[TelemetryReading],
    weather: Optional[WeatherForecast],
    latest_note: Optional[FieldInspectionNote],
    now: Optional[datetime] = None,
) -> UrgencyResult:
    now = _as_utc(now) or datetime.now(timezone.utc)
    reasons: List[str] = []

    # 1. Water stress (FAO-56 engine)
    rec = compute_irrigation_recommendation(field=field, telemetry=telemetry, weather=weather)
    taw, _raw = calculate_taw_and_raw(
        field_capacity_pct=field.field_capacity,
        wilting_point_pct=field.wilting_point,
        root_depth_m=field.root_depth_m,
        mad_fraction=getattr(field, "mad_depletion_fraction", None) or 0.50,
    )
    water_stress = _clamp01(rec.explanation_net_water_need / taw)
    if rec.action == "IRRIGATE":
        reasons.append(
            f"Irrigation needed: {rec.explanation_net_water_need:.1f} mm net water need "
            f"({water_stress:.0%} of available water)"
        )

    # 2. Crop health (newest inspection note)
    crop_health = 0.0
    note_at = _as_utc(latest_note.inspected_at) if latest_note else None
    if latest_note and note_at and now - note_at <= timedelta(days=NOTE_LOOKBACK_DAYS):
        worst = max(latest_note.pest_severity or 0, latest_note.disease_severity or 0)
        crop_health = _clamp01(worst / SEVERITY_MAX)
        if worst >= 3:
            reasons.append(f"Inspection reported severity {worst}/{SEVERITY_MAX} pest/disease pressure")

    # 3. Data risk (can we trust the moisture number?)
    reading_at = _as_utc(telemetry.timestamp) if telemetry else None
    current_moisture: Optional[float] = None
    if rec.is_fallback:
        data_risk = 1.0
        reasons.append(
            "No sensor data" if telemetry is None
            else "Latest sensor reading is quarantined; using weather-only estimate"
        )
    else:
        current_moisture = round(
            0.25 * telemetry.moisture_10cm + 0.50 * telemetry.moisture_30cm + 0.25 * telemetry.moisture_60cm,
            2,
        )
        if now - reading_at > timedelta(hours=STALE_TELEMETRY_HOURS):
            data_risk = 0.5
            reasons.append(f"Sensor data is stale (older than {STALE_TELEMETRY_HOURS}h)")
        else:
            data_risk = 0.0

    score = round(
        100.0 * (WEIGHT_WATER * water_stress + WEIGHT_CROP_HEALTH * crop_health + WEIGHT_DATA * data_risk),
        1,
    )

    return UrgencyResult(
        urgency_score=score,
        urgency_level=urgency_level(score),
        water_stress=round(water_stress, 3),
        crop_health=round(crop_health, 3),
        data_risk=data_risk,
        recommended_action=rec.action,
        root_depletion_dr_mm=rec.explanation_root_depletion_dr,
        net_water_need_mm=rec.explanation_net_water_need,
        total_available_water_mm=taw,
        current_moisture_pct=current_moisture,
        latest_reading_at=reading_at,
        latest_inspection_at=note_at,
        reasons=reasons,
    )
