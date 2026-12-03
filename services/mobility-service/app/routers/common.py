from fastapi import Query
from fastapi.responses import JSONResponse

from ..errors import AppError
from ..geo import parse_bbox


class GeoJSONResponse(JSONResponse):
    media_type = "application/geo+json"


def bbox_param(
    bbox: str | None = Query(default=None, description="minLon,minLat,maxLon,maxLat (WGS84)", examples=["-2.98,43.24,-2.90,43.28"]),
):
    try:
        return parse_bbox(bbox)
    except ValueError as exc:
        raise AppError(400, "INVALID_BBOX", str(exc)) from exc
