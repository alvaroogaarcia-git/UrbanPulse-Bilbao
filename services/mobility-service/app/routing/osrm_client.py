"""Keyless street routing with OSRM (routing.openstreetmap.de, FOSSGIS).

Used when no OpenRouteService key is configured (or ORS fails). Real street/cycle
network from OpenStreetMap, with alternatives, but no elevation data. Fair-use public
service: identify the app with a User-Agent and keep the volume low.
"""
import httpx

from ..config import get_settings
from .models import OSRM_PROFILES, RawRoute, parse_osrm_routes


class OsrmError(RuntimeError):
    pass


def directions(mode: str, origin: tuple[float, float], destination: tuple[float, float]) -> list[RawRoute]:
    s = get_settings()
    coords = f"{origin[0]:.6f},{origin[1]:.6f};{destination[0]:.6f},{destination[1]:.6f}"
    url = f"{s.osrm_base_url}/{OSRM_PROFILES[mode]}/route/v1/driving/{coords}"
    params = {"alternatives": "3", "overview": "full", "geometries": "geojson", "steps": "false"}
    try:
        resp = httpx.get(url, params=params, timeout=s.http_timeout_s,
                         headers={"User-Agent": "UrbanPulseBilbao/0.1 (university project)"})
    except httpx.HTTPError as exc:
        raise OsrmError(f"OSRM unreachable: {exc}") from exc
    if resp.status_code != 200:
        raise OsrmError(f"OSRM HTTP {resp.status_code}: {resp.text[:200]}")
    routes = parse_osrm_routes(resp.json(), mode)
    if not routes:
        raise OsrmError("OSRM returned no routes")
    return routes
