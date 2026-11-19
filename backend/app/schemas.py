"""
Criterion 3 — Strict payload validation.

Field(..., ge=X, le=Y) is Pydantic's declarative range check. A moisture
value of 115% or a temperature of 90C fails validation before our code ever
runs, and FastAPI automatically turns that into an HTTP 422 response with a
clear error message — no manual `if` checks needed.

FIXES (Story 1 audit):
  - [Optional fix] Strict type checking: numeric and string fields use strict=True,
    so a string such as "22.5" is rejected with 422 instead of being coerced.
    Unknown/extra keys are rejected (extra="forbid") so corrupted packets
    can't slip through. The timestamp must carry a timezone and is
    normalised to UTC before storage.
  - [Criterion 2] soil_temperature_c and battery_voltage are now REQUIRED in
    every packet (they were optional).
  - [Fix #4] TelemetryIngestBatch: the ingest endpoint accepts either one
    packet or a JSON array of up to 500 packets.
  - [Fix #6] TelemetryBucketOut / TelemetryHistoryOut: response models for
    the history endpoint's hourly/daily rollups.

ADDED (Story 12, Crop Season APIs):
  - CropSeasonCreate: request body for POST /fields/{id}/crops. crop_type
    must be a crop in the FAO-56 Kc table (normalised to lowercase),
    expected_harvest_date must be after planting_date, status defaults to
    "planned". Invalid input returns 422.
  - CropSeasonOut: response model for the create / current / history endpoints.

ADDED (Story 12, Sub-Issue 12.3 — Phenological Stage & Dynamic Kc Calculator Service):
  - CropSeasonCreate.crop_type is now validated against the phenology
    service's FAO56_KC_PROFILES (Kc values + stage lengths), since a season
    needs stage lengths to compute its growth stage. Same crop list as before.

ADDED (Story 12, Sub-Issue 12.4 — Crop Cycle Tests):
  - CropSeasonStatusUpdate: request body for PATCH /fields/{id}/crops/{season_id}
    (status change, e.g. active -> completed at harvest).

FIXES (Story 12):
  - [Harvest with yield] CropSeasonHarvest: body for
    POST /fields/{id}/crops/{season_id}/harvest — actual_harvest_date (not in
    the future) and final_yield_t_per_ha (0-200 t/ha).
  - CropSeasonOut now includes actual_harvest_date and final_yield_t_per_ha.
  - CropSeasonCreate.status only accepts "planned" or "active": a season can
    only become "completed" through the harvest endpoint, so a completed
    season always has its harvest date and yield.
  - [Growth stage endpoint] GrowthStageOut and CropSeasonCurrentOut: the
    current-season response now includes the computed growth stage (key +
    display label such as "Mid-Season"), day of season, stage progress, and
    today's interpolated Kc.

ADDED (Story 14, Sub-Issue 14.2 - Agronomist Portfolio):
  - UrgencyBreakdownOut: the three 0-1 components behind a field's Urgency
    Score (water_stress, crop_health, data_risk).
  - PortfolioFieldOut: one ranked field (rank, score, level, farm, farmer,
    recommended action, moisture, newest reading/inspection, reasons).
  - PortfolioResponse: GET /api/v1/agronomist/portfolio body; fields are
    sorted by urgency_score, highest first.

ADDED (Story 14, Sub-Issue 14.3 - Field Inspection Notes API):
  - InspectionNoteCreate: POST /fields/{id}/inspections body. Unknown keys
    rejected; observations required and not blank (trimmed, max 5000);
    pest/disease severity strict ints 0-5 (default 0); growth stage must be
    one of initial/development/mid_season/late_season; inspected_at needs a
    timezone, can't be in the future (5 min clock skew allowed), is stored
    in UTC, and defaults to now. The author comes from the token, not the body.
  - InspectionNoteOut: one note, including the author's name.

ADDED (Story 5, Sub-Issue 5.1 - Users, Roles, Permissions & Audit Schema):
  - User ids are UUIDs: PortfolioFieldOut.farmer_user_id,
    PortfolioResponse.agronomist_user_id and InspectionNoteOut.agronomist_user_id
    are uuid.UUID (sent as strings in JSON).

ADDED (Story 5, Sub-Issue 5.2 - JWT Authentication & Token Lifecycle Service):
  - TokenPairOut: body of POST /auth/login and POST /auth/refresh
    (access_token, refresh_token, token_type "bearer", expires_in seconds).
  - RefreshRequest: POST /auth/refresh body; only refresh_token is allowed.

ADDED (Story 5, Sub-Issue 5.3 - RBAC Guard Dependencies & Audit Logging Middleware):
  - FieldCreate.farm_id (optional): the farm the field belongs to. A farmer
    may only create fields on their own farm.
  - UserAdminOut / UserRolesUpdate: GET /admin/users and
    PUT /admin/users/{id}/roles (roles: 1-4 unique role names).

ADDED (Story 5, Sub-Issue 5.5 - Password Complexity Policy & Buyer Market Data):
  - UserCreate: POST /admin/users body. The password must pass the
    password policy (services/password_policy.py), checked against the
    new user's email and name; otherwise 422 listing every problem.
  - PasswordChange: PUT /auth/password body (current + new password; the
    new one must pass the policy and differ from the current one).
  - MarketRegionRow / MarketSummaryOut: GET /market/regional-summary,
    aggregates only (no field ids, farm names or owners).
"""
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, List, Literal, Optional, Union
from pydantic import AwareDatetime, BaseModel, Field, ConfigDict, field_validator, model_validator

from .services.crop_phenology import FAO56_KC_PROFILES

MAX_INGEST_BATCH = 500


class TelemetryIngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device_id: str = Field(..., strict=True, min_length=1)
    field_id: str = Field(..., strict=True, min_length=1)
    timestamp: AwareDatetime

    # Volumetric water content is a percentage of soil volume -> 0-100 is the
    # only physically possible range.
    moisture_10cm: float = Field(..., strict=True, ge=0, le=100, description="Surface moisture %")
    moisture_30cm: float = Field(..., strict=True, ge=0, le=100, description="Feeder root zone moisture %")
    moisture_60cm: float = Field(..., strict=True, ge=0, le=100, description="Subsoil drainage moisture %")

    # Soil temperature above ~65C or below -40C indicates a faulty sensor.
    soil_temperature_c: float = Field(..., strict=True, ge=-40, le=65)
    battery_voltage: float = Field(..., strict=True, ge=0, le=12)

    @field_validator("timestamp")
    @classmethod
    def _to_utc(cls, v: datetime) -> datetime:
        return v.astimezone(timezone.utc)


TelemetryIngestBatch = Union[
    TelemetryIngestRequest,
    Annotated[List[TelemetryIngestRequest], Field(min_length=1, max_length=MAX_INGEST_BATCH)],
]


class TelemetryIngestAccepted(BaseModel):
    status: Literal["accepted"] = "accepted"
    received: int


class TelemetryReadingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    device_id: str
    field_id: str
    timestamp: datetime
    moisture_10cm: float
    moisture_30cm: float
    moisture_60cm: float
    soil_temperature_c: Optional[float]
    battery_voltage: Optional[float]
    is_quarantined: bool = False
    anomaly_flag: Optional[str] = None


class TelemetryBucketOut(BaseModel):
    """One hourly/daily rollup bucket: averages over the readings in it."""
    bucket_start: datetime
    reading_count: int
    avg_moisture_10cm: float
    avg_moisture_30cm: float
    avg_moisture_60cm: float
    avg_soil_temperature_c: Optional[float]
    avg_battery_voltage: Optional[float]


class TelemetryHistoryOut(BaseModel):
    """`readings` is filled for aggregation=raw, `buckets` for hourly/daily."""
    field_id: str
    aggregation: Literal["raw", "hourly", "daily"]
    start: Optional[datetime]
    end: Optional[datetime]
    readings: Optional[List[TelemetryReadingOut]] = None
    buckets: Optional[List[TelemetryBucketOut]] = None


# ============================================================================
# Sub-Issue 3.1, 3.2, 3.3 — Recommendation Engine Schemas
# ============================================================================

class FieldCreate(BaseModel):
    field_id: str = Field(..., description="Unique field identifier e.g. field-001")
    name: str
    area_hectares: float = Field(..., gt=0, description="Field area in hectares")
    crop_type: str = Field("corn", description="Crop type (corn, wheat, tomato, potato, soybean, etc.)")
    growth_stage: str = Field("mid_season", description="Growth stage: initial, development, mid_season, late_season")
    soil_type: str = Field("loam", description="Soil texture type")
    field_capacity: float = Field(32.0, ge=5.0, le=60.0, description="Field capacity volumetric %")
    wilting_point: float = Field(14.0, ge=1.0, le=40.0, description="Permanent wilting point %")
    root_depth_m: float = Field(0.6, gt=0.05, le=3.0, description="Effective root zone depth in meters")
    mad_depletion_fraction: float = Field(0.50, gt=0.1, lt=1.0, description="Management Allowed Depletion p")
    irrigation_flow_rate_lph: float = Field(25000.0, gt=0, description="Pump flow rate in Liters/Hour")
    application_efficiency: float = Field(0.90, gt=0.1, le=1.0, description="Irrigation application efficiency")
    is_active: bool = True
    # Story 5.3: owning farm (farms.id). Farmers must set it to one of their farms.
    farm_id: Optional[int] = Field(None, description="Farm this field belongs to")


class FieldOut(FieldCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: Optional[datetime] = None


class WeatherForecastCreate(BaseModel):
    field_id: str
    forecast_date: datetime
    et0_mm: float = Field(..., ge=0, le=30.0, description="Reference evapotranspiration (mm/day)")
    rainfall_mm_24h: float = Field(0.0, ge=0, description="Forecasted rainfall for next 24 hours (mm)")
    rain_prob_24h: float = Field(0.0, ge=0, le=100.0, description="24h rainfall probability (0-100%)")
    rainfall_mm_48h: float = Field(0.0, ge=0, description="Forecasted rainfall for 48 hours (mm)")
    rain_prob_48h: float = Field(0.0, ge=0, le=100.0, description="48h rainfall probability (0-100%)")
    temperature_c: Optional[float] = Field(None, ge=-50, le=60)
    humidity_pct: Optional[float] = Field(None, ge=0, le=100)


class WeatherForecastOut(WeatherForecastCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: Optional[datetime] = None


class RecommendationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    field_id: str
    timestamp: datetime
    action: str = Field(..., description="Action: 'IRRIGATE' or 'DO_NOT_IRRIGATE'")
    recommended_depth_mm: float = Field(..., description="Net water depth to apply in mm")
    recommended_volume_liters: float = Field(..., description="Volume in Liters = Depth (mm) × Area (ha) × 10,000")
    pump_runtime_hours: float = Field(..., description="Pump run duration in hours")

    # Scientific explanation breakdown
    explanation_root_depletion_dr: float = Field(..., description="Root zone soil water depletion Dr in mm")
    explanation_today_etc: float = Field(..., description="Today's crop evapotranspiration ETc (Kc × ET0) in mm")
    explanation_forecast_rain_credit: float = Field(..., description="Forecasted effective rain credit in mm")
    explanation_net_water_need: float = Field(..., description="Net deficit remaining after rain credit in mm")
    explanation_summary: Optional[str] = Field(None, description="Human-readable decision explanation")

    is_fallback: bool = Field(False, description="True if computed via pure-weather water balance fallback")


class RecommendationGenerateRequest(BaseModel):
    """Optional manual trigger overrides for testing and simulation."""
    soil_moisture_override: Optional[float] = Field(None, ge=0, le=100, description="Override effective soil moisture %")
    et0_override: Optional[float] = Field(None, ge=0, description="Override ET0 in mm")
    rainfall_24h_override: Optional[float] = Field(None, ge=0, description="Override 24h rainfall in mm")
    rain_prob_24h_override: Optional[float] = Field(None, ge=0, le=100, description="Override 24h rain probability %")


class BatchScoringResponse(BaseModel):
    fields_processed: int
    recommendations_generated: int
    irrigate_count: int
    do_not_irrigate_count: int
    duration_seconds: float
    timestamp: datetime


# ============================================================================
# Story 12 — Crop Season Schemas
# ============================================================================

CropSeasonStatus = Literal["planned", "active", "completed", "cancelled"]


class CropSeasonCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    crop_type: str = Field(..., description="Crop with FAO-56 Kc values, e.g. corn, wheat, tomato")
    planting_date: date
    expected_harvest_date: date
    status: Literal["planned", "active"] = "planned"

    @field_validator("crop_type")
    @classmethod
    def _known_crop(cls, v: str) -> str:
        crop = v.strip().lower()
        if crop not in FAO56_KC_PROFILES:
            supported = ", ".join(sorted(FAO56_KC_PROFILES))
            raise ValueError(f"Unsupported crop_type '{v}'. Supported: {supported}")
        return crop

    @model_validator(mode="after")
    def _harvest_after_planting(self):
        if self.expected_harvest_date <= self.planting_date:
            raise ValueError("expected_harvest_date must be after planting_date")
        return self


class CropSeasonStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: CropSeasonStatus


class CropSeasonHarvest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    actual_harvest_date: date
    final_yield_t_per_ha: float = Field(..., ge=0, le=200, description="Final yield in tonnes per hectare")

    @field_validator("actual_harvest_date")
    @classmethod
    def _not_in_future(cls, v: date) -> date:
        if v > date.today():
            raise ValueError("actual_harvest_date cannot be in the future")
        return v


class CropSeasonOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    field_id: str
    crop_type: str
    planting_date: date
    expected_harvest_date: date
    status: CropSeasonStatus
    actual_harvest_date: Optional[date] = None
    final_yield_t_per_ha: Optional[float] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class GrowthStageOut(BaseModel):
    """Phenological stage on `on_date` (see services.crop_phenology)."""
    model_config = ConfigDict(from_attributes=True)

    on_date: date
    stage: str = Field(..., description="initial, development, mid_season, late_season, pre_planting or post_harvest")
    stage_label: str = Field(..., description="Display name, e.g. 'Crop Development', 'Mid-Season'")
    day_of_season: int = Field(..., description="Days since planting (planting day = 0)")
    season_length_days: int
    stage_progress: Optional[float] = Field(None, description="0-1 through the current stage; null outside the season")
    kc: Optional[float] = Field(None, description="Interpolated FAO-56 crop coefficient; null outside the season")


class CropSeasonCurrentOut(CropSeasonOut):
    growth_stage: GrowthStageOut


# ─────────────────────────────────────────────────────────────────────────────
# Story 11 (Sensor Anomaly Detection & Hardware Fault Management Schemas)
# ─────────────────────────────────────────────────────────────────────────────

AnomalyType = Literal["FLATLINE", "SPIKE", "RAPID_OSCILLATION", "LOW_BATTERY"]
AnomalySeverity = Literal["OK", "WARNING", "CRITICAL"]
BatteryHealthStatus = Literal["NORMAL", "DEGRADED", "CRITICAL_BATTERY"]
SensorStatus = Literal["HEALTHY", "WARNING", "ANOMALY_DETECTED", "QUARANTINED"]


class SensorAnomalyEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    device_id: str
    field_id: str
    timestamp: datetime
    anomaly_type: str
    severity: str
    metric_name: str
    observed_value: float
    expected_baseline: Optional[float] = None
    z_score: Optional[float] = None
    details: Optional[str] = None
    troubleshooting_recommendation: Optional[str] = None
    created_at: Optional[datetime] = None


class BatteryEvaluationOut(BaseModel):
    current_voltage: float
    status: BatteryHealthStatus
    severity: AnomalySeverity
    estimated_days_remaining: float
    discharge_rate_v_per_day: float
    is_critical: bool


class SensorHealthStatusOut(BaseModel):
    device_id: str
    field_id: str
    timestamp: datetime
    health_index: float
    status: SensorStatus
    battery_evaluation: BatteryEvaluationOut
    anomalies: List[SensorAnomalyEventOut] = []
    is_quarantined: bool
    quarantine_reason: Optional[str] = None
    diagnostic_summary: str


class SensorDeviceHealthOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    device_id: str
    field_id: str
    is_active: bool
    is_quarantined: bool
    quarantine_reason: Optional[str] = None
    quarantined_at: Optional[datetime] = None
    health_index: float
    battery_health_status: str
    estimated_battery_days_remaining: Optional[float] = None


class QuarantineActionRequest(BaseModel):
    reason: str = Field(..., min_length=3, description="Reason for quarantine or inspection notes")


class QuarantineActionResponse(BaseModel):
    device_id: str
    is_quarantined: bool
    quarantine_reason: Optional[str] = None
    quarantined_at: Optional[datetime] = None
    message: str


class TelemetryAnalyzeRequest(BaseModel):
    device_id: str
    field_id: str
    reading: TelemetryIngestRequest
    recent_history: Optional[List[TelemetryIngestRequest]] = None


class TelemetryAnalyzeResponse(BaseModel):
    device_id: str
    field_id: str
    health_index: float
    status: str
    is_quarantined: bool
    anomalies_detected: int
    anomalies: List[SensorAnomalyEventOut]
    diagnostic_summary: str



# --- Historical Soil Moisture & Irrigation Analysis (Issue #58) ---
class HistoricalAnalysisPoint(BaseModel):
    timestamp: str
    date_label: str
    moisture_10cm: float
    moisture_30cm: float
    moisture_60cm: float
    avg_moisture: float
    rainfall_mm: float
    irrigation_mm: float
    soil_deficit_mm: float
    soil_deficit_pct: float


class HistoricalAnalysisKPIs(BaseModel):
    total_water_applied_mm: float
    total_rainfall_mm: float
    days_in_optimal_zone: int
    total_days: int
    percent_in_optimal_zone: float


class HistoricalAnalysisResponse(BaseModel):
    field_id: str
    field_name: str
    crop_type: str
    field_capacity: float
    wilting_point: float
    time_range: str
    data_points: List[HistoricalAnalysisPoint]
    kpis: HistoricalAnalysisKPIs


# --- Story 14 (Sub-Issue 14.2): Agronomist Portfolio ---
class UrgencyBreakdownOut(BaseModel):
    water_stress: float = Field(..., ge=0, le=1)
    crop_health: float = Field(..., ge=0, le=1)
    data_risk: float = Field(..., ge=0, le=1)


class PortfolioFieldOut(BaseModel):
    rank: int
    field_id: str
    field_name: str
    crop_type: str
    farm_id: int
    farm_name: str
    farmer_user_id: uuid.UUID
    farmer_name: str
    urgency_score: float = Field(..., ge=0, le=100)
    urgency_level: Literal["CRITICAL", "HIGH", "MODERATE", "LOW"]
    breakdown: UrgencyBreakdownOut
    recommended_action: str
    net_water_need_mm: float
    current_moisture_pct: Optional[float] = None
    latest_reading_at: Optional[datetime] = None
    latest_inspection_at: Optional[datetime] = None
    reasons: List[str]


class PortfolioResponse(BaseModel):
    agronomist_user_id: uuid.UUID
    generated_at: datetime
    total_fields: int
    fields: List[PortfolioFieldOut]
# --- Story 7: ML Crop Yield Prediction & What-If Sensitivity (Issue #31) ---

class HarvestWindowOut(BaseModel):
    start_date: str
    end_date: str
    estimated_maturity_date: str


class YieldConfidenceIntervalOut(BaseModel):
    p10_pessimistic: float
    p50_median: float
    p90_optimistic: float


class TotalFieldTonnageOut(BaseModel):
    field_area_ha: float
    tonnage_p10: float
    tonnage_p50: float
    tonnage_p90: float


class KeyDriverOut(BaseModel):
    driver: str
    effect: str
    details: str


class CropYieldForecastOut(BaseModel):
    field_id: str
    crop_type: str
    forecast_date: datetime
    predicted_yield_t_per_ha: float
    confidence_intervals: YieldConfidenceIntervalOut
    total_field_tonnage: TotalFieldTonnageOut
    harvest_window: HarvestWindowOut
    accumulated_gdd: float
    target_maturity_gdd: float
    gdd_completion_ratio: float
    drought_stress_index: float
    days_below_mad: int
    inference_latency_ms: Optional[float] = None
    key_drivers: List[KeyDriverOut] = []


class WhatIfScenarioOut(BaseModel):
    scenario_name: str
    description: str
    rainfall_shift_pct: float
    temperature_shift_c: float
    predicted_yield_t_per_ha: float
    delta_yield_t_per_ha: float
    pct_yield_change: float
    total_field_tonnage: float


class WhatIfSensitivityResponse(BaseModel):
    field_id: str
    crop_type: str
    baseline_yield_t_per_ha: float
    baseline_tonnage: float
    scenarios: List[WhatIfScenarioOut]



# --- Story 14 (Sub-Issue 14.3): Field Inspection Notes ---
INSPECTION_CLOCK_SKEW = timedelta(minutes=5)


class InspectionNoteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    observations: str = Field(..., strict=True, max_length=5000)
    pest_severity: int = Field(default=0, strict=True, ge=0, le=5)
    disease_severity: int = Field(default=0, strict=True, ge=0, le=5)
    pest_name: Optional[str] = Field(default=None, strict=True, max_length=100)
    disease_name: Optional[str] = Field(default=None, strict=True, max_length=100)
    recommended_actions: Optional[str] = Field(default=None, strict=True, max_length=5000)
    growth_stage_observed: Optional[Literal["initial", "development", "mid_season", "late_season"]] = None
    inspected_at: Optional[AwareDatetime] = None

    @field_validator("observations")
    @classmethod
    def _observations_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("observations must not be blank")
        return value

    @field_validator("pest_name", "disease_name", "recommended_actions")
    @classmethod
    def _blank_to_none(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return value.strip() or None

    @field_validator("inspected_at")
    @classmethod
    def _not_in_future(cls, value: Optional[datetime]) -> Optional[datetime]:
        if value is None:
            return None
        value = value.astimezone(timezone.utc)
        if value > datetime.now(timezone.utc) + INSPECTION_CLOCK_SKEW:
            raise ValueError("inspected_at cannot be in the future")
        return value


class InspectionNoteOut(BaseModel):
    id: int
    field_id: str
    agronomist_user_id: uuid.UUID
    agronomist_name: str
    inspected_at: datetime
    observations: str
    pest_severity: int
    disease_severity: int
    pest_name: Optional[str] = None
    disease_name: Optional[str] = None
    recommended_actions: Optional[str] = None
    growth_stage_observed: Optional[str] = None
    created_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Story 5 (Sub-Issue 5.2): JWT authentication
# ---------------------------------------------------------------------------

class TokenPairOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(..., description="Seconds until the access token expires")


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: str = Field(..., min_length=1, max_length=4096)


# ---------------------------------------------------------------------------
# Story 5 (Sub-Issue 5.3): admin user management
# ---------------------------------------------------------------------------

RoleNameLiteral = Literal["farmer", "agronomist", "buyer", "admin"]


class UserAdminOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    organization_name: Optional[str] = None
    is_active: bool
    roles: List[str]
    last_login_at: Optional[datetime] = None


class UserRolesUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    roles: List[RoleNameLiteral] = Field(..., min_length=1, max_length=4)

    @field_validator("roles")
    @classmethod
    def _unique(cls, v):
        if len(set(v)) != len(v):
            raise ValueError("roles must not repeat")
        return v



# --- Story 5, Sub-Issue 5.5: user creation, password change, buyer market data ---

def _policy_check(password: str, email: Optional[str], full_name: Optional[str]) -> None:
    from .services.password_policy import check_password
    problems = check_password(password, email=email, full_name=full_name)
    if problems:
        raise ValueError("password " + "; password ".join(problems))


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(..., min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    full_name: str = Field(..., min_length=1, max_length=200)
    organization_name: Optional[str] = Field(None, max_length=200)
    password: str = Field(..., max_length=256)
    roles: List[RoleNameLiteral] = Field(..., min_length=1, max_length=4)

    @field_validator("email")
    @classmethod
    def _normalise_email(cls, v):
        return v.strip().lower()

    @field_validator("roles")
    @classmethod
    def _unique(cls, v):
        if len(set(v)) != len(v):
            raise ValueError("roles must not repeat")
        return v

    @model_validator(mode="after")
    def _strong_password(self):
        _policy_check(self.password, self.email, self.full_name)
        return self


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(..., min_length=1, max_length=256)
    new_password: str = Field(..., max_length=256)

    @model_validator(mode="after")
    def _different(self):
        if self.new_password == self.current_password:
            raise ValueError("new_password must be different from current_password")
        return self


class MarketRegionRow(BaseModel):
    region: str
    crop_type: str
    farm_count: int
    field_count: int
    total_area_ha: float
    forecast_field_count: int
    avg_predicted_yield_t_per_ha: Optional[float] = None
    expected_tonnage_p50: Optional[float] = None
    harvest_window_start: Optional[date] = None
    harvest_window_end: Optional[date] = None


class MarketSummaryOut(BaseModel):
    generated_at: datetime
    min_farmers_per_group: int
    suppressed_groups: int
    regions: List[MarketRegionRow]
