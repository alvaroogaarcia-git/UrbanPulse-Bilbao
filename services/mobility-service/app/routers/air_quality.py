from datetime import datetime

from fastapi import APIRouter, Depends, Query

from .. import repo
from ..db import connect
from ..errors import AppError
from ..config import get_settings
from ..routing.exposure import eaqi_level, idw_grid, level_rank, pollutant_level
from ..schemas import AqGrid, AqMeasurement, AqStationCollection, AqSummary, AqZoneCollection, Pollutant
from ..zones import ZoneSite, voronoi_zones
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


@router.get("/grid", response_model=AqGrid, summary="Estimated pollution surface (IDW grid) for the map layer")
def grid(
    pollutant: str = Query(default="NO2", pattern="^(NO2|PM10)$"),
    cell: int = Query(default=400, ge=200, le=1000, description="Cell size in metres"),
):
    s = get_settings()
    with connect() as conn:
        stations, ref = repo.aq_readings_for_scoring(conn, s.aq_max_age_hours)
    cells, lat_step, lon_step = idw_grid(stations, pollutant, s.service_area, cell)
    used = sum(1 for st in stations if (st.no2 if pollutant == "NO2" else st.pm10) is not None)
    return {
        "pollutant": pollutant,
        "reference_hour": ref,
        "cell_size_m": cell,
        "lat_step": lat_step,
        "lon_step": lon_step,
        "stations_used": used,
        "cells": [{"lat": c.lat, "lon": c.lon, "value": c.value, "level": pollutant_level(pollutant, c.value)} for c in cells],
    }


@router.get("/zones", response_model=AqZoneCollection, response_class=GeoJSONResponse,
            summary="Zones by nearest monitoring station (Voronoi), coloured by the latest NO2 / PM10 level",
            description="Splits the service area into Thiessen (Voronoi) polygons: every place belongs to the "
                        "closest station with a recent value of the pollutant. Computed in metres. "
                        "`maxRadius` (m) limits each zone to a disk around its station; 0 = no limit.")
def zones(
    pollutant: str = Query(default="NO2", pattern="^(NO2|PM10)$"),
    max_radius: int = Query(default=0, ge=0, le=20000, alias="maxRadius"),
):
    s = get_settings()
    with connect() as conn:
        readings, ref = repo.aq_readings_for_scoring(conn, s.aq_max_age_hours)
        info = {str(r["station_id"]): r for r in repo.aq_latest(conn)}
    sites = []
    for st in readings:
        value = st.no2 if pollutant == "NO2" else st.pm10
        if value is None:
            continue
        row = info.get(str(st.station_id), {})
        sites.append(ZoneSite(
            station_id=str(st.station_id), name=row.get("name") or str(st.station_id), lon=st.lon, lat=st.lat,
            value=value, measured_at=row.get("no2_at" if pollutant == "NO2" else "pm10_at"), source=row.get("source"),
        ))
    result = voronoi_zones(sites, s.service_area, float(max_radius))
    return {
        "type": "FeatureCollection",
        "pollutant": pollutant,
        "reference_hour": ref,
        "max_radius_m": max_radius,
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [z.ring]},
                "properties": {
                    "station_id": z.site.station_id, "name": z.site.name, "pollutant": pollutant,
                    "value": round(z.site.value, 1) if z.site.value is not None else None,
                    "level": pollutant_level(pollutant, z.site.value), "measured_at": z.site.measured_at,
                    "area_km2": z.area_km2, "source": z.site.source,
                },
            }
            for z in result
        ],
    }
