from fastapi import FastAPI

from .database import Base, engine
from .routers import telemetry, recommendations, fields

# In production, table creation is handled by Alembic migrations
# (see alembic/versions/), not by create_all(). It's used here only so the
# app is runnable standalone for local dev / demo purposes.
Base.metadata.create_all(bind=engine)

app = FastAPI(title="Precision Irrigation & Crop Yield Prediction Platform API")
app.include_router(telemetry.router)
app.include_router(recommendations.router)
app.include_router(fields.router)



@app.get("/health")
def health():
    return {"status": "ok"}
