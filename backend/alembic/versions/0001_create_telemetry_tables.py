"""create sensor_devices and telemetry_readings tables

Revision ID: 0001
Revises:
Create Date: 2026-09-17

This is the migration referenced in Sub-Issue 1.1. Run it against the real
Postgres database with `alembic upgrade head`. It never runs against SQLite —
the app's SQLite fallback (see app/database.py) is for local dev/tests only
and uses Base.metadata.create_all() instead.
"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sensor_devices",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("device_id", sa.String, unique=True, nullable=False),
        sa.Column("field_id", sa.String, nullable=False),
        sa.Column("bearer_token_hash", sa.String, nullable=False),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_sensor_devices_device_id", "sensor_devices", ["device_id"], unique=True)
    op.create_index("ix_sensor_devices_field_id", "sensor_devices", ["field_id"])

    op.create_table(
        "telemetry_readings",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("device_id", sa.String, nullable=False),
        sa.Column("field_id", sa.String, nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("moisture_10cm", sa.Float, nullable=False),
        sa.Column("moisture_30cm", sa.Float, nullable=False),
        sa.Column("moisture_60cm", sa.Float, nullable=False),
        sa.Column("soil_temperature_c", sa.Float, nullable=True),
        sa.Column("battery_voltage", sa.Float, nullable=True),
    )
    op.create_index("ix_telemetry_readings_field_id", "telemetry_readings", ["field_id"])

    # Criterion 4: composite index, timestamp DESC, so "latest reading for
    # device X" is a single index seek instead of a full table scan.
    op.execute(
        """
        CREATE INDEX ix_device_timestamp_desc
        ON telemetry_readings (device_id, timestamp DESC);
        """
    )


def downgrade() -> None:
    op.drop_index("ix_device_timestamp_desc", table_name="telemetry_readings")
    op.drop_index("ix_telemetry_readings_field_id", table_name="telemetry_readings")
    op.drop_table("telemetry_readings")
    op.drop_index("ix_sensor_devices_field_id", table_name="sensor_devices")
    op.drop_index("ix_sensor_devices_device_id", table_name="sensor_devices")
    op.drop_table("sensor_devices")
