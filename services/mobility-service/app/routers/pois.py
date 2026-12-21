from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query

from .. import repo
from ..db import connect
from ..errors import AppError
from ..ingestion.parsers import pick_lang
from .. import semantic
from ..config import get_settings
from ..schemas import PoiCategory, PoiCollection, PoiSearchResult, RoutePoi
from .common import GeoJSONResponse, bbox_param

router = APIRouter(tags=["Points of interest"])


LANG = Query(default="es", pattern="^(es|eu|en)$", description="Language of names and descriptions (falls back to es → eu → en)")


def _props(r: dict, lang: str = "es") -> dict:
    is_wd = r["poi_id"].startswith("Q")
    return {
        "poi_id": r["poi_id"],
        "name": pick_lang(r.get("names"), lang, r["name"]),
        "description": pick_lang(r.get("descriptions"), lang, r["description"]),
        "category": r["category"],
        "image_url": r["image_url"],
        "wikipedia_url": pick_lang(r.get("wikipedia_urls"), lang, r["wikipedia_url"]),
        "wikidata_url": f"https://www.wikidata.org/wiki/{r['poi_id']}" if is_wd else None,
        "source": r["source"],
    }


@router.get("/pois", response_model=PoiCollection, response_class=GeoJSONResponse,
            summary="Points of interest from Wikidata (GeoJSON)")
def list_pois(bbox=Depends(bbox_param), category: PoiCategory | None = None, lang: str = LANG):
    with connect() as conn:
        rows = repo.pois(conn, bbox, category)
    return {
        "type": "FeatureCollection",
        "features": [
            {"type": "Feature", "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]}, "properties": _props(r, lang)}
            for r in rows
        ],
    }


@router.get("/pois/search", response_model=PoiSearchResult,
            summary="Semantic search of points of interest (multilingual embeddings)",
            description="Ranks POIs by meaning, not keywords: 'algo tranquilo con arte cerca de la ría' finds "
                        "museums and parks by the river. Falls back to text matching (mode=text) if the "
                        "embedding model is unavailable.")
def search_pois(
    q: str = Query(min_length=2, max_length=200, description="Free-text query in Spanish, Basque or English"),
    lang: str = LANG,
    limit: int = Query(default=8, ge=1, le=30),
):
    with connect() as conn:
        rows, mode = semantic.search(conn, q, limit)
    return {
        "query": q,
        "mode": mode,
        "model": get_settings().semantic_model if mode == "semantic" else None,
        "results": [{**_props(r, lang), "lat": r["lat"], "lon": r["lon"], "score": r["score"]} for r in rows],
    }


@router.get("/routes/plans/{plan_id}/alternatives/{alt_index}/pois", response_model=list[RoutePoi],
            tags=["Routes"], summary="Points of interest along a planned route, in route order")
def route_pois(
    plan_id: UUID,
    alt_index: int = Path(ge=0, le=2),
    radius: int = Query(default=150, ge=25, le=500, description="Max distance to the route (m)"),
    limit: int = Query(default=12, ge=1, le=50),
    lang: str = LANG,
):
    with connect() as conn:
        rows = repo.pois_along_route(conn, plan_id, alt_index, radius, limit)
    if rows is None:
        raise AppError(404, "PLAN_NOT_FOUND", "Route plan/alternative not found or expired")
    return [{**_props(r, lang), "lat": r["lat"], "lon": r["lon"], "distance_m": r["distance_m"], "position": r["position"]} for r in rows]
