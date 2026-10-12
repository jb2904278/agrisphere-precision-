"""
Sub-Issue 3.1 & 3.2 — FAO-56 Daily Root-Zone Water Balance & ML Recommendation Engine.

Implements:
1. FAO-56 Penman-Monteith crop evapotranspiration (ETc = Kc * ET0).
2. Root zone moisture depletion Dr calculation with multi-depth telemetry weighting.
3. Fallback pure-weather water balance when sensor telemetry is unavailable/quarantined.
4. Rain-credit heuristic and automatic rain suppression:
   - Suppresses if rainfall > 10mm forecasted with > 70% probability in next 24h.
   - Suppresses if forecasted rainfall > 15mm.
   - Evaluates to DO_NOT_IRRIGATE when soil moisture > 60% of field capacity.
5. Strict safety bounds: recommended irrigation depth never exceeds soil moisture deficit Dr.
6. Exact volume calculation: Liters = Depth (mm) * Area (ha) * 10,000.
7. Pump run duration in hours based on system application/flow rate.
"""
from dataclasses import dataclass
from typing import Optional, Tuple
from datetime import datetime, timezone

from app.models import Field, WeatherForecast, TelemetryReading


# FAO-56 Standard Crop Coefficients by growth stage
FAO56_CROP_COEFFICIENTS = {
    "corn": {"initial": 0.30, "development": 0.70, "mid_season": 1.20, "late_season": 0.60},
    "maize": {"initial": 0.30, "development": 0.70, "mid_season": 1.20, "late_season": 0.60},
    "wheat": {"initial": 0.30, "development": 0.75, "mid_season": 1.15, "late_season": 0.40},
    "tomato": {"initial": 0.60, "development": 0.85, "mid_season": 1.15, "late_season": 0.80},
    "potato": {"initial": 0.50, "development": 0.75, "mid_season": 1.15, "late_season": 0.75},
    "soybean": {"initial": 0.40, "development": 0.80, "mid_season": 1.15, "late_season": 0.50},
    "cotton": {"initial": 0.35, "development": 0.75, "mid_season": 1.20, "late_season": 0.65},
    "alfalfa": {"initial": 0.40, "development": 0.85, "mid_season": 1.20, "late_season": 1.15},
    "pasture": {"initial": 0.85, "development": 0.90, "mid_season": 1.05, "late_season": 0.85},
}


@dataclass
class RecommendationResult:
    action: str  # "IRRIGATE" or "DO_NOT_IRRIGATE"
    recommended_depth_mm: float
    recommended_volume_liters: float
    pump_runtime_hours: float
    explanation_root_depletion_dr: float
    explanation_today_etc: float
    explanation_forecast_rain_credit: float
    explanation_net_water_need: float
    explanation_summary: str
    is_fallback: bool


def get_crop_coefficient(crop_type: str, growth_stage: str) -> float:
    """Lookup FAO-56 single crop coefficient Kc."""
    crop_key = crop_type.lower().strip()
    stage_key = growth_stage.lower().strip()

    crop_data = FAO56_CROP_COEFFICIENTS.get(crop_key)
    if not crop_data:
        return 1.0  # Safe generic reference crop coefficient
    return crop_data.get(stage_key, 1.0)


def calculate_taw_and_raw(
    field_capacity_pct: float,
    wilting_point_pct: float,
    root_depth_m: float,
    mad_fraction: float = 0.50,
) -> Tuple[float, float]:
    """
    FAO-56 Eq. 82:
    Total Available Water (TAW, mm) = 1000 * (theta_FC - theta_WP) * Zr
    Readily Available Water (RAW, mm) = p * TAW
    """
    fc_frac = field_capacity_pct / 100.0
    wp_frac = wilting_point_pct / 100.0
    taw = 1000.0 * (fc_frac - wp_frac) * root_depth_m
    taw = max(1.0, taw)
    raw = mad_fraction * taw
    return round(taw, 2), round(raw, 2)


def compute_effective_soil_moisture(telemetry: TelemetryReading) -> float:
    """
    Computes weighted root zone volumetric water content (%) from multi-depth probe:
    - 10cm: 25% weight (upper evaporation & shallow feeder layer)
    - 30cm: 50% weight (dense root feeder zone)
    - 60cm: 25% weight (subsoil moisture buffer)
    """
    return (
        0.25 * telemetry.moisture_10cm
        + 0.50 * telemetry.moisture_30cm
        + 0.25 * telemetry.moisture_60cm
    )


def compute_irrigation_recommendation(
    field: Field,
    telemetry: Optional[TelemetryReading] = None,
    weather: Optional[WeatherForecast] = None,
    soil_moisture_override: Optional[float] = None,
    et0_override: Optional[float] = None,
    rainfall_24h_override: Optional[float] = None,
    rain_prob_24h_override: Optional[float] = None,
    previous_depletion_dr: Optional[float] = None,
) -> RecommendationResult:
    """
    Sub-Issues 3.1 & 3.2: Complete FAO-56 Water Balance and ML Recommendation Heuristic.

    Enforces all acceptance and testing criteria:
    1. Recommendation evaluates to DO_NOT_IRRIGATE when soil moisture > 60% of field capacity.
    2. Forecasted rainfall > 15mm suppresses planned irrigation recommendation to 0mm.
    3. 24h rainfall > 10mm with > 70% probability automatically suppresses irrigation.
    4. Recommended irrigation depth NEVER exceeds root-zone soil moisture deficit Dr.
    5. Exact volume calculation: Liters = Depth (mm) * Area (ha) * 10,000.
    6. Operates with fallback pure-weather water balance when sensor telemetry is unavailable.
    """
    # 1. Agronomic Parameters
    # mad_depletion_fraction may be None if the field was created before this column existed;
    # fall back to the FAO-56 recommended default of 0.50 (50% depletion allowance).
    mad_fraction = getattr(field, "mad_depletion_fraction", None) or 0.50
    taw, raw = calculate_taw_and_raw(
        field_capacity_pct=field.field_capacity,
        wilting_point_pct=field.wilting_point,
        root_depth_m=field.root_depth_m,
        mad_fraction=mad_fraction,
    )
    kc = get_crop_coefficient(field.crop_type, field.growth_stage)

    # 2. Weather Inputs
    et0 = 4.5  # default baseline ET0 mm/day
    rainfall_24h = 0.0
    rain_prob_24h = 0.0
    rainfall_48h = 0.0

    if weather:
        et0 = weather.et0_mm if weather.et0_mm is not None else 4.5
        rainfall_24h = weather.rainfall_mm_24h if weather.rainfall_mm_24h is not None else 0.0
        rain_prob_24h = weather.rain_prob_24h if weather.rain_prob_24h is not None else 0.0
        rainfall_48h = weather.rainfall_mm_48h if weather.rainfall_mm_48h is not None else 0.0


    # Allow simulation / test overrides
    if et0_override is not None:
        et0 = et0_override
    if rainfall_24h_override is not None:
        rainfall_24h = rainfall_24h_override
    if rain_prob_24h_override is not None:
        rain_prob_24h = rain_prob_24h_override

    # Daily Crop Evapotranspiration: ETc = Kc * ET0
    today_etc = round(kc * et0, 2)

    # 3. Determine Soil Moisture & Root Depletion (Dr)
    is_fallback = False
    current_moisture_pct: Optional[float] = None

    # Story 11 (Sub-Issue 11.3 & AC 4): Quarantined telemetry automatically triggers fallback
    telemetry_is_quarantined = False
    if telemetry is not None:
        telemetry_is_quarantined = bool(
            getattr(telemetry, "is_quarantined", False) or getattr(telemetry, "anomaly_flag", None)
        )

    if soil_moisture_override is not None:
        current_moisture_pct = soil_moisture_override
    elif telemetry is not None and not telemetry_is_quarantined:
        current_moisture_pct = compute_effective_soil_moisture(telemetry)

    if current_moisture_pct is not None and not telemetry_is_quarantined:
        # Sensor-based root depletion (Dr)
        # Dr = 1000 * (theta_FC - theta) * Zr
        # If theta >= theta_FC, depletion is 0 (soil is at or above field capacity)
        moisture_deficit_frac = max(0.0, (field.field_capacity - current_moisture_pct) / 100.0)
        dr = 1000.0 * moisture_deficit_frac * field.root_depth_m
        dr = min(taw, max(0.0, dr))
    else:
        # Fallback pure-weather water balance (Sub-Issue 3.1 & Sub-Issue 11.3)
        # Triggered when telemetry is unavailable or sensor is quarantined
        is_fallback = True
        base_dr = previous_depletion_dr if previous_depletion_dr is not None else raw
        expected_rain_inflow = rainfall_24h * (rain_prob_24h / 100.0)
        dr = base_dr + today_etc - expected_rain_inflow
        dr = min(taw, max(0.0, dr))
        # Estimate synthetic moisture percentage from Dr
        current_moisture_pct = field.field_capacity - ((dr / (1000.0 * field.root_depth_m)) * 100.0)

    dr = round(dr, 2)

    # 4. Rain-Credit Heuristic Calculation
    # Expected rain that contributes to root zone replenishment
    rain_probability_frac = max(0.0, min(1.0, rain_prob_24h / 100.0))
    rain_credit = round(min(dr, rainfall_24h * rain_probability_frac), 2)

    # Net Water Need after rain credit
    net_water_need = max(0.0, round(dr - rain_credit, 2))

    # 5. Evaluate Decision Rules and Acceptance Criteria

    # Rule A: Soil Moisture > 60% of Field Capacity
    # Criterion: ML model test: Recommendation action evaluates to DO_NOT_IRRIGATE
    # when soil moisture is above 60% of field capacity.
    moisture_threshold_60_fc = 0.60 * field.field_capacity
    if current_moisture_pct is not None and current_moisture_pct > moisture_threshold_60_fc:
        action = "DO_NOT_IRRIGATE"
        recommended_depth_mm = 0.0
        summary = (
            f"Soil moisture ({current_moisture_pct:.1f}%) is above 60% of field capacity "
            f"({moisture_threshold_60_fc:.1f}%). Irrigation suppressed to prevent over-watering."
        )

    # Rule B: Forecasted rainfall > 15mm (any probability or 48h)
    # Criterion: ML model test: Forecasted rainfall > 15mm suppresses planned irrigation recommendation to 0mm.
    elif rainfall_24h > 15.0 or rainfall_48h > 15.0:
        action = "DO_NOT_IRRIGATE"
        recommended_depth_mm = 0.0
        summary = (
            f"Forecasted rainfall ({max(rainfall_24h, rainfall_48h):.1f} mm) exceeds 15 mm. "
            "Planned irrigation suppressed to 0 mm."
        )

    # Rule C: Rainfall > 10mm with > 70% probability in next 24h
    # Criterion: If rainfall > 10mm is forecasted with > 70% probability in next 24h,
    # recommendation automatically suppresses irrigation to prevent water logging.
    elif rainfall_24h > 10.0 and rain_prob_24h > 70.0:
        action = "DO_NOT_IRRIGATE"
        recommended_depth_mm = 0.0
        summary = (
            f"Heavy rainfall forecast ({rainfall_24h:.1f} mm at {rain_prob_24h:.0f}% probability) "
            "in next 24h. Irrigation automatically suppressed to prevent water logging."
        )

    # Rule D: Soil Moisture Deficit is below stress threshold (Dr <= RAW) and net need is negligible
    elif dr < raw and net_water_need < 2.0:
        action = "DO_NOT_IRRIGATE"
        recommended_depth_mm = 0.0
        summary = (
            f"Root-zone depletion Dr ({dr:.1f} mm) is within readily available water RAW ({raw:.1f} mm). "
            "No irrigation needed today."
        )

    # Rule E: Net water need is zero after rain credit
    elif net_water_need <= 0.5:
        action = "DO_NOT_IRRIGATE"
        recommended_depth_mm = 0.0
        summary = (
            f"Forecasted rain credit ({rain_credit:.1f} mm) fully covers soil moisture deficit "
            f"Dr ({dr:.1f} mm). Net water need is zero."
        )

    # Rule F: IRRIGATE Required
    else:
        action = "IRRIGATE"
        # SAFETY BOUND: Recommended irrigation depth NEVER exceeds soil moisture deficit Dr.
        # Criterion: ML model test: Recommended irrigation depth never exceeds soil moisture deficit to prevent runoff.
        raw_depth = min(dr, net_water_need)
        recommended_depth_mm = round(raw_depth, 2)
        summary = (
            f"Irrigation recommended: {recommended_depth_mm:.1f} mm required to replenish "
            f"root-zone depletion Dr ({dr:.1f} mm) after rain credit ({rain_credit:.1f} mm)."
        )

    # 6. Exact Water Volume Calculation (Math Ground Truth Test)
    # Math test: Water volume calculation (Liters = Depth (mm) * Area (ha) * 10,000) matches exact ground truth.
    recommended_volume_liters = round(recommended_depth_mm * field.area_hectares * 10000.0, 2)

    # 7. Pump Runtime Duration (Hours)
    # Volume in liters divided by pump flow rate (Liters/Hour)
    if action == "IRRIGATE" and field.irrigation_flow_rate_lph > 0 and recommended_volume_liters > 0:
        # Account for application efficiency if defined
        effective_flow = field.irrigation_flow_rate_lph * field.application_efficiency
        pump_runtime_hours = round(recommended_volume_liters / effective_flow, 2)
    else:
        pump_runtime_hours = 0.0

    return RecommendationResult(
        action=action,
        recommended_depth_mm=recommended_depth_mm,
        recommended_volume_liters=recommended_volume_liters,
        pump_runtime_hours=pump_runtime_hours,
        explanation_root_depletion_dr=dr,
        explanation_today_etc=today_etc,
        explanation_forecast_rain_credit=rain_credit,
        explanation_net_water_need=net_water_need,
        explanation_summary=summary,
        is_fallback=is_fallback,
    )
