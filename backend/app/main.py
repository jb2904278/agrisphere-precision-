from fastapi import FastAPI

from .database import Base, engine
from .routers import telemetry

# In production, table creation is handled by Alembic migrations
# (see alembic/versions/), not by create_all(). It's used here only so the
# app is runnable standalone for local dev / demo purposes.
Base.metadata.create_all(bind=engine)

app = FastAPI(title="Telemetry Ingestion Service")
app.include_router(telemetry.router)


@app.get("/health")
def health():
    return {"status": "ok"}
