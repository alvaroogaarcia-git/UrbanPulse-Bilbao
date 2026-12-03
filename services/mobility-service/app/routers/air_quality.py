from datetime import datetime

from fastapi import APIRouter, Depends, Query

from .. import repo
from ..db import connect
from ..errors import AppError
from ..routing.exposure import eaqi_level, level_rank
from ..schemas import AqMeasurement, AqStationCollection, AqSummary, Pollutant
from .common import GeoJSONResponse, bbox_param

router = APIRouter(prefix="/air-quality", tags=["Air quality"])


@router.get("/stations", response_model=AqStationCollection, response_class=GeoJSONResponse,
            summary="Air-quality stations with latest hourly values (GeoJSON)")
def list_stations(bbox=Depends(bbox_param)):
    with connect() as conn:
        rows = repo.aq_latest(conn, bbox)
    updated = max((r["measured_at"] for r in rows if r["measured_at"]), default=None)
    return {
        "type": "FeatureCollection",
        "data_updated_at": updated,
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]},
                "properties": {
                    "station_id": r["station_id"],
                    "name": r["name"],
                    "municipality": r["municipality"],
                    "station_type": r["station_type"],
                    "measured_at": r["measured_at"],
                    "no2": r["no2"],
                    "pm10": r["pm10"],
                    "level": eaqi_level(r["no2"], r["pm10"]),
                    "source": r["source"],
                },
            }
            for r in rows
        ],
    }


@router.get("/stations/{station_id}/measurements", response_model=list[AqMeasurement],
            summary="Hourly time series for a station")
def list_measurements(
    station_id: str,
    pollutant: Pollutant | None = None,
    dt_from: datetime | None = Query(default=None, alias="from"),
    dt_to: datetime | None = Query(default=None, alias="to"),
):
    with connect() as conn:
        if not repo.aq_station_exists(conn, station_id):
            raise AppError(404, "STATION_NOT_FOUND", f"Air-quality station '{station_id}' not found")
        return repo.aq_measurements(conn, station_id, pollutant, dt_from, dt_to)


@router.get("/summary", response_model=AqSummary, summary="Current city-wide AQ status")
def summary():
    with connect() as conn:
        rows = repo.aq_latest(conn)
    if not rows:
        return {}
    no2 = [r["no2"] for r in rows if r["no2"] is not None]
    pm = [r["pm10"] for r in rows if r["pm10"] is not None]
    worst = max(rows, key=lambda r: level_rank(eaqi_level(r["no2"], r["pm10"])))
    return {
        "reference_hour": max((r["measured_at"] for r in rows if r["measured_at"]), default=None),
        "avg_no2": round(sum(no2) / len(no2), 1) if no2 else None,
        "avg_pm10": round(sum(pm) / len(pm), 1) if pm else None,
        "worst_station": {
            "station_id": worst["station_id"],
            "name": worst["name"],
            "level": eaqi_level(worst["no2"], worst["pm10"]),
        },
        "source": rows[0]["source"],
    }
