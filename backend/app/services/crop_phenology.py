"""
Crop phenology service — growth-stage progression and daily FAO-56 Kc.

ADDED (Story 12, Sub-Issue 12.3 — Phenological Stage & Dynamic Kc Calculator Service):
  - FAO56_KC_PROFILES: per-crop Kc_ini / Kc_mid / Kc_end plus reference stage
    lengths (days) for the four FAO-56 stages: initial, development,
    mid_season, late_season. Kc values match the engine's existing
    FAO56_CROP_COEFFICIENTS table (initial / mid_season / late_season).
  - compute_growth_stage(): for any date, returns the stage, day of season,
    progress through the stage, and the interpolated daily Kc.
  - daily_kc_curve(): the Kc value for every day from planting to harvest.

How Kc is interpolated (FAO-56 Chapter 6, Fig. 25 / Eq. 66):
  initial      Kc = Kc_ini                                  (flat)
  development  Kc = Kc_ini -> Kc_mid                        (linear rise)
  mid_season   Kc = Kc_mid                                  (flat)
  late_season  Kc = Kc_mid -> Kc_end                        (linear decline)

Stage lengths are scaled to the season's actual planting -> expected harvest
span: FAO-56 Table 11 lengths are typical for one region and planting date,
but the *proportions* between stages are stable. A 70-day corn season uses
the same stage proportions as the 140-day reference, so every stage is half
as long.

FIXES (Story 12):
  - [Growth stage labels] GrowthStageResult.stage_label gives the display
    name from the acceptance criteria ("Initial", "Crop Development",
    "Mid-Season", "Late Season"). `stage` keeps the internal keys, which the
    recommendation engine's Kc table also uses.
  - [Corn mid-season at day 60] Corn/maize reference stage lengths changed
    from 30/40/50/30 (150 d) to 25/35/50/30 (140 d), so initial +
    development = 60 days and Mid-Season starts on day 60, as the Story 12
    testing criteria require. Kc values are unchanged. These lengths were
    chosen to meet the criterion, not taken from a specific FAO-56 Table 11 row.
"""
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict, List, Optional

STAGES = ("initial", "development", "mid_season", "late_season")

STAGE_LABELS = {
    "pre_planting": "Pre-Planting",
    "initial": "Initial",
    "development": "Crop Development",
    "mid_season": "Mid-Season",
    "late_season": "Late Season",
    "post_harvest": "Post-Harvest",
}


@dataclass(frozen=True)
class KcProfile:
    kc_ini: float
    kc_mid: float
    kc_end: float
    # Reference stage lengths in days: (L_ini, L_dev, L_mid, L_late)
    stage_days: tuple


# Kc values: FAO-56 Table 12. Stage lengths: FAO-56 Table 11 (typical region).
# Corn: Mid-Season starts on day 60 (Story 12 testing criteria).
_CORN = KcProfile(0.30, 1.20, 0.60, (25, 35, 50, 30))  # grain maize, 140 d

FAO56_KC_PROFILES: Dict[str, KcProfile] = {
    "corn": _CORN,
    "maize": _CORN,
    "wheat": KcProfile(0.30, 1.15, 0.40, (20, 25, 60, 30)),     # spring wheat, 135 d
    "tomato": KcProfile(0.60, 1.15, 0.80, (30, 40, 40, 25)),    # 135 d
    "potato": KcProfile(0.50, 1.15, 0.75, (25, 30, 45, 30)),    # 130 d
    "soybean": KcProfile(0.40, 1.15, 0.50, (20, 30, 60, 25)),   # 135 d
    "cotton": KcProfile(0.35, 1.20, 0.65, (30, 50, 60, 55)),    # 195 d
    # Perennials have no single FAO-56 cycle; these are approximations.
    "alfalfa": KcProfile(0.40, 1.20, 1.15, (10, 30, 25, 10)),   # one cutting cycle
    "pasture": KcProfile(0.85, 1.05, 0.85, (20, 30, 90, 40)),
}


@dataclass(frozen=True)
class GrowthStageResult:
    on_date: date
    stage: str                      # one of STAGES, or "pre_planting" / "post_harvest"
    stage_label: str                # display name, e.g. "Mid-Season"
    day_of_season: int              # days since planting (planting day = 0)
    season_length_days: int
    stage_progress: Optional[float]  # 0.0-1.0 through the current stage; None outside the season
    kc: Optional[float]             # interpolated daily Kc; None outside the season


def get_kc_profile(crop_type: str) -> KcProfile:
    profile = FAO56_KC_PROFILES.get(crop_type.strip().lower())
    if profile is None:
        raise ValueError(f"No FAO-56 Kc profile for crop_type '{crop_type}'")
    return profile


def _scaled_stage_lengths(profile: KcProfile, season_length_days: int) -> List[float]:
    scale = season_length_days / sum(profile.stage_days)
    return [d * scale for d in profile.stage_days]


def compute_growth_stage(
    crop_type: str,
    planting_date: date,
    expected_harvest_date: date,
    on_date: date,
) -> GrowthStageResult:
    """Growth stage and interpolated FAO-56 Kc for `on_date`."""
    if expected_harvest_date <= planting_date:
        raise ValueError("expected_harvest_date must be after planting_date")

    profile = get_kc_profile(crop_type)
    season_length = (expected_harvest_date - planting_date).days
    day = (on_date - planting_date).days

    if day < 0 or day > season_length:
        stage = "pre_planting" if day < 0 else "post_harvest"
        return GrowthStageResult(
            on_date=on_date,
            stage=stage,
            stage_label=STAGE_LABELS[stage],
            day_of_season=day,
            season_length_days=season_length,
            stage_progress=None,
            kc=None,
        )

    l_ini, l_dev, l_mid, l_late = _scaled_stage_lengths(profile, season_length)
    end_ini = l_ini
    end_dev = end_ini + l_dev
    end_mid = end_dev + l_mid

    if day < end_ini:
        stage, progress = "initial", day / l_ini
        kc = profile.kc_ini
    elif day < end_dev:
        stage, progress = "development", (day - end_ini) / l_dev
        kc = profile.kc_ini + progress * (profile.kc_mid - profile.kc_ini)
    elif day < end_mid:
        stage, progress = "mid_season", (day - end_dev) / l_mid
        kc = profile.kc_mid
    else:
        stage, progress = "late_season", (day - end_mid) / l_late
        kc = profile.kc_mid + progress * (profile.kc_end - profile.kc_mid)

    return GrowthStageResult(
        on_date=on_date,
        stage=stage,
        stage_label=STAGE_LABELS[stage],
        day_of_season=day,
        season_length_days=season_length,
        stage_progress=round(progress, 4),
        kc=round(kc, 3),
    )


def daily_kc_curve(crop_type: str, planting_date: date, expected_harvest_date: date) -> List[GrowthStageResult]:
    """One result per day from planting_date to expected_harvest_date inclusive."""
    season_length = (expected_harvest_date - planting_date).days
    return [
        compute_growth_stage(crop_type, planting_date, expected_harvest_date, planting_date + timedelta(days=i))
        for i in range(season_length + 1)
    ]


def growth_stage_for_season(season, on_date: date) -> GrowthStageResult:
    """Convenience wrapper for a models.CropSeason row."""
    return compute_growth_stage(season.crop_type, season.planting_date, season.expected_harvest_date, on_date)
