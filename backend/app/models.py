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

ADDED (Story 14, Sub-Issue 14.1 - Agronomist Assignments & Field Inspection Notes Schema):
  - User / users: one account per person, with role 'farmer', 'agronomist'
    or 'admin' (CHECK). api_token_hash holds a SHA-256 hash of the user's
    bearer token (same scheme as sensor_devices). The role is what the later
    403 checks for non-agronomists rely on.
  - Farm / farms: a client farm owned by one farmer (owner_user_id -> users).
    fields.farm_id (nullable FK -> farms) links a field to its farm, so
    "fields of my client farmers" is users -> farms -> fields. Existing
    fields keep farm_id NULL until they are assigned to a farm.
  - AgronomistClientAssignment / agronomist_client_assignments: links a
    consulting agronomist to a client farmer. UNIQUE (agronomist_user_id,
    farmer_user_id) and a CHECK that the two users differ. revoked_at = NULL
    means the assignment is active; a partial index makes the "my active
    clients" lookup fast.
  - FieldInspectionNote / field_inspection_notes: a structured inspection an
    agronomist records on a field: observations, pest and disease severity
    (0-5 scale, CHECK), recommended_actions, and inspected_at (timestamp).
    Index on (field_id, inspected_at DESC) for a field's note history.
  - InspectionNoteReadReceipt / inspection_note_read_receipts: one row when
    a user (the client farmer) first reads a note. UNIQUE (note_id,
    reader_user_id), so reading a note twice keeps the first read_at.
    Deleting a note deletes its receipts (ON DELETE CASCADE).
  The roles must match across tables (the assignment's agronomist really is
  an agronomist, the farm owner really is a farmer). SQL CHECKs can't look at
  another table, so the service layer enforces that (Sub-Issue 14.2+).
  The matching migration is 0008 (renumbered after Story 7 took 0007).

ADDED (Story 5, Sub-Issue 5.1 - Users, Roles, Permissions & Audit Schema):
  - users.id is now a UUID (was an integer). Every column that points at a
    user (farms.owner_user_id, the two assignment columns,
    field_inspection_notes.agronomist_user_id,
    inspection_note_read_receipts.reader_user_id) is a UUID too.
  - Role / roles: one row per role (farmer, agronomist, buyer, admin), UUID
    key, unique name. The four rows are inserted when the table is created
    (event below), so tests built with create_all() get them as well.
  - UserRole / user_roles: links users to roles. PRIMARY KEY (user_id,
    role_id), so a role can't be given twice. Deleting a user deletes their
    role links (ON DELETE CASCADE); a role still in use can't be deleted
    (RESTRICT). It replaces the old users.role column + ck_users_role.
    User.roles / User.has_role() / User.role_names read it.
  - users.password_hash: bcrypt hash only. CHECK: 60 characters starting
    with "$2b$12$", i.e. bcrypt with salt factor (cost) 12, so plain text or
    a weaker cost is rejected by the database itself. NULL = no password
    set yet (e.g. accounts that still use an api_token). Also updated_at
    and last_login_at.
  - AuditLog / audit_logs: append-only record of mutating actions (actor,
    action, entity_type, entity_id, details JSON, ip_address, created_at).
    A trigger rejects every UPDATE and DELETE (Postgres also blocks
    TRUNCATE). actor_user_id is ON DELETE RESTRICT: a user with audit
    history can't be deleted, only deactivated.
  The matching migration is 0009.

ADDED (Story 5, Sub-Issue 5.2 - JWT Authentication & Token Lifecycle Service):
  - RefreshToken / refresh_tokens: one row per refresh token issued. id is
    the token's jti claim (the signed JWT itself is not stored).
    revoked_at NULL = still usable. On /auth/refresh the old row is revoked
    and replaced_by_id points at the new one (rotation); presenting a
    revoked token again revokes all of that user's tokens (reuse
    detection). Deleting a user deletes their tokens (ON DELETE CASCADE).
  The matching migration is 0010.

ADDED (Story 5, Sub-Issue 5.3 - RBAC Guard Dependencies & Audit Logging Middleware):
  - audit_logs.http_method, endpoint (route template, e.g.
    /api/v1/fields/{field_id}) and status_code, written by the audit
    middleware for every mutating request. All nullable, so entries written
    outside an HTTP request still fit. Index on (endpoint, created_at DESC).
  The matching migration is 0011.

sensor_devices: one row per physical IoT probe, holding a HASH of its bearer
token (never the raw token) so a leaked database dump doesn't leak live
credentials.

telemetry_readings: one row per reading. The composite index on
(device_id, timestamp DESC) is what Criterion 4 requires — it guarantees
"latest reading for a device" is a single index seek, not a table scan.
"""
import uuid

from sqlalchemy import (
    Column, Integer, String, Float, Date, DateTime, Boolean, Index, Text,
    ForeignKey, CheckConstraint, UniqueConstraint, text, Uuid, JSON, DDL, event,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship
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
    # Story 14 (Sub-Issue 14.1): the client farm this field belongs to (NULL = not yet assigned)
    farm_id = Column(Integer, ForeignKey("farms.id"), nullable=True, index=True)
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



# ---------------------------------------------------------------------------
# Story 14 (Sub-Issue 14.1): Agronomist Assignments & Field Inspection Notes
# ---------------------------------------------------------------------------

# Story 5 (Sub-Issue 5.1): the four platform roles, seeded into `roles`.
ROLE_DESCRIPTIONS = {
    "farmer": "Manages their own farms and fields",
    "agronomist": "Consultant with access to assigned client farms",
    "buyer": "Sees anonymized regional market data only",
    "admin": "System management",
}
USER_ROLES = tuple(ROLE_DESCRIPTIONS)

# bcrypt with salt factor 12: "$2b$12$" + 22-char salt + 31-char hash = 60 chars
BCRYPT_COST = 12
BCRYPT_HASH_LENGTH = 60

# Pest / disease severity rating: 0 = none, 1 = trace, 2 = light,
# 3 = moderate, 4 = severe, 5 = very severe / crop loss
SEVERITY_MIN, SEVERITY_MAX = 0, 5


class Role(Base):
    """Sub-Issue 5.1: a platform role (farmer, agronomist, buyer, admin)."""
    __tablename__ = "roles"

    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    name = Column(String(32), unique=True, nullable=False)
    description = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class UserRole(Base):
    """Sub-Issue 5.1: gives a user a role. One row per (user, role)."""
    __tablename__ = "user_roles"

    user_id = Column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    role_id = Column(Uuid, ForeignKey("roles.id", ondelete="RESTRICT"), primary_key=True, index=True)
    assigned_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    # Admin who gave the role (NULL for seeded / migrated rows)
    assigned_by = Column(Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class User(Base):
    """
    A person using the platform. Sub-Issue 14.1 created it; Sub-Issue 5.1
    moved it to a UUID key, moved roles to user_roles and added bcrypt
    password storage.
    """
    __tablename__ = "users"

    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    email = Column(String, unique=True, nullable=False, index=True)
    full_name = Column(String, nullable=False)
    # Agronomist's consultancy / company name (NULL for farmers)
    organization_name = Column(String, nullable=True)
    # bcrypt hash (cost 12) of the password; never the password itself
    password_hash = Column(String(BCRYPT_HASH_LENGTH), nullable=True)
    # SHA-256 hash of the user's bearer token (never the raw token)
    api_token_hash = Column(String, unique=True, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False, server_default=text("true"))
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    roles = relationship(
        "Role",
        secondary="user_roles",
        primaryjoin="User.id == UserRole.user_id",
        secondaryjoin="Role.id == UserRole.role_id",
        lazy="selectin",
    )

    __table_args__ = (
        CheckConstraint(
            f"password_hash IS NULL OR (length(password_hash) = {BCRYPT_HASH_LENGTH} "
            f"AND password_hash LIKE '$2b${BCRYPT_COST}$%')",
            name="ck_users_password_hash_bcrypt12",
        ),
    )

    @property
    def role_names(self) -> set:
        return {r.name for r in self.roles}

    def has_role(self, name: str) -> bool:
        return name in self.role_names


class AuditLog(Base):
    """
    Sub-Issue 5.1: append-only log of mutating actions (irrigation override,
    field deletion, user role change, ...). Rows can be inserted but never
    updated or deleted (trigger below / migration 0009).
    """
    __tablename__ = "audit_logs"

    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    # NULL for actions done by the system itself
    actor_user_id = Column(Uuid, ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)
    action = Column(String(64), nullable=False)          # e.g. "field.delete"
    entity_type = Column(String(64), nullable=False)     # e.g. "field"
    entity_id = Column(String, nullable=False)           # e.g. "NORTH-1"
    details = Column(JSON().with_variant(JSONB, "postgresql"), nullable=True)
    ip_address = Column(String(45), nullable=True)       # fits IPv6
    # Sub-Issue 5.3: the HTTP request that caused the entry (NULL if none)
    http_method = Column(String(10), nullable=True)      # e.g. "DELETE"
    endpoint = Column(String(255), nullable=True)        # route template
    status_code = Column(Integer, nullable=True)         # response status
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    __table_args__ = (
        CheckConstraint("length(trim(action)) > 0", name="ck_audit_logs_action_not_blank"),
        Index("ix_audit_logs_endpoint_created_desc", "endpoint", created_at.desc()),
        Index("ix_audit_logs_entity", "entity_type", "entity_id"),
        Index("ix_audit_logs_actor_created_desc", "actor_user_id", created_at.desc()),
    )


@event.listens_for(Role.__table__, "after_create")
def _seed_roles(target, connection, **_kw):
    """Insert the four roles whenever `roles` is created (create_all / tests)."""
    connection.execute(
        target.insert(),
        [{"id": uuid.uuid4(), "name": n, "description": d} for n, d in ROLE_DESCRIPTIONS.items()],
    )


# audit_logs is append-only. Same rule as migration 0009, for create_all().
AUDIT_APPEND_ONLY_MESSAGE = "audit_logs is append-only"
for _op in ("UPDATE", "DELETE"):
    event.listen(
        AuditLog.__table__, "after_create",
        DDL(
            f"CREATE TRIGGER trg_audit_logs_no_{_op.lower()} BEFORE {_op} ON audit_logs "
            f"BEGIN SELECT RAISE(ABORT, '{AUDIT_APPEND_ONLY_MESSAGE}'); END"
        ).execute_if(dialect="sqlite"),
    )
event.listen(
    AuditLog.__table__, "after_create",
    DDL(
        "CREATE OR REPLACE FUNCTION audit_logs_block_changes() RETURNS trigger AS $$ "
        f"BEGIN RAISE EXCEPTION USING MESSAGE = '{AUDIT_APPEND_ONLY_MESSAGE} (' || TG_OP || ' blocked)'; END; "
        "$$ LANGUAGE plpgsql; "
        "CREATE TRIGGER trg_audit_logs_immutable BEFORE UPDATE OR DELETE ON audit_logs "
        "FOR EACH ROW EXECUTE FUNCTION audit_logs_block_changes(); "
        "CREATE TRIGGER trg_audit_logs_no_truncate BEFORE TRUNCATE ON audit_logs "
        "FOR EACH STATEMENT EXECUTE FUNCTION audit_logs_block_changes()"
    ).execute_if(dialect="postgresql"),
)
event.listen(
    AuditLog.__table__, "after_drop",
    DDL("DROP FUNCTION IF EXISTS audit_logs_block_changes()").execute_if(dialect="postgresql"),
)


class RefreshToken(Base):
    """Sub-Issue 5.2: an issued refresh token (id = its jti claim)."""
    __tablename__ = "refresh_tokens"

    id = Column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id = Column(Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    issued_at = Column(DateTime(timezone=True), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    # The token that replaced this one when it was used on /auth/refresh
    replaced_by_id = Column(Uuid, ForeignKey("refresh_tokens.id", ondelete="SET NULL"), nullable=True)
    user_agent = Column(String(255), nullable=True)
    ip_address = Column(String(45), nullable=True)

    __table_args__ = (
        CheckConstraint("expires_at > issued_at", name="ck_refresh_tokens_expires_after_issued"),
        CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= issued_at",
            name="ck_refresh_tokens_revoked_after_issued",
        ),
    )


class Farm(Base):
    """Sub-Issue 14.1: a client farm owned by a farmer; groups that farmer's fields."""
    __tablename__ = "farms"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    owner_user_id = Column(Uuid, ForeignKey("users.id"), nullable=False, index=True)
    location = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class AgronomistClientAssignment(Base):
    """
    Sub-Issue 14.1: an agronomist is assigned to a client farmer and may see
    every farm and field that farmer owns. revoked_at NULL = active.
    """
    __tablename__ = "agronomist_client_assignments"

    id = Column(Integer, primary_key=True, index=True)
    agronomist_user_id = Column(Uuid, ForeignKey("users.id"), nullable=False)
    farmer_user_id = Column(Uuid, ForeignKey("users.id"), nullable=False, index=True)
    assigned_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    revoked_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint(
            "agronomist_user_id", "farmer_user_id",
            name="uq_assignments_agronomist_farmer",
        ),
        CheckConstraint(
            "agronomist_user_id <> farmer_user_id",
            name="ck_assignments_not_self",
        ),
        CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= assigned_at",
            name="ck_assignments_revoked_after_assigned",
        ),
        # "Which clients is this agronomist actively assigned to?"
        Index(
            "ix_assignments_active_by_agronomist",
            "agronomist_user_id",
            postgresql_where=text("revoked_at IS NULL"),
            sqlite_where=text("revoked_at IS NULL"),
        ),
    )


class FieldInspectionNote(Base):
    """
    Sub-Issue 14.1: structured clinical field inspection notes written by
    an agronomist on a client's field.
    """
    __tablename__ = "field_inspection_notes"

    id = Column(Integer, primary_key=True, index=True)
    field_id = Column(String, ForeignKey("fields.field_id"), nullable=False)
    agronomist_user_id = Column(Uuid, ForeignKey("users.id"), nullable=False, index=True)
    inspected_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    observations = Column(Text, nullable=False)
    pest_severity = Column(Integer, nullable=False, default=0, server_default=text("0"))
    disease_severity = Column(Integer, nullable=False, default=0, server_default=text("0"))
    # Optional free-text names, e.g. "corn rootworm", "gray leaf spot"
    pest_name = Column(String, nullable=True)
    disease_name = Column(String, nullable=True)
    recommended_actions = Column(Text, nullable=True)
    # Growth stage seen in the field at inspection time (initial, development, ...)
    growth_stage_observed = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        CheckConstraint(
            f"pest_severity BETWEEN {SEVERITY_MIN} AND {SEVERITY_MAX}",
            name="ck_inspection_notes_pest_severity",
        ),
        CheckConstraint(
            f"disease_severity BETWEEN {SEVERITY_MIN} AND {SEVERITY_MAX}",
            name="ck_inspection_notes_disease_severity",
        ),
        CheckConstraint(
            "length(trim(observations)) > 0",
            name="ck_inspection_notes_observations_not_blank",
        ),
        # A field's inspection history, newest first
        Index("ix_inspection_notes_field_inspected_desc", "field_id", inspected_at.desc()),
    )


class InspectionNoteReadReceipt(Base):
    """
    Sub-Issue 14.1: read receipt. One row per (note, reader), written the
    first time that reader opens the note.
    """
    __tablename__ = "inspection_note_read_receipts"

    id = Column(Integer, primary_key=True, index=True)
    note_id = Column(
        Integer,
        ForeignKey("field_inspection_notes.id", ondelete="CASCADE"),
        nullable=False,
    )
    reader_user_id = Column(Uuid, ForeignKey("users.id"), nullable=False, index=True)
    read_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())

    __table_args__ = (
        UniqueConstraint("note_id", "reader_user_id", name="uq_read_receipts_note_reader"),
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


