"""UrbanPulse Bilbao — Mobility & Analytics Service (FastAPI)."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .config import get_settings
from .errors import register_error_handlers
from .routers import air_quality, assistant, bikes, geocode, health, internal, routes

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("mobility")


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler = None
    if get_settings().ingestion_enabled:
        from .ingestion.scheduler import build_scheduler

        scheduler = build_scheduler()
        scheduler.start()
        log.info("Ingestion scheduler started")
    yield
    if scheduler:
        scheduler.shutdown(wait=False)


app = FastAPI(
    title="UrbanPulse Bilbao — Mobility & Analytics Service",
    version="0.1.0",
    description=(
        "Bilbaobizi (GBFS v3.0, CC BY 4.0) and Open Data Euskadi air quality (CC BY 4.0) ingestion; "
        "route planning via OpenRouteService with NO₂/PM10 exposure and CO₂ scoring. "
        "Reached through the API Gateway (`/api/mobility/*`)."
    ),
    lifespan=lifespan,
)
register_error_handlers(app)

for r in (bikes.router, air_quality.router, routes.router, geocode.router, internal.router, assistant.router, health.router):
    app.include_router(r)
