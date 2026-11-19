"""
FIXES (Story 1 audit):
  - [Fix #4] create_readings: ONE multi-row INSERT ... ON CONFLICT DO NOTHING
    per request (batch insert) instead of one INSERT + COMMIT + SELECT per
    reading. A retried packet with the same (device_id, timestamp) primary
    key is silently skipped instead of erroring.
  - [Fix #5] get_history: optional start/end timestamp range filters.
  - [Fix #6] get_history_buckets: hourly/daily rollups computed in SQL
    (date_trunc on Postgres, strftime on the SQLite dev/test fallback).

ADDED (Story 12, Crop Season APIs):
  - create_crop_season: inserts a season; raises ActiveSeasonConflict if the
    field already has an active season. Checked up front for a clear error,
    and also caught from the unique partial index in case two requests race.
  - get_active_crop_season / list_crop_seasons: current season and full
    season history (newest planting first).

ADDED (Story 12, Sub-Issue 12.4 — Crop Cycle Tests):
  - update_crop_season_status: moves a season through its lifecycle
    (planned -> active/cancelled, active -> completed/cancelled; completed and
    cancelled are final). Raises InvalidSeasonTransition for anything else and
    ActiveSeasonConflict when activating while another season is active.
    Needed so harvest-completion transitions can be tested.
  - get_crop_season: one season by id, scoped to its field.

FIXES (Story 12):
  - [Harvest with yield] harvest_crop_season: active -> completed, recording
    actual_harvest_date and final_yield_t_per_ha. Only an active season can be
    harvested (InvalidSeasonTransition otherwise); the harvest date must be
    after planting (InvalidHarvestDate).
  - update_crop_season_status no longer allows active -> completed: completion
    goes through harvest_crop_season so the yield is always recorded.
  - [History of completed seasons] list_crop_seasons takes a status filter
    (None = all statuses) and orders newest first by actual harvest date,
    falling back to planting date for seasons not yet harvested.

ADDED (Story 14, Sub-Issue 14.2 - Agronomist Portfolio):
  - list_assigned_fields: active fields of every farmer the agronomist is
    actively assigned to (revoked_at IS NULL), via assignments -> users ->
    farms -> fields, returned with farm and farmer. Only active users with
    role 'farmer' count (the DB can't check roles across tables).
  - latest_readings_by_field / latest_forecasts_by_field /
    latest_inspection_notes_by_field: newest row per field for a list of
    field ids, one query each (same pattern as the batch pipeline), so the
    portfolio doesn't run 3 queries per field.

ADDED (Story 14, Sub-Issue 14.3 - Field Inspection Notes API):
  - get_field_owner_id: the farmer who owns a field (field -> farm ->
    owner), or None when the field has no farm yet.
  - is_actively_assigned: True when the agronomist has a non-revoked
    assignment to that farmer.
  - create_inspection_note / list_inspection_notes: insert a note; list a
    field's notes newest first (inspected_at DESC, id DESC), each with its
    author's full name, with limit/offset paging.

ADDED (Story 5, Sub-Issue 5.1 - Users, Roles, Permissions & Audit Schema):
  - User ids are UUIDs now (type hints updated).
  - list_assigned_fields checks the farmer role through user_roles
    (User.roles) instead of the removed users.role column.

ADDED (Story 5, Sub-Issue 5.3 - RBAC Guard Dependencies & Audit Logging Middleware):
  - create_or_update_field only changes farm_id when the request sets it,
    so updating a field without farm_id doesn't detach it from its farm.
  - list_visible_fields: GET /fields for the current user (admin: all
    active fields; farmer: fields on their own farms; agronomist: fields
    of actively assigned clients).
  - farm_owned_by: does this farm belong to this farmer?
  - deactivate_field: soft delete (is_active = False) for DELETE /fields/{id}.
  - set_user_roles: replace a user's roles (admin endpoint), recording who
    assigned them.
"""
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import func, literal_column
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from . import models, schemas


def _insert_ignoring_duplicates(db: Session, table):
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    elif dialect == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    else:
        raise NotImplementedError(f"Unsupported database dialect: {dialect}")
    return insert(table)


def create_readings(db: Session, readings: List[schemas.TelemetryIngestRequest]) -> None:
    stmt = (
        _insert_ignoring_duplicates(db, models.TelemetryReading)
        .values([r.model_dump() for r in readings])
        .on_conflict_do_nothing(index_elements=["device_id", "timestamp"])
    )
    db.execute(stmt)
    db.commit()


def get_latest_reading(db: Session, field_id: str, exclude_quarantined: bool = False):
    # Served by the (field_id, timestamp DESC) index — Criterion 4 / 5's
    # performance guarantee.
    query = db.query(models.TelemetryReading).filter(models.TelemetryReading.field_id == field_id)
    if exclude_quarantined:
        query = query.filter(models.TelemetryReading.is_quarantined == False)
    return query.order_by(models.TelemetryReading.timestamp.desc()).first()


def _filter_range(query, start: Optional[datetime], end: Optional[datetime]):
    ts = models.TelemetryReading.timestamp
    if start is not None:
        query = query.filter(ts >= start)
    if end is not None:
        query = query.filter(ts <= end)
    return query


def get_history(
    db: Session,
    field_id: str,
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
    limit: int = 500,
):
    query = db.query(models.TelemetryReading).filter(models.TelemetryReading.field_id == field_id)
    return (
        _filter_range(query, start, end)
        .order_by(models.TelemetryReading.timestamp.desc())
        .limit(limit)
        .all()
    )


_PG_TRUNC_UNIT = {"hourly": "'hour'", "daily": "'day'"}
_SQLITE_BUCKET_FORMAT = {"hourly": "%Y-%m-%d %H:00:00", "daily": "%Y-%m-%d 00:00:00"}


def _bucket_expr(db: Session, aggregation: str):
    ts = models.TelemetryReading.timestamp
    if db.get_bind().dialect.name == "postgresql":
        # Literal unit (not a bind param) so SELECT and GROUP BY are the
        # identical expression; values come from the fixed dict above.
        return func.date_trunc(literal_column(_PG_TRUNC_UNIT[aggregation]), ts)
    return func.strftime(_SQLITE_BUCKET_FORMAT[aggregation], ts)


def get_history_buckets(
    db: Session,
    field_id: str,
    aggregation: str,
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
    limit: int = 500,
) -> List[schemas.TelemetryBucketOut]:
    r = models.TelemetryReading
    bucket = _bucket_expr(db, aggregation).label("bucket_start")
    query = db.query(
        bucket,
        func.count().label("reading_count"),
        func.avg(r.moisture_10cm).label("avg_moisture_10cm"),
        func.avg(r.moisture_30cm).label("avg_moisture_30cm"),
        func.avg(r.moisture_60cm).label("avg_moisture_60cm"),
        func.avg(r.soil_temperature_c).label("avg_soil_temperature_c"),
        func.avg(r.battery_voltage).label("avg_battery_voltage"),
    ).filter(r.field_id == field_id)
    rows = (
        _filter_range(query, start, end)
        .group_by(bucket)
        .order_by(bucket.desc())
        .limit(limit)
        .all()
    )

    buckets = []
    for row in rows:
        data = row._asdict()
        bucket_start = data["bucket_start"]
        if isinstance(bucket_start, str):  # SQLite strftime returns text
            bucket_start = datetime.fromisoformat(bucket_start)
        if bucket_start.tzinfo is None:
            bucket_start = bucket_start.replace(tzinfo=timezone.utc)
        data["bucket_start"] = bucket_start
        buckets.append(schemas.TelemetryBucketOut(**data))
    return buckets


# ============================================================================
# Field & Recommendation CRUD
# ============================================================================

def create_or_update_field(db: Session, field_in: schemas.FieldCreate) -> models.Field:
    db_field = db.query(models.Field).filter(models.Field.field_id == field_in.field_id).first()
    values = field_in.model_dump()
    if "farm_id" not in field_in.model_fields_set:
        values.pop("farm_id")  # not sent: keep the field's current farm
    if db_field:
        for k, v in values.items():
            setattr(db_field, k, v)
    else:
        db_field = models.Field(**values)
        db.add(db_field)
    db.commit()
    db.refresh(db_field)
    return db_field


def get_field(db: Session, field_id: str) -> models.Field:
    return db.query(models.Field).filter(models.Field.field_id == field_id).first()


def list_active_fields(db: Session):
    return db.query(models.Field).filter(models.Field.is_active == True).all()


def list_visible_fields(db: Session, user: models.User) -> List[models.Field]:
    """Story 5.3: the active fields this user may see."""
    if user.has_role("admin"):
        return list_active_fields(db)
    visible = {}
    if user.has_role("farmer"):
        own = (
            db.query(models.Field)
            .join(models.Farm, models.Field.farm_id == models.Farm.id)
            .filter(models.Farm.owner_user_id == user.id, models.Field.is_active.is_(True))
            .all()
        )
        visible.update({f.field_id: f for f in own})
    if user.has_role("agronomist"):
        visible.update({f.field_id: f for f, _farm, _farmer in list_assigned_fields(db, user.id)})
    return sorted(visible.values(), key=lambda f: f.field_id)


def farm_owned_by(db: Session, farm_id: int, user_id: uuid.UUID) -> bool:
    farm = db.get(models.Farm, farm_id)
    return farm is not None and farm.owner_user_id == user_id


def deactivate_field(db: Session, field: models.Field) -> None:
    field.is_active = False
    db.commit()


def set_user_roles(
    db: Session, user: models.User, role_names: List[str], assigned_by: uuid.UUID,
) -> models.User:
    """Replace the user's roles with exactly `role_names`."""
    roles = db.query(models.Role).filter(models.Role.name.in_(role_names)).all()
    db.query(models.UserRole).filter(models.UserRole.user_id == user.id).delete()
    db.add_all([models.UserRole(user_id=user.id, role_id=r.id, assigned_by=assigned_by) for r in roles])
    db.commit()
    db.refresh(user)
    db.expire(user, ["roles"])
    return user


def create_weather_forecast(db: Session, forecast_in: schemas.WeatherForecastCreate) -> models.WeatherForecast:
    db_wf = models.WeatherForecast(**forecast_in.model_dump())
    db.add(db_wf)
    db.commit()
    db.refresh(db_wf)
    return db_wf


def get_latest_weather_forecast(db: Session, field_id: str):
    return (
        db.query(models.WeatherForecast)
        .filter(models.WeatherForecast.field_id == field_id)
        .order_by(models.WeatherForecast.forecast_date.desc())
        .first()
    )


def save_recommendation(db: Session, rec_model: models.IrrigationRecommendation) -> models.IrrigationRecommendation:
    db.add(rec_model)
    db.commit()
    db.refresh(rec_model)
    return rec_model


def get_latest_recommendation(db: Session, field_id: str):
    return (
        db.query(models.IrrigationRecommendation)
        .filter(models.IrrigationRecommendation.field_id == field_id)
        .order_by(models.IrrigationRecommendation.timestamp.desc())
        .first()
    )


# ============================================================================
# Story 12 — Crop Season CRUD
# ============================================================================

class ActiveSeasonConflict(Exception):
    """The field already has an active crop season."""


def get_active_crop_season(db: Session, field_id: str) -> Optional[models.CropSeason]:
    return (
        db.query(models.CropSeason)
        .filter(models.CropSeason.field_id == field_id, models.CropSeason.status == "active")
        .first()
    )


def list_crop_seasons(db: Session, field_id: str, status: Optional[str] = None) -> List[models.CropSeason]:
    """Seasons for a field, newest first. `status=None` returns every status."""
    s = models.CropSeason
    query = db.query(s).filter(s.field_id == field_id)
    if status is not None:
        query = query.filter(s.status == status)
    return (
        query.order_by(
            func.coalesce(s.actual_harvest_date, s.planting_date).desc(),
            s.planting_date.desc(),
            s.id.desc(),
        )
        .all()
    )


def create_crop_season(db: Session, field_id: str, season_in: schemas.CropSeasonCreate) -> models.CropSeason:
    if season_in.status == "active" and get_active_crop_season(db, field_id) is not None:
        raise ActiveSeasonConflict(field_id)

    season = models.CropSeason(field_id=field_id, **season_in.model_dump())
    db.add(season)
    try:
        db.commit()
    except IntegrityError:
        # Another request activated a season between our check and insert
        db.rollback()
        if season_in.status == "active":
            raise ActiveSeasonConflict(field_id)
        raise
    db.refresh(season)
    return season


class InvalidSeasonTransition(Exception):
    """The requested status change isn't allowed from the season's current status."""


# Status changes allowed via update_crop_season_status. active -> completed is
# done by harvest_crop_season instead, so the harvest data is always recorded.
ALLOWED_SEASON_TRANSITIONS = {
    "planned": {"active", "cancelled"},
    "active": {"cancelled"},
    "completed": set(),
    "cancelled": set(),
}


def get_crop_season(db: Session, field_id: str, season_id: int) -> Optional[models.CropSeason]:
    return (
        db.query(models.CropSeason)
        .filter(models.CropSeason.field_id == field_id, models.CropSeason.id == season_id)
        .first()
    )


def update_crop_season_status(db: Session, season: models.CropSeason, new_status: str) -> models.CropSeason:
    if new_status not in ALLOWED_SEASON_TRANSITIONS[season.status]:
        raise InvalidSeasonTransition(f"{season.status} -> {new_status}")
    if new_status == "active" and get_active_crop_season(db, season.field_id) is not None:
        raise ActiveSeasonConflict(season.field_id)

    season.status = new_status
    try:
        db.commit()
    except IntegrityError:
        # Another request activated a season between our check and update
        db.rollback()
        raise ActiveSeasonConflict(season.field_id)
    db.refresh(season)
    return season


class InvalidHarvestDate(Exception):
    """actual_harvest_date is not after the season's planting_date."""


def harvest_crop_season(
    db: Session, season: models.CropSeason, harvest_in: schemas.CropSeasonHarvest
) -> models.CropSeason:
    if season.status != "active":
        raise InvalidSeasonTransition(f"{season.status} -> completed")
    if harvest_in.actual_harvest_date <= season.planting_date:
        raise InvalidHarvestDate(
            f"actual_harvest_date must be after planting_date ({season.planting_date})"
        )

    season.status = "completed"
    season.actual_harvest_date = harvest_in.actual_harvest_date
    season.final_yield_t_per_ha = harvest_in.final_yield_t_per_ha
    db.commit()
    db.refresh(season)
    return season


# ─────────────────────────────────────────────────────────────────────────────
# Story 11 (Sensor Anomaly Event & Quarantine CRUD)
# ─────────────────────────────────────────────────────────────────────────────

def create_anomaly_event(db: Session, event: models.SensorAnomalyEvent) -> models.SensorAnomalyEvent:
    """Logs an anomaly event for auditing and troubleshooting."""
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def list_anomaly_events(
    db: Session,
    device_id: Optional[str] = None,
    field_id: Optional[str] = None,
    limit: int = 50,
) -> List[models.SensorAnomalyEvent]:
    query = db.query(models.SensorAnomalyEvent)
    if device_id:
        query = query.filter(models.SensorAnomalyEvent.device_id == device_id)
    if field_id:
        query = query.filter(models.SensorAnomalyEvent.field_id == field_id)
    return query.order_by(models.SensorAnomalyEvent.timestamp.desc()).limit(limit).all()


def get_device_by_id(db: Session, device_id: str) -> Optional[models.SensorDevice]:
    return db.query(models.SensorDevice).filter(models.SensorDevice.device_id == device_id).first()


def quarantine_device(
    db: Session,
    device_id: str,
    reason: str,
) -> Optional[models.SensorDevice]:
    """Flags a device as quarantined and records the reason."""
    device = get_device_by_id(db, device_id)
    if not device:
        return None
    device.is_quarantined = True
    device.quarantine_reason = reason
    device.quarantined_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(device)
    return device


def unquarantine_device(db: Session, device_id: str) -> Optional[models.SensorDevice]:
    """Clears quarantine after hardware inspection or battery replacement."""
    device = get_device_by_id(db, device_id)
    if not device:
        return None
    device.is_quarantined = False
    device.quarantine_reason = None
    device.quarantined_at = None
    device.health_index = 100.0
    db.commit()
    db.refresh(device)
    return device


def update_device_health(
    db: Session,
    device_id: str,
    health_index: float,
    battery_status: str,
    estimated_days: Optional[float] = None,
) -> Optional[models.SensorDevice]:
    device = get_device_by_id(db, device_id)
    if not device:
        return None
    device.health_index = health_index
    device.battery_health_status = battery_status
    if estimated_days is not None:
        device.estimated_battery_days_remaining = estimated_days
    db.commit()
    db.refresh(device)
    return device


def is_device_quarantined(db: Session, device_id: str) -> bool:
    dev = get_device_by_id(db, device_id)
    return bool(dev and dev.is_quarantined)


def get_recent_readings_for_device(
    db: Session,
    device_id: str,
    limit: int = 40,
) -> List[models.TelemetryReading]:
    return (
        db.query(models.TelemetryReading)
        .filter(models.TelemetryReading.device_id == device_id)
        .order_by(models.TelemetryReading.timestamp.asc())
        .limit(limit)
        .all()
    )



# ============================================================================
# Story 14 (Sub-Issue 14.2) — Agronomist Portfolio
# ============================================================================

def list_assigned_fields(db: Session, agronomist_user_id: uuid.UUID):
    """(Field, Farm, farmer User) rows for the agronomist's active clients."""
    Farmer = models.User
    return (
        db.query(models.Field, models.Farm, Farmer)
        .join(models.Farm, models.Field.farm_id == models.Farm.id)
        .join(Farmer, models.Farm.owner_user_id == Farmer.id)
        .join(
            models.AgronomistClientAssignment,
            models.AgronomistClientAssignment.farmer_user_id == Farmer.id,
        )
        .filter(
            models.AgronomistClientAssignment.agronomist_user_id == agronomist_user_id,
            models.AgronomistClientAssignment.revoked_at.is_(None),
            Farmer.roles.any(models.Role.name == "farmer"),
            Farmer.is_active.is_(True),
            models.Field.is_active.is_(True),
        )
        .all()
    )


def _newest_per_field(db: Session, model, field_ids: List[str], ts_column) -> dict:
    """Newest row per field_id, using a MAX(ts) subquery joined back to the table."""
    if not field_ids:
        return {}
    newest = (
        db.query(model.field_id.label("fid"), func.max(ts_column).label("max_ts"))
        .filter(model.field_id.in_(field_ids))
        .group_by(model.field_id)
        .subquery()
    )
    rows = (
        db.query(model)
        .join(newest, (model.field_id == newest.c.fid) & (ts_column == newest.c.max_ts))
        .all()
    )
    result = {}
    for row in rows:
        result.setdefault(row.field_id, row)  # ties on the same timestamp: keep one
    return result


def latest_readings_by_field(db: Session, field_ids: List[str]) -> dict:
    return _newest_per_field(db, models.TelemetryReading, field_ids, models.TelemetryReading.timestamp)


def latest_forecasts_by_field(db: Session, field_ids: List[str]) -> dict:
    return _newest_per_field(db, models.WeatherForecast, field_ids, models.WeatherForecast.forecast_date)


def latest_inspection_notes_by_field(db: Session, field_ids: List[str]) -> dict:
    return _newest_per_field(
        db, models.FieldInspectionNote, field_ids, models.FieldInspectionNote.inspected_at
    )


# --- Story 7: Crop Yield Forecasts CRUD ---

def create_yield_forecast(
    db: Session,
    forecast: models.CropYieldForecast,
) -> models.CropYieldForecast:
    db.add(forecast)
    db.commit()
    db.refresh(forecast)
    return forecast


def get_latest_yield_forecast(
    db: Session,
    field_id: str,
) -> Optional[models.CropYieldForecast]:
    return (
        db.query(models.CropYieldForecast)
        .filter(models.CropYieldForecast.field_id == field_id)
        .order_by(models.CropYieldForecast.forecast_date.desc())
        .first()
    )


def list_yield_forecasts_for_field(
    db: Session,
    field_id: str,
    limit: int = 50,
) -> List[models.CropYieldForecast]:
    return (
        db.query(models.CropYieldForecast)
        .filter(models.CropYieldForecast.field_id == field_id)
        .order_by(models.CropYieldForecast.forecast_date.desc())
        .limit(limit)
        .all()
    )




# ============================================================================
# Story 14 (Sub-Issue 14.3) — Field Inspection Notes
# ============================================================================

def get_field_owner_id(db: Session, field: models.Field) -> Optional[uuid.UUID]:
    if field.farm_id is None:
        return None
    farm = db.get(models.Farm, field.farm_id)
    return farm.owner_user_id if farm else None


def is_actively_assigned(db: Session, agronomist_user_id: uuid.UUID, farmer_user_id: uuid.UUID) -> bool:
    return (
        db.query(models.AgronomistClientAssignment.id)
        .filter(
            models.AgronomistClientAssignment.agronomist_user_id == agronomist_user_id,
            models.AgronomistClientAssignment.farmer_user_id == farmer_user_id,
            models.AgronomistClientAssignment.revoked_at.is_(None),
        )
        .first()
        is not None
    )


def create_inspection_note(
    db: Session,
    field_id: str,
    agronomist_user_id: uuid.UUID,
    note_in: schemas.InspectionNoteCreate,
) -> models.FieldInspectionNote:
    data = note_in.model_dump(exclude_none=True)
    note = models.FieldInspectionNote(field_id=field_id, agronomist_user_id=agronomist_user_id, **data)
    db.add(note)
    db.commit()
    db.refresh(note)
    return note


def list_inspection_notes(db: Session, field_id: str, limit: int = 50, offset: int = 0):
    """(FieldInspectionNote, author full_name) rows, newest inspection first."""
    return (
        db.query(models.FieldInspectionNote, models.User.full_name)
        .join(models.User, models.FieldInspectionNote.agronomist_user_id == models.User.id)
        .filter(models.FieldInspectionNote.field_id == field_id)
        .order_by(models.FieldInspectionNote.inspected_at.desc(), models.FieldInspectionNote.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
