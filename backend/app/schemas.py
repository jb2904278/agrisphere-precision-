"""
Criterion 3 — Strict payload validation.

Field(..., ge=X, le=Y) is Pydantic's declarative range check. A moisture
value of 115% or a temperature of 90C fails validation before our code ever
runs, and FastAPI automatically turns that into an HTTP 422 response with a
clear error message — no manual `if` checks needed.
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict


class TelemetryIngestRequest(BaseModel):
    device_id: str
    field_id: str
    timestamp: datetime

    # Volumetric water content is a percentage of soil volume -> 0-100 is the
    # only physically possible range.
    moisture_10cm: float = Field(..., ge=0, le=100, description="Surface moisture %")
    moisture_30cm: float = Field(..., ge=0, le=100, description="Feeder root zone moisture %")
    moisture_60cm: float = Field(..., ge=0, le=100, description="Subsoil drainage moisture %")

    # Soil temperature above ~65C or below -40C indicates a faulty sensor.
    soil_temperature_c: Optional[float] = Field(None, ge=-40, le=65)
    battery_voltage: Optional[float] = Field(None, ge=0, le=12)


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

