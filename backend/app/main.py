# ADDED (Story 12, Crop Season APIs): registered the crop_seasons router
# (POST /fields/{id}/crops, GET .../crops/current, GET .../crops/history).
# ADDED (Story 14, Sub-Issue 14.2 - Agronomist Portfolio): registered the
# agronomist router (GET /api/v1/agronomist/portfolio).
# ADDED (Story 14, Sub-Issue 14.3 - Field Inspection Notes API): registered
# the inspections router (POST / GET /api/v1/fields/{id}/inspections).
# ADDED (Story 5, Sub-Issue 5.2 - JWT Authentication & Token Lifecycle Service):
# registered the auth router (POST /api/v1/auth/login, POST /api/v1/auth/refresh).
# ADDED (Story 5, Sub-Issue 5.3 - RBAC Guard Dependencies & Audit Logging Middleware):
# registered the admin router (/api/v1/admin/...) and AuditMiddleware, which
# writes an audit_logs row for every POST / PUT / PATCH / DELETE under /api/.
# ADDED (Story 5, Sub-Issue 5.5 - Password Complexity Policy & Buyer Market Data):
# registered the market router (GET /api/v1/market/regional-summary, buyers/admins).
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .database import Base, engine
from .middleware.audit import AuditMiddleware
from .routers import (
    telemetry, recommendations, fields, crop_seasons, anomalies, yield_forecasts, agronomist, inspections, audit, auth, admin,
    market,
)

# In production, table creation is handled by Alembic migrations
# (see alembic/versions/), not by create_all(). It's used here only so the
# app is runnable standalone for local dev / demo purposes.
Base.metadata.create_all(bind=engine)

app = FastAPI(title="Precision Irrigation & Crop Yield Prediction Platform API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(telemetry.router)
app.include_router(recommendations.router)
app.include_router(fields.router)
app.include_router(crop_seasons.router)
app.include_router(anomalies.router)
app.include_router(yield_forecasts.router)
app.include_router(agronomist.router)
app.include_router(inspections.router)
app.include_router(audit.router)
app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(market.router)
app.add_middleware(AuditMiddleware)



@app.get("/health")
def health():
    return {"status": "ok"}
