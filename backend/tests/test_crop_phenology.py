"""
ADDED (Story 12, Sub-Issue 12.3 — Phenological Stage & Dynamic Kc Calculator Service): unit tests for
app/services/crop_phenology.py — stage boundaries, FAO-56 Kc interpolation,
scaling to the actual season length, out-of-season dates, and consistency
with the recommendation engine's Kc table.

FIXES (Story 12):
  - [Growth stage labels] Each stage carries its display label ("Initial",
    "Crop Development", "Mid-Season", "Late Season", plus "Pre-Planting" /
    "Post-Harvest" outside the season).
  - [Corn mid-season at day 60] Corn reference season is now 140 days
    (25/35/50/30). test_corn_reaches_mid_season_at_day_60 covers the testing
    criterion; the other corn day/Kc expectations were recalculated.
"""
from datetime import date, timedelta

import pytest

from app.models import CropSeason
from app.services.crop_phenology import (
    FAO56_KC_PROFILES,
    compute_growth_stage,
    daily_kc_curve,
    growth_stage_for_season,
)
from app.services.recommendation_engine import FAO56_CROP_COEFFICIENTS

# Corn reference season is exactly 140 days: initial 0-25, development 25-60,
# mid-season 60-110, late season 110-140.
PLANTED = date(2026, 5, 1)
HARVEST = PLANTED + timedelta(days=140)


def corn_on(day: int):
    return compute_growth_stage("corn", PLANTED, HARVEST, PLANTED + timedelta(days=day))


# --- Testing criterion: corn transitions to Mid-Season at 60 days -----------
def test_corn_reaches_mid_season_at_day_60():
    assert corn_on(59).stage_label == "Crop Development"
    day_60 = corn_on(60)
    assert (day_60.stage, day_60.stage_label) == ("mid_season", "Mid-Season")
    assert day_60.kc == pytest.approx(1.20)


@pytest.mark.parametrize("day, stage, kc", [
    (0, "initial", 0.30),          # planting day
    (12, "initial", 0.30),         # Kc_ini held flat
    (25, "development", 0.30),     # development starts at Kc_ini
    (32, "development", 0.48),     # 20% through: 0.30 + 0.2 * (1.20 - 0.30)
    (53, "development", 1.02),     # 80% through: 0.30 + 0.8 * (1.20 - 0.30)
    (60, "mid_season", 1.20),      # Kc_mid reached
    (85, "mid_season", 1.20),      # Kc_mid held flat
    (110, "late_season", 1.20),    # decline starts from Kc_mid
    (125, "late_season", 0.90),    # halfway: (1.20 + 0.60) / 2
    (140, "late_season", 0.60),    # harvest day = Kc_end
])
def test_corn_stage_and_kc_by_day(day, stage, kc):
    result = corn_on(day)
    assert result.stage == stage
    assert result.kc == pytest.approx(kc)
    assert result.day_of_season == day


@pytest.mark.parametrize("day, label", [
    (-1, "Pre-Planting"),
    (10, "Initial"),
    (40, "Crop Development"),
    (90, "Mid-Season"),
    (125, "Late Season"),
    (141, "Post-Harvest"),
])
def test_stage_display_labels(day, label):
    assert corn_on(day).stage_label == label


def test_stage_progress_through_development():
    assert corn_on(32).stage_progress == pytest.approx(0.2)


def test_stage_lengths_scale_to_actual_season():
    # A 70-day corn season is half the reference: Mid-Season starts on day 30
    harvest = PLANTED + timedelta(days=70)
    assert compute_growth_stage("corn", PLANTED, harvest, PLANTED + timedelta(days=29)).stage == "development"
    result = compute_growth_stage("corn", PLANTED, harvest, PLANTED + timedelta(days=30))
    assert result.stage == "mid_season"
    assert result.kc == pytest.approx(1.20)
    assert result.season_length_days == 70


def test_before_planting_has_no_kc():
    result = corn_on(-3)
    assert (result.stage, result.kc, result.stage_progress) == ("pre_planting", None, None)


def test_after_harvest_has_no_kc():
    result = corn_on(141)
    assert (result.stage, result.kc) == ("post_harvest", None)


def test_crop_type_is_case_insensitive():
    assert compute_growth_stage(" Wheat ", PLANTED, HARVEST, PLANTED).kc == pytest.approx(0.30)


def test_unknown_crop_raises():
    with pytest.raises(ValueError, match="No FAO-56 Kc profile"):
        compute_growth_stage("banana", PLANTED, HARVEST, PLANTED)


def test_harvest_not_after_planting_raises():
    with pytest.raises(ValueError):
        compute_growth_stage("corn", PLANTED, PLANTED, PLANTED)


def test_daily_curve_covers_every_day_and_follows_fao_shape():
    curve = daily_kc_curve("corn", PLANTED, HARVEST)
    assert len(curve) == 141
    assert curve[0].on_date == PLANTED and curve[-1].on_date == HARVEST

    kcs = [r.kc for r in curve]
    peak = kcs.index(max(kcs))
    assert all(a <= b for a, b in zip(kcs[:peak], kcs[1:peak + 1]))  # never drops before the peak
    assert all(a >= b for a, b in zip(kcs[peak:], kcs[peak + 1:]))   # never rises after it
    assert list(dict.fromkeys(r.stage for r in curve)) == ["initial", "development", "mid_season", "late_season"]


def test_growth_stage_for_season_row():
    season = CropSeason(field_id="field-A", crop_type="tomato", planting_date=PLANTED,
                        expected_harvest_date=PLANTED + timedelta(days=135), status="active")
    result = growth_stage_for_season(season, PLANTED + timedelta(days=90))  # tomato mid: days 70-110
    assert (result.stage, result.kc) == ("mid_season", pytest.approx(1.15))


def test_profiles_match_recommendation_engine_table():
    """Both Kc tables must list the same crops with the same ini / mid / end values."""
    assert set(FAO56_KC_PROFILES) == set(FAO56_CROP_COEFFICIENTS)
    for crop, profile in FAO56_KC_PROFILES.items():
        engine = FAO56_CROP_COEFFICIENTS[crop]
        assert (profile.kc_ini, profile.kc_mid, profile.kc_end) == (
            engine["initial"], engine["mid_season"], engine["late_season"]
        ), crop
