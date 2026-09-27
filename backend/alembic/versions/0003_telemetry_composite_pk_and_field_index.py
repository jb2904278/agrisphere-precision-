"""telemetry_readings composite primary key, (field_id, timestamp DESC) index, token expiry

Revision ID: 0003
Revises: 0002
Create Date: 2026-09-27

FIXES (Story 1 audit):
  - [Fix #3] Sub-Issue 1.1 composite primary key: telemetry_readings moves from
    a surrogate `id` PK to PRIMARY KEY (device_id, timestamp). Any existing
    duplicate (device_id, timestamp) rows are collapsed first (lowest id kept)
    so the new key can be created.
  - [Fix #2] Sub-Issue 1.1 index: adds ix_field_timestamp_desc on
    (field_id, timestamp DESC), used by the per-field latest/history queries.
    The now-redundant single-column ix_telemetry_readings_field_id is dropped.
  - [Optional fix] sensor_devices.token_expires_at so device bearer tokens can
    expire (NULL = never).

Postgres only, like 0001/0002. A database whose tables were created by the
app's create_all() (not by Alembic) should first be marked as being at 0002
with `alembic stamp 0002`, then `alembic upgrade head` applies this revision.
"""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "sensor_devices",
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.execute(
        """
        DELETE FROM telemetry_readings a
        USING telemetry_readings b
        WHERE a.device_id = b.device_id
          AND a.timestamp = b.timestamp
          AND a.id > b.id
        """
    )
    op.drop_constraint("telemetry_readings_pkey", "telemetry_readings", type_="primary")
    op.execute("DROP INDEX IF EXISTS ix_telemetry_readings_id")
    op.drop_column("telemetry_readings", "id")
    op.create_primary_key("telemetry_readings_pkey", "telemetry_readings", ["device_id", "timestamp"])

    op.execute("DROP INDEX IF EXISTS ix_telemetry_readings_field_id")
    op.execute(
        """
        CREATE INDEX ix_field_timestamp_desc
        ON telemetry_readings (field_id, timestamp DESC)
        """
    )


def downgrade() -> None:
    op.drop_index("ix_field_timestamp_desc", table_name="telemetry_readings")
    op.create_index("ix_telemetry_readings_field_id", "telemetry_readings", ["field_id"])

    op.drop_constraint("telemetry_readings_pkey", "telemetry_readings", type_="primary")
    op.execute("ALTER TABLE telemetry_readings ADD COLUMN id SERIAL")
    op.create_primary_key("telemetry_readings_pkey", "telemetry_readings", ["id"])

    op.drop_column("sensor_devices", "token_expires_at")
