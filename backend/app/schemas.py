"""
Criterion 3 — Strict payload validation.

Field(..., ge=X, le=Y) is Pydantic's declarative range check. A moisture
value of 115% or a temperature of 90C fails validation before our code ever
runs, and FastAPI automatically turns that into an HTTP 422 response with a
clear error message — no manual `if` checks needed.
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict


class TelemetryIngestRequest(BaseModel):
    device_id: str
    field_id: str
    timestamp: datetime

    # Volumetric water content is a percentage of soil volume -> 0-100 is the
    # only physically possible range.
    moisture_10cm: float = Field(..., ge=0, le=100, description="Surface moisture %")
    moisture_30cm: float = Field(..., ge=0, le=100, description="Feeder root zone moisture %")
    moisture_60cm: float = Field(..., ge=0, le=100, description="Subsoil drainage moisture %")

    # Soil temperature above ~65C or below -40C indicates a faulty sensor.
    soil_temperature_c: Optional[float] = Field(None, ge=-40, le=65)
    battery_voltage: Optional[float] = Field(None, ge=0, le=12)


class TelemetryReadingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    device_id: str
    field_id: str
    timestamp: datetime
    moisture_10cm: float
    moisture_30cm: float
    moisture_60cm: float
    soil_temperature_c: Optional[float]
    battery_voltage: Optional[float]
