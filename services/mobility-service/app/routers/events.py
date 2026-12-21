"""Real-time air-quality updates (Server-Sent Events) and pollution alerts for saved routes."""
import asyncio
import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import Field

from .. import repo
from ..alerts import hub, route_alerts, sse_message
from ..config import get_settings
from ..db import connect
from ..errors import AppError
from ..routing.exposure import StationReading, eaqi_level
from ..schemas import CamelModel

log = logging.getLogger("events")
router = APIRouter(tags=["Real-time alerts"])


def aq_snapshot(demo: bool = False) -> dict:
    """Latest value per station, as pushed to browsers on every update."""
    with connect() as conn:
        rows = repo.aq_latest(conn)
    return {
        "referenceHour": max((r["measured_at"] for r in rows if r["measured_at"]), default=None),
        "sentAt": datetime.now(timezone.utc),
        "demo": demo,
        "stations": [
            {"stationId": str(r["station_id"]), "name": r["name"], "lon": r["lon"], "lat": r["lat"],
             "no2": r["no2"], "pm10": r["pm10"], "level": eaqi_level(r["no2"], r["pm10"]),
             "measuredAt": r["measured_at"], "source": r["source"]}
            for r in rows
        ],
    }


def publish_aq_update() -> None:
    """Called by the ingestion job (worker thread) after new measurements are stored."""
    try:
        hub.publish_threadsafe("aq-update", aq_snapshot())
    except Exception:
        log.exception("Could not publish the air-quality update")


@router.get("/events/air-quality", summary="Live air-quality updates (Server-Sent Events stream)",
            description="`text/event-stream`. Sends an `aq-update` event with every station's latest values "
                        "on connection and whenever new data is ingested; a comment line every "
                        "SSE_HEARTBEAT_S seconds keeps proxies from closing the connection.",
            response_class=StreamingResponse)
async def air_quality_events(request: Request):
    heartbeat = get_settings().sse_heartbeat_s
    queue = hub.subscribe()

    async def stream():
        try:
            yield "retry: 10000\n\n"
            yield sse_message("aq-update", await asyncio.to_thread(aq_snapshot))
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event, data = await asyncio.wait_for(queue.get(), timeout=heartbeat)
                    yield sse_message(event, data)
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        finally:
            hub.unsubscribe(queue)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache, no-transform",
        "X-Accel-Buffering": "no",  # nginx: do not buffer the stream
        "Connection": "keep-alive",
    })


class AlertStation(CamelModel):
    station_id: str
    name: str | None = None
    lon: float
    lat: float
    no2: float | None = None
    pm10: float | None = None


class AlertRoute(CamelModel):
    id: str
    name: str | None = None
    coordinates: list[list[float]] = Field(min_length=2, max_length=5000)


class AlertRequest(CamelModel):
    routes: list[AlertRoute] = Field(max_length=50)
    stations: list[AlertStation] | None = Field(
        default=None, max_length=200,
        description="Station values to evaluate (e.g. those of the last `aq-update` event). "
                    "Omitted → latest values stored (≤ AQ_MAX_AGE_HOURS old).")


class RouteAlertOut(CamelModel):
    route_id: str
    name: str
    severity: str = Field(description="warning | danger")
    exposure_index: float | None
    reasons: list[str] = Field(description="exposure_above_who | station_poor_nearby")
    stations: list[str]


@router.post("/air-quality/route-alerts", response_model=list[RouteAlertOut], tags=["Air quality"],
             summary="Which of these routes are affected by the current pollution?")
def check_route_alerts(body: AlertRequest):
    s = get_settings()
    if body.stations is not None:
        stations = [StationReading(x.station_id, x.lon, x.lat, x.no2, x.pm10) for x in body.stations]
        names = {x.station_id: x.name or x.station_id for x in body.stations}
    else:
        with connect() as conn:
            stations, _ = repo.aq_readings_for_scoring(conn, s.aq_max_age_hours)
            names = {str(r["station_id"]): r["name"] for r in repo.aq_latest(conn)}
    routes = [{"id": r.id, "name": r.name, "coordinates": r.coordinates} for r in body.routes]
    return [a.__dict__ for a in route_alerts(routes, stations, s.who_no2_ugm3, s.who_pm10_ugm3, names)]


@router.post("/events/demo-spike", status_code=202, tags=["Real-time alerts"],
             summary="(Dev only) Push a simulated pollution episode to every open browser")
async def demo_spike(
    station_id: str | None = Query(default=None, alias="stationId", description="Default: the first station"),
    no2: float = Query(default=260.0, ge=0, le=1000, description="Simulated NO₂ (µg/m³); ≥ 230 is 'very poor'"),
):
    if not get_settings().demo_tools_enabled:
        raise AppError(404, "NOT_FOUND", "Demo tools are disabled (DEMO_TOOLS_ENABLED=false)")
    snap = await asyncio.to_thread(aq_snapshot, True)
    target = next((x for x in snap["stations"] if x["stationId"] == station_id), None) if station_id else \
        (snap["stations"][0] if snap["stations"] else None)
    if target is None:
        raise AppError(404, "STATION_NOT_FOUND", "No such air-quality station")
    target["no2"] = no2
    target["level"] = eaqi_level(no2, target["pm10"])
    target["source"] = "demo"
    hub.publish("aq-update", snap)
    return {"published": True, "station": target["name"], "no2": no2, "level": target["level"],
            "listeners": hub.subscribers}
