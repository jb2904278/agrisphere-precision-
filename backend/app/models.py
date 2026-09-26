"""
Sub-Issue 1.1 — PostgreSQL time-series schema.

sensor_devices: one row per physical IoT probe, holding a HASH of its bearer
token (never the raw token) so a leaked database dump doesn't leak live
credentials.

telemetry_readings: one row per reading. The composite index on
(device_id, timestamp DESC) is what Criterion 4 requires — it guarantees
"latest reading for a device" is a single index seek, not a table scan.
"""
from sqlalchemy import Column, Integer, String, Float, DateTime, Boolean, Index
from sqlalchemy.sql import func
from .database import Base


class SensorDevice(Base):
    __tablename__ = "sensor_devices"

    id = Column(Integer, primary_key=True, index=True)
    device_id = Column(String, unique=True, nullable=False, index=True)
    field_id = Column(String, nullable=False, index=True)
    bearer_token_hash = Column(String, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class TelemetryReading(Base):
    __tablename__ = "telemetry_readings"

    id = Column(Integer, primary_key=True, index=True)
    device_id = Column(String, nullable=False)
    field_id = Column(String, nullable=False, index=True)
    timestamp = Column(DateTime(timezone=True), nullable=False)

    # Criterion 2 — multi-depth volumetric water content
    moisture_10cm = Column(Float, nullable=False)
    moisture_30cm = Column(Float, nullable=False)
    moisture_60cm = Column(Float, nullable=False)

    soil_temperature_c = Column(Float, nullable=True)
    battery_voltage = Column(Float, nullable=True)

    __table_args__ = (
        # Criterion 4: composite index, timestamp descending -> O(1)-ish lookup
        # of "latest reading for device_id".
        Index("ix_device_timestamp_desc", "device_id", timestamp.desc()),
    )
