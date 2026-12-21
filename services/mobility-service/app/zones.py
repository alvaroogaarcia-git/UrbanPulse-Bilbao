"""Air-quality zones: Bilbao split by nearest monitoring station (Voronoi / Thiessen polygons).

Every point of the service area belongs to the station closest to it, so each station
"represents" one zone, painted with the European AQ level of its latest NO2 (or PM10).

Computed in pure Python (no PostGIS needed, unit-testable):
  1. project lon/lat to local metres (equirectangular around the area's centre — the error
     is negligible at city scale, unlike Voronoi in raw degrees, which would stretch zones
     east–west at Bilbao's latitude);
  2. a station's cell = the service-area rectangle clipped by the perpendicular-bisector
     half-plane against every other station (Sutherland–Hodgman on convex polygons);
  3. optionally intersect it with a disk of `max_radius_m` around the station, so a station
     does not "represent" places it is far from (same idea as the IDW surface);
  4. project back to lon/lat and compute the area.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .geo import EARTH_RADIUS_M

Point = tuple[float, float]


@dataclass(frozen=True)
class ZoneSite:
    station_id: str
    name: str
    lon: float
    lat: float
    value: float | None
    measured_at: object = None
    source: str | None = None


@dataclass
class Zone:
    site: ZoneSite
    ring: list[list[float]]  # closed [lon, lat] ring (GeoJSON Polygon exterior)
    area_km2: float


class Projection:
    """Local equirectangular projection around (lon0, lat0), in metres."""

    def __init__(self, lon0: float, lat0: float):
        self.lon0, self.lat0 = lon0, lat0
        self.kx = math.radians(1) * EARTH_RADIUS_M * math.cos(math.radians(lat0))
        self.ky = math.radians(1) * EARTH_RADIUS_M

    def fwd(self, lon: float, lat: float) -> Point:
        return ((lon - self.lon0) * self.kx, (lat - self.lat0) * self.ky)

    def inv(self, x: float, y: float) -> Point:
        return (self.lon0 + x / self.kx, self.lat0 + y / self.ky)


def clip_half_plane(poly: list[Point], a: Point, b: Point) -> list[Point]:
    """Keep the part of a convex polygon closer to site `a` than to site `b`."""
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    nx, ny = b[0] - a[0], b[1] - a[1]  # points with (p - m)·n <= 0 are on a's side

    def inside(p: Point) -> bool:
        return (p[0] - mx) * nx + (p[1] - my) * ny <= 1e-9

    def cross(p: Point, q: Point) -> Point:
        dp = (p[0] - mx) * nx + (p[1] - my) * ny
        dq = (q[0] - mx) * nx + (q[1] - my) * ny
        t = dp / (dp - dq)
        return (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]))

    out: list[Point] = []
    for i, cur in enumerate(poly):
        prev = poly[i - 1]
        if inside(cur):
            if not inside(prev):
                out.append(cross(prev, cur))
            out.append(cur)
        elif inside(prev):
            out.append(cross(prev, cur))
    return out


def clip_convex(poly: list[Point], clip: list[Point]) -> list[Point]:
    """Intersection of two convex polygons (clip given counter-clockwise)."""
    out = poly
    for i in range(len(clip)):
        if not out:
            break
        p, q = clip[i - 1], clip[i]
        ex, ey = q[0] - p[0], q[1] - p[1]
        inp = out
        out = []

        def inside(r: Point) -> bool:
            return ex * (r[1] - p[1]) - ey * (r[0] - p[0]) >= -1e-9

        def cross(r: Point, s: Point) -> Point:
            dr = ex * (r[1] - p[1]) - ey * (r[0] - p[0])
            ds = ex * (s[1] - p[1]) - ey * (s[0] - p[0])
            t = dr / (dr - ds)
            return (r[0] + t * (s[0] - r[0]), r[1] + t * (s[1] - r[1]))

        for j, cur in enumerate(inp):
            prev = inp[j - 1]
            if inside(cur):
                if not inside(prev):
                    out.append(cross(prev, cur))
                out.append(cur)
            elif inside(prev):
                out.append(cross(prev, cur))
    return out


def polygon_area(poly: list[Point]) -> float:
    """Shoelace formula (m², positive)."""
    return abs(sum(poly[i - 1][0] * p[1] - p[0] * poly[i - 1][1] for i, p in enumerate(poly))) / 2


def disk(center: Point, r: float, n: int = 48) -> list[Point]:
    return [(center[0] + r * math.cos(2 * math.pi * k / n), center[1] + r * math.sin(2 * math.pi * k / n)) for k in range(n)]


def voronoi_zones(
    sites: list[ZoneSite],
    area: tuple[float, float, float, float],
    max_radius_m: float = 0.0,
) -> list[Zone]:
    """One zone per site inside `area` (min_lon, min_lat, max_lon, max_lat).
    Duplicate locations keep the first site. max_radius_m <= 0 → no distance limit."""
    min_lon, min_lat, max_lon, max_lat = area
    proj = Projection((min_lon + max_lon) / 2, (min_lat + max_lat) / 2)
    x0, y0 = proj.fwd(min_lon, min_lat)
    x1, y1 = proj.fwd(max_lon, max_lat)
    box = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]  # counter-clockwise

    uniq: list[ZoneSite] = []
    seen: set[tuple[float, float]] = set()
    for s in sites:
        key = (round(s.lon, 6), round(s.lat, 6))
        if key not in seen and min_lon <= s.lon <= max_lon and min_lat <= s.lat <= max_lat:
            seen.add(key)
            uniq.append(s)
    pts = [proj.fwd(s.lon, s.lat) for s in uniq]

    zones: list[Zone] = []
    for i, s in enumerate(uniq):
        cell = list(box)
        for j, other in enumerate(pts):
            if j != i:
                cell = clip_half_plane(cell, pts[i], other)
                if not cell:
                    break
        if max_radius_m > 0 and cell:
            cell = clip_convex(cell, disk(pts[i], max_radius_m))
        if len(cell) < 3:
            continue
        ring = [list(map(lambda v: round(v, 6), proj.inv(x, y))) for x, y in cell]
        ring.append(ring[0])
        zones.append(Zone(site=s, ring=ring, area_km2=round(polygon_area(cell) / 1e6, 2)))
    return zones
