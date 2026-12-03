from fastapi import APIRouter, Depends, Query

from .. import repo
from ..db import connect
from ..schemas import BikeStationCollection, BikeSummary
from .common import GeoJSONResponse, bbox_param

router = APIRouter(prefix="/bike-stations", tags=["Bikes"])


@router.get("", response_model=BikeStationCollection, response_class=GeoJSONResponse,
            summary="Bilbaobizi stations with latest availability (GeoJSON)")
def list_bike_stations(bbox=Depends(bbox_param), min_bikes: int | None = Query(default=None, ge=0)):
    with connect() as conn:
        rows = repo.bike_stations(conn, bbox, min_bikes)
    updated = max((r["reported_at"] for r in rows if r["reported_at"]), default=None)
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
                    "capacity": r["capacity"],
                    "bikes_available": r["bikes_available"],
                    "ebikes_available": r["ebikes_available"],
                    "docks_available": r["docks_available"],
                    "is_renting": r["is_renting"],
                    "reported_at": r["reported_at"],
                    "source": r["source"],
                },
            }
            for r in rows
        ],
    }


@router.get("/summary", response_model=BikeSummary, summary="City-wide totals")
def bike_summary():
    with connect() as conn:
        row = repo.bike_summary(conn)
    return {
        "stations_online": int(row["stations_online"] or 0),
        "bikes_available": int(row["bikes"] or 0),
        "ebikes_available": int(row["ebikes"] or 0),
        "data_updated_at": row["updated"],
    }
