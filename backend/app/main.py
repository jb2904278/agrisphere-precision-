# ADDED (Story 12, Crop Season APIs): registered the crop_seasons router
# (POST /fields/{id}/crops, GET .../crops/current, GET .../crops/history).
# ADDED (Story 14, Sub-Issue 14.2 - Agronomist Portfolio): registered the
# agronomist router (GET /api/v1/agronomist/portfolio).
from fastapi import FastAPI

from .database import Base, engine
from .routers import telemetry, recommendations, fields, crop_seasons, anomalies, yield_forecasts, agronomist

# In production, table creation is handled by Alembic migrations
# (see alembic/versions/), not by create_all(). It's used here only so the
# app is runnable standalone for local dev / demo purposes.
Base.metadata.create_all(bind=engine)

app = FastAPI(title="Precision Irrigation & Crop Yield Prediction Platform API")
app.include_router(telemetry.router)
app.include_router(recommendations.router)
app.include_router(fields.router)
app.include_router(crop_seasons.router)
app.include_router(anomalies.router)
app.include_router(yield_forecasts.router)
app.include_router(agronomist.router)



@app.get("/health")
def health():
    return {"status": "ok"}
