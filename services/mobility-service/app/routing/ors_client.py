"""OpenRouteService HTTP client (directions + geocoding)."""
import httpx

from ..config import get_settings
from .models import ORS_PROFILES, RawRoute, parse_ors_directions


class OrsError(RuntimeError):
    pass


def directions(mode: str, origin: tuple[float, float], destination: tuple[float, float]) -> list[RawRoute]:
    s = get_settings()
    profile = ORS_PROFILES[mode]
    body = {
        "coordinates": [list(origin), list(destination)],
        "elevation": True,
        "instructions": False,
        "alternative_routes": {"target_count": 3, "weight_factor": 1.6, "share_factor": 0.6},
    }
    try:
        resp = httpx.post(
            f"{s.ors_base_url}/v2/directions/{profile}/geojson",
            json=body,
            headers={"Authorization": s.ors_api_key, "Accept": "application/geo+json, application/json"},
            timeout=s.http_timeout_s,
        )
    except httpx.HTTPError as exc:
        raise OrsError(f"ORS unreachable: {exc}") from exc
    if resp.status_code != 200:
        raise OrsError(f"ORS HTTP {resp.status_code}: {resp.text[:300]}")
    routes = parse_ors_directions(resp.json())
    if not routes:
        raise OrsError("ORS returned no routes")
    return routes


def geocode(query: str, limit: int = 5) -> list[dict]:
    s = get_settings()
    min_lon, min_lat, max_lon, max_lat = s.service_area
    params = {
        "api_key": s.ors_api_key,
        "text": query,
        "size": limit,
        "boundary.rect.min_lon": min_lon,
        "boundary.rect.min_lat": min_lat,
        "boundary.rect.max_lon": max_lon,
        "boundary.rect.max_lat": max_lat,
        "boundary.country": "ES",
    }
    try:
        resp = httpx.get(f"{s.ors_base_url}/geocode/search", params=params, timeout=s.http_timeout_s)
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise OrsError(f"ORS geocode failed: {exc}") from exc
    out = []
    for feat in resp.json().get("features", []):
        coords = (feat.get("geometry") or {}).get("coordinates") or []
        if len(coords) >= 2:
            out.append({"label": (feat.get("properties") or {}).get("label", query), "lon": coords[0], "lat": coords[1]})
    return out
