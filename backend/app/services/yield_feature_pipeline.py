"""
Sub-Issue 7.1 (#32) — Agronomic ML Feature Engineering Pipeline.

Computes:
1. Cumulative Growing Degree Days (GDD) above crop-specific base temperature T_base.
2. Target thermal units required for crop maturity (GDD_target).
3. Cumulative Drought Stress Index (days and intensity of moisture deficit below MAD).
4. Soil profile features (field capacity, wilting point, soil water capacity).
5. Phenological growth stage integration and late-season weather projections.
"""

from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Dict, List, Optional, Tuple, Any

# Crop-specific agronomic thermal parameters (FAO-56 and USDA ARS benchmarks)
# T_base: Base temperature in Celsius below which physiological growth ceases.
# GDD_target: Accumulated thermal degree-days required to reach physiological maturity.
# Base yield potential: Average well-watered commercial yield potential in metric tonnes/ha.
CROP_AGRONOMIC_PROFILES: Dict[str, Dict[str, float]] = {
    "corn": {"t_base": 10.0, "t_upper": 30.0, "gdd_target": 1500.0, "potential_yield_t_ha": 10.5},
    "maize": {"t_base": 10.0, "t_upper": 30.0, "gdd_target": 1500.0, "potential_yield_t_ha": 10.5},
    "wheat": {"t_base": 4.0, "t_upper": 25.0, "gdd_target": 1350.0, "potential_yield_t_ha": 5.2},
    "soybean": {"t_base": 10.0, "t_upper": 30.0, "gdd_target": 1300.0, "potential_yield_t_ha": 3.6},
    "tomato": {"t_base": 10.0, "t_upper": 32.0, "gdd_target": 1200.0, "potential_yield_t_ha": 55.0},
    "potato": {"t_base": 7.0, "t_upper": 28.0, "gdd_target": 1150.0, "potential_yield_t_ha": 35.0},
    "cotton": {"t_base": 12.0, "t_upper": 35.0, "gdd_target": 1750.0, "potential_yield_t_ha": 3.2},
    "alfalfa": {"t_base": 5.0, "t_upper": 30.0, "gdd_target": 1000.0, "potential_yield_t_ha": 9.0},
    "pasture": {"t_base": 5.0, "t_upper": 28.0, "gdd_target": 950.0, "potential_yield_t_ha": 8.0},
}

SOIL_WATER_CAPACITIES: Dict[str, Dict[str, float]] = {
    "sand": {"fc": 15.0, "pwp": 6.0, "awc": 9.0},
    "sandy_loam": {"fc": 22.0, "pwp": 10.0, "awc": 12.0},
    "loam": {"fc": 32.0, "pwp": 14.0, "awc": 18.0},
    "silt_loam": {"fc": 34.0, "pwp": 15.0, "awc": 19.0},
    "clay_loam": {"fc": 36.0, "pwp": 18.0, "awc": 18.0},
    "clay": {"fc": 40.0, "pwp": 22.0, "awc": 18.0},
}


@dataclass
class AgronomicFeatureVector:
    crop_type: str
    accumulated_gdd: float
    gdd_target: float
    gdd_completion_ratio: float
    drought_stress_index: float
    days_below_mad: int
    days_elapsed: int
    mean_temperature_c: float
    total_rainfall_mm: float
    soil_type: str
    field_capacity: float
    wilting_point: float
    growth_stage: str
    projected_late_season_temp_c: float
    projected_late_season_rainfall_mm: float
    base_potential_yield: float = 10.5

    def to_feature_list(self) -> List[float]:
        """
        Converts the feature vector into a standardized numeric array for ML models.
        Encodes categorical variables (soil_type, growth_stage).
        """
        # Soil encoding (sand, loam, clay weights based on available water capacity)
        soil_key = self.soil_type.lower().replace("-", "_").strip()
        soil_profile = SOIL_WATER_CAPACITIES.get(soil_key, SOIL_WATER_CAPACITIES["loam"])
        awc = soil_profile["awc"]

        # Growth stage numeric progress: initial=0.1, development=0.4, mid_season=0.8, late_season=1.0
        stage_weights = {
            "pre_planting": 0.0,
            "initial": 0.2,
            "development": 0.5,
            "mid_season": 0.85,
            "late_season": 1.0,
            "post_harvest": 1.0,
        }
        stage_num = stage_weights.get(self.growth_stage.lower().strip(), 0.5)

        return [
            float(self.accumulated_gdd),
            float(self.gdd_completion_ratio),
            float(self.drought_stress_index),
            float(self.days_below_mad),
            float(self.days_elapsed),
            float(self.mean_temperature_c),
            float(self.total_rainfall_mm),
            float(self.field_capacity),
            float(self.wilting_point),
            float(awc),
            float(stage_num),
            float(self.projected_late_season_temp_c),
            float(self.projected_late_season_rainfall_mm),
            float(self.base_potential_yield),
        ]



def compute_daily_gdd(
    t_max: float,
    t_min: float,
    t_base: float = 10.0,
    t_upper: Optional[float] = None,
) -> float:
    """
    Computes Growing Degree Days for a single day using standard agronomic thermal formula.
    GDD = max(((T_max + T_min) / 2) - T_base, 0.0).
    If T_upper is provided, temperatures above T_upper are capped (e.g. 30°C for corn).
    """
    if t_upper is not None:
        t_max_eff = min(t_max, t_upper)
        t_min_eff = min(t_min, t_upper)
    else:
        t_max_eff = t_max
        t_min_eff = t_min

    # Base cutoff
    t_max_eff = max(t_max_eff, t_base)
    t_min_eff = max(t_min_eff, t_base)

    t_mean = (t_max_eff + t_min_eff) / 2.0
    gdd = max(t_mean - t_base, 0.0)
    return round(gdd, 2)


def compute_cumulative_gdd(
    temperature_records: List[Tuple[float, float]],  # List of (t_max, t_min) or (temp, temp)
    crop_type: str = "corn",
) -> float:
    """
    Computes cumulative GDD across a sequence of daily temperature readings for a crop.
    """
    crop_key = crop_type.lower().strip()
    profile = CROP_AGRONOMIC_PROFILES.get(crop_key, CROP_AGRONOMIC_PROFILES["corn"])
    t_base = profile["t_base"]
    t_upper = profile.get("t_upper")

    total_gdd = 0.0
    for t_max, t_min in temperature_records:
        total_gdd += compute_daily_gdd(t_max, t_min, t_base=t_base, t_upper=t_upper)

    return round(total_gdd, 2)


def compute_drought_stress_index(
    moisture_series: List[float],
    field_capacity: float,
    wilting_point: float,
    mad_fraction: float = 0.50,
) -> Tuple[float, int]:
    """
    Calculates the cumulative drought stress index and total days spent below MAD.
    
    Agronomic definition:
    MAD threshold = Field Capacity - (mad_fraction * (Field Capacity - Wilting Point)).
    If moisture drops below MAD threshold, crop begins experiencing transpiration reduction.
    If moisture approaches wilting point, drought stress is severe (intensity = 1.0+).
    
    Returns:
      (cumulative_drought_stress_index, days_below_mad)
    """
    if field_capacity <= wilting_point:
        field_capacity = wilting_point + 15.0

    raw_mad = field_capacity - (mad_fraction * (field_capacity - wilting_point))
    # Safety clamp: MAD cannot be below wilting point
    mad_threshold = max(raw_mad, wilting_point + 1.0)

    cumulative_stress = 0.0
    days_below_mad = 0

    for moisture in moisture_series:
        if moisture < mad_threshold:
            days_below_mad += 1
            # Stress intensity scales from 0.0 at MAD threshold to 1.0 at Wilting Point
            stress_intensity = (mad_threshold - moisture) / (mad_threshold - wilting_point)
            # Below wilting point, stress exponentially compounds
            if moisture < wilting_point:
                stress_intensity += (wilting_point - moisture) / 5.0
            cumulative_stress += max(0.0, stress_intensity)

    return round(cumulative_stress, 2), days_below_mad


def extract_field_agronomic_features(
    crop_type: str,
    soil_type: str,
    field_capacity: float,
    wilting_point: float,
    growth_stage: str,
    daily_temperatures: List[Tuple[float, float]],
    daily_moistures: List[float],
    daily_rainfalls: List[float],
    projected_temp_c: float = 22.0,
    projected_rain_mm: float = 25.0,
    mad_fraction: float = 0.50,
) -> AgronomicFeatureVector:
    """
    Synthesizes historical sensor telemetry and weather forecasts into the complete
    agronomic feature vector used by the ML yield regressor.
    """
    crop_key = crop_type.lower().strip()
    profile = CROP_AGRONOMIC_PROFILES.get(crop_key, CROP_AGRONOMIC_PROFILES["corn"])
    gdd_target = profile["gdd_target"]
    potential_yield = profile.get("potential_yield_t_ha", 10.5)

    accumulated_gdd = compute_cumulative_gdd(daily_temperatures, crop_type=crop_key)
    drought_index, days_below_mad = compute_drought_stress_index(
        moisture_series=daily_moistures,
        field_capacity=field_capacity,
        wilting_point=wilting_point,
        mad_fraction=mad_fraction,
    )

    days_elapsed = len(daily_temperatures)
    gdd_completion_ratio = min(1.2, accumulated_gdd / max(1.0, gdd_target))

    if daily_temperatures:
        mean_temp = sum((t1 + t2) / 2.0 for t1, t2 in daily_temperatures) / len(daily_temperatures)
    else:
        mean_temp = 20.0

    total_rain = sum(daily_rainfalls) if daily_rainfalls else 0.0

    return AgronomicFeatureVector(
        crop_type=crop_key,
        accumulated_gdd=round(accumulated_gdd, 1),
        gdd_target=gdd_target,
        gdd_completion_ratio=round(gdd_completion_ratio, 3),
        drought_stress_index=round(drought_index, 2),
        days_below_mad=days_below_mad,
        days_elapsed=days_elapsed,
        mean_temperature_c=round(mean_temp, 1),
        total_rainfall_mm=round(total_rain, 1),
        soil_type=soil_type,
        field_capacity=field_capacity,
        wilting_point=wilting_point,
        growth_stage=growth_stage,
        projected_late_season_temp_c=projected_temp_c,
        projected_late_season_rainfall_mm=projected_rain_mm,
        base_potential_yield=potential_yield,
    )
