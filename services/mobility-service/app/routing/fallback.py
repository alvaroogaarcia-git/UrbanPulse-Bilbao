"""Geometric fallback routing, used when no ORS API key is configured
(or ORS fails and ORS_FALLBACK_ON_ERROR=true).

It does not know the street network: it builds three smooth candidate paths
(direct + two curved detours), inflates their length by a network factor and
derives durations from typical speeds. Elevation is unknown (0)."""
import math

from ..geo import polyline_length_m
from .models import RawRoute

SPEEDS_KMH = {"walking": 4.8, "cycling": 15.0, "ebike": 19.0}
NETWORK_FACTOR = 1.25          # straight line → street network approximation
DETOUR_OFFSETS = (0.0, 0.18, -0.18)  # perpendicular offset as a fraction of the distance
POINTS_PER_ROUTE = 24


def _bezier(p0, p1, p2, n):
    pts = []
    for i in range(n + 1):
        t = i / n
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t ** 2 * p2[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t ** 2 * p2[1]
        pts.append((x, y))
    return pts


def fallback_routes(o_lon: float, o_lat: float, d_lon: float, d_lat: float, mode: str) -> list[RawRoute]:
    # Local equirectangular projection (metres) around the midpoint
    lat0 = math.radians((o_lat + d_lat) / 2)
    kx = 111_320.0 * math.cos(lat0)
    ky = 110_540.0

    def to_xy(lon, lat):
        return ((lon - o_lon) * kx, (lat - o_lat) * ky)

    def to_lonlat(x, y):
        return [round(o_lon + x / kx, 6), round(o_lat + y / ky, 6)]

    a = to_xy(o_lon, o_lat)
    b = to_xy(d_lon, d_lat)
    dx, dy = b[0] - a[0], b[1] - a[1]
    dist = math.hypot(dx, dy)
    if dist == 0:
        return []
    # unit normal
    nx, ny = -dy / dist, dx / dist
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)

    speed_ms = SPEEDS_KMH.get(mode, SPEEDS_KMH["walking"]) / 3.6
    routes: list[RawRoute] = []
    for offset in DETOUR_OFFSETS:
        ctrl = (mid[0] + nx * dist * offset * 2, mid[1] + ny * dist * offset * 2)
        coords = [to_lonlat(x, y) for x, y in _bezier(a, ctrl, b, POINTS_PER_ROUTE)]
        length = polyline_length_m(coords) * NETWORK_FACTOR
        routes.append(
            RawRoute(
                coords=coords,
                distance_m=length,
                duration_s=length / speed_ms,
                extra={"approximate": True},
            )
        )
    return routes
