"""sensor anomaly events and quarantine columns

Revision ID: 0006
Revises: 0005
Create Date: 2026-10-11

Story 11 (Sensor Anomaly & Hardware Fault Detection Engine):
  - Adds sensor_anomaly_events table for auditing flatlines, spikes, battery drops, and oscillations.
  - Adds quarantine and health tracking columns to sensor_devices.
  - Adds is_quarantined and anomaly_flag columns to telemetry_readings.
"""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. New sensor_anomaly_events table
    op.create_table(
        "sensor_anomaly_events",
        sa.Column("id", sa.Integer(), primary_key=True, index=True),
        sa.Column("device_id", sa.String(), nullable=False, index=True),
        sa.Column("field_id", sa.String(), nullable=False, index=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("anomaly_type", sa.String(), nullable=False),
        sa.Column("severity", sa.String(), nullable=False),
        sa.Column("metric_name", sa.String(), nullable=False),
        sa.Column("observed_value", sa.Float(), nullable=False),
        sa.Column("expected_baseline", sa.Float(), nullable=True),
        sa.Column("z_score", sa.Float(), nullable=True),
        sa.Column("details", sa.String(), nullable=True),
        sa.Column("troubleshooting_recommendation", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index(
        "ix_anomaly_device_timestamp_desc",
        "sensor_anomaly_events",
        ["device_id", sa.text("timestamp DESC")],
    )
    op.create_index(
        "ix_anomaly_field_timestamp_desc",
        "sensor_anomaly_events",
        ["field_id", sa.text("timestamp DESC")],
    )

    # 2. Add quarantine and health columns to sensor_devices
    op.add_column("sensor_devices", sa.Column("is_quarantined", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("sensor_devices", sa.Column("quarantine_reason", sa.String(), nullable=True))
    op.add_column("sensor_devices", sa.Column("quarantined_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("sensor_devices", sa.Column("health_index", sa.Float(), nullable=False, server_default=sa.text("100.0")))
    op.add_column("sensor_devices", sa.Column("battery_health_status", sa.String(), nullable=False, server_default=sa.text("'NORMAL'")))
    op.add_column("sensor_devices", sa.Column("estimated_battery_days_remaining", sa.Float(), nullable=True))

    # 3. Add quarantine and anomaly_flag columns to telemetry_readings
    op.add_column("telemetry_readings", sa.Column("is_quarantined", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.add_column("telemetry_readings", sa.Column("anomaly_flag", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("telemetry_readings", "anomaly_flag")
    op.drop_column("telemetry_readings", "is_quarantined")
    op.drop_column("sensor_devices", "estimated_battery_days_remaining")
    op.drop_column("sensor_devices", "battery_health_status")
    op.drop_column("sensor_devices", "health_index")
    op.drop_column("sensor_devices", "quarantined_at")
    op.drop_column("sensor_devices", "quarantine_reason")
    op.drop_column("sensor_devices", "is_quarantined")
    op.drop_table("sensor_anomaly_events")
