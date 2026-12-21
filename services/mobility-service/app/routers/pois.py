from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query

from .. import repo
from ..db import connect
from ..errors import AppError
from ..schemas import PoiCategory, PoiCollection, RoutePoi
from .common import GeoJSONResponse, bbox_param

router = APIRouter(tags=["Points of interest"])


def _props(r: dict) -> dict:
    is_wd = r["poi_id"].startswith("Q")
    return {
        "poi_id": r["poi_id"],
        "name": r["name"],
        "description": r["description"],
        "category": r["category"],
        "image_url": r["image_url"],
        "wikipedia_url": r["wikipedia_url"],
        "wikidata_url": f"https://www.wikidata.org/wiki/{r['poi_id']}" if is_wd else None,
        "source": r["source"],
    }


@router.get("/pois", response_model=PoiCollection, response_class=GeoJSONResponse,
            summary="Points of interest from Wikidata (GeoJSON)")
def list_pois(bbox=Depends(bbox_param), category: PoiCategory | None = None):
    with connect() as conn:
        rows = repo.pois(conn, bbox, category)
    return {
        "type": "FeatureCollection",
        "features": [
            {"type": "Feature", "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]}, "properties": _props(r)}
            for r in rows
        ],
    }


@router.get("/routes/plans/{plan_id}/alternatives/{alt_index}/pois", response_model=list[RoutePoi],
            tags=["Routes"], summary="Points of interest along a planned route, in route order")
def route_pois(
    plan_id: UUID,
    alt_index: int = Path(ge=0, le=2),
    radius: int = Query(default=150, ge=25, le=500, description="Max distance to the route (m)"),
    limit: int = Query(default=12, ge=1, le=50),
):
    with connect() as conn:
        rows = repo.pois_along_route(conn, plan_id, alt_index, radius, limit)
    if rows is None:
        raise AppError(404, "PLAN_NOT_FOUND", "Route plan/alternative not found or expired")
    return [{**_props(r), "lat": r["lat"], "lon": r["lon"], "distance_m": r["distance_m"], "position": r["position"]} for r in rows]
