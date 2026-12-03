"""Routing data structures and OpenRouteService response parsing (pure)."""
from dataclasses import dataclass, field

from ..geo import Coord, polyline_length_m

ORS_PROFILES = {
    "walking": "foot-walking",
    "cycling": "cycling-regular",
    "ebike": "cycling-electric",
}


@dataclass
class RawRoute:
    coords: list[Coord]               # [lon, lat] or [lon, lat, ele]
    distance_m: float
    duration_s: float
    ascent_m: float = 0.0
    descent_m: float = 0.0
    extra: dict = field(default_factory=dict)


def parse_ors_directions(doc: dict) -> list[RawRoute]:
    """Parse an ORS /v2/directions/{profile}/geojson FeatureCollection."""
    routes: list[RawRoute] = []
    for feature in doc.get("features", []):
        geometry = feature.get("geometry") or {}
        if geometry.get("type") != "LineString":
            continue
        coords = geometry.get("coordinates") or []
        if len(coords) < 2:
            continue
        props = feature.get("properties") or {}
        summary = props.get("summary") or {}
        distance = float(summary.get("distance") or polyline_length_m(coords))
        duration = float(summary.get("duration") or 0.0)
        routes.append(
            RawRoute(
                coords=coords,
                distance_m=distance,
                duration_s=duration,
                ascent_m=float(props.get("ascent") or 0.0),
                descent_m=float(props.get("descent") or 0.0),
            )
        )
    return routes[:3]
