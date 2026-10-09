"""
ADDED (Story 12, Sub-Issue 12.1): schema tests for crop_seasons.
  - Only one 'active' season per field (unique partial index), while any
    number of planned/completed/cancelled seasons are allowed.
  - Foreign key to fields, status CHECK, and harvest-after-planting CHECK.
"""
from datetime import date

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import CropSeason, Field


@pytest.fixture
def two_fields(db_session):
    db_session.add_all([
        Field(field_id="field-A", name="North Block", area_hectares=5.0),
        Field(field_id="field-B", name="South Block", area_hectares=3.0),
    ])
    db_session.commit()


def season(field_id="field-A", status="active", planted=date(2026, 5, 1), harvest=date(2026, 9, 15), crop="corn"):
    return CropSeason(
        field_id=field_id,
        crop_type=crop,
        planting_date=planted,
        expected_harvest_date=harvest,
        status=status,
    )


def test_active_season_is_stored(db_session, two_fields):
    db_session.add(season())
    db_session.commit()
    stored = db_session.query(CropSeason).one()
    assert (stored.field_id, stored.crop_type, stored.status) == ("field-A", "corn", "active")


def test_second_active_season_on_same_field_is_rejected(db_session, two_fields):
    db_session.add(season())
    db_session.commit()
    db_session.add(season(crop="wheat", planted=date(2026, 6, 1), harvest=date(2026, 10, 1)))
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_each_field_can_have_its_own_active_season(db_session, two_fields):
    db_session.add_all([season("field-A"), season("field-B")])
    db_session.commit()
    assert db_session.query(CropSeason).filter_by(status="active").count() == 2


def test_inactive_seasons_do_not_count_toward_uniqueness(db_session, two_fields):
    db_session.add_all([
        season(status="completed", planted=date(2025, 5, 1), harvest=date(2025, 9, 15)),
        season(status="completed", planted=date(2024, 5, 1), harvest=date(2024, 9, 15)),
        season(status="cancelled", planted=date(2026, 4, 1), harvest=date(2026, 8, 1)),
        season(status="planned", planted=date(2027, 5, 1), harvest=date(2027, 9, 15)),
        season(status="active"),
    ])
    db_session.commit()
    assert db_session.query(CropSeason).count() == 5


def test_new_season_can_be_activated_after_previous_completes(db_session, two_fields):
    first = season()
    db_session.add(first)
    db_session.commit()

    first.status = "completed"
    db_session.add(season(crop="wheat", planted=date(2026, 10, 1), harvest=date(2027, 7, 1)))
    db_session.commit()

    active = db_session.query(CropSeason).filter_by(field_id="field-A", status="active").one()
    assert active.crop_type == "wheat"


def test_season_for_unknown_field_is_rejected(db_session, two_fields):
    db_session.add(season(field_id="field-does-not-exist"))
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_unknown_status_is_rejected(db_session, two_fields):
    db_session.add(season(status="growing"))
    with pytest.raises(IntegrityError):
        db_session.commit()


@pytest.mark.parametrize("harvest", [date(2026, 5, 1), date(2026, 4, 1)])
def test_harvest_not_after_planting_is_rejected(db_session, two_fields, harvest):
    db_session.add(season(planted=date(2026, 5, 1), harvest=harvest))
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_status_defaults_to_planned(db_session, two_fields):
    db_session.add(CropSeason(
        field_id="field-A", crop_type="tomato",
        planting_date=date(2027, 3, 1), expected_harvest_date=date(2027, 7, 1),
    ))
    db_session.commit()
    assert db_session.query(CropSeason).one().status == "planned"
