from fastapi import APIRouter, Query

from .. import places
from ..schemas import Place

router = APIRouter(tags=["Geocoding"])


@router.get("/geocode", response_model=list[Place], summary="Place autocomplete restricted to Bilbao")
def geocode(q: str = Query(min_length=3, max_length=120), limit: int = Query(default=5, ge=1, le=10)):
    return places.search(q, limit)
