"""Voronoi air-quality zones (nearest station)."""
import math
import random

from app.geo import haversine_m
from app.zones import Projection, ZoneSite, clip_convex, disk, polygon_area, voronoi_zones

AREA = (-3.05, 43.20, -2.85, 43.33)
SITES = [
    ZoneSite("1", "Mazarredo", -2.935, 43.267, 41.0),
    ZoneSite("2", "Europa", -2.909, 43.254, 22.0),
    ZoneSite("3", "Txurdinaga", -2.913, 43.259, 15.0),
    ZoneSite("4", "Barakaldo", -2.992, 43.296, 30.0),
]


def _inside(ring, lon, lat) -> bool:
    """Ray casting point-in-polygon."""
    hit = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        if (y1 > lat) != (y2 > lat) and lon < x1 + (lat - y1) * (x2 - x1) / (y2 - y1):
            hit = not hit
    return hit


def test_zones_tile_the_area_without_gaps():
    zones = voronoi_zones(SITES, AREA)
    assert [z.site.station_id for z in zones] == ["1", "2", "3", "4"]
    p = Projection(-2.95, 43.265)
    x0, y0 = p.fwd(AREA[0], AREA[1])
    x1, y1 = p.fwd(AREA[2], AREA[3])
    total = (x1 - x0) * (y1 - y0) / 1e6
    assert abs(sum(z.area_km2 for z in zones) - total) < 0.1
    assert all(z.ring[0] == z.ring[-1] for z in zones)


def test_every_point_belongs_to_its_nearest_station():
    zones = voronoi_zones(SITES, AREA)
    rnd = random.Random(7)
    for _ in range(400):
        lon, lat = rnd.uniform(AREA[0], AREA[2]), rnd.uniform(AREA[1], AREA[3])
        nearest = min(SITES, key=lambda s: haversine_m(lon, lat, s.lon, s.lat)).station_id
        owners = [z.site.station_id for z in zones if _inside(z.ring, lon, lat)]
        assert owners in ([nearest], []) or len(owners) == 1  # boundary points may fall in none
        if owners:
            assert owners == [nearest]


def test_radius_limit_and_filtering():
    zones = voronoi_zones(SITES + [ZoneSite("x", "Far", 1.0, 50.0, 9.0), ZoneSite("d", "Dup", -2.935, 43.267, 1.0)],
                          AREA, max_radius_m=1000)
    assert [z.site.station_id for z in zones] == ["1", "2", "3", "4"]   # outside + duplicate dropped
    assert all(z.area_km2 <= math.pi * 1.0 + 0.01 for z in zones)
    assert next(z for z in zones if z.site.station_id == "4").area_km2 > 3.0  # isolated → full disk


def test_geometry_helpers():
    sq = [(0, 0), (2, 0), (2, 2), (0, 2)]
    assert polygon_area(sq) == 4
    assert abs(polygon_area(clip_convex(sq, [(1, -1), (3, -1), (3, 3), (1, 3)])) - 2) < 1e-9
    assert abs(polygon_area(disk((0, 0), 1, 360)) - math.pi) < 1e-3
    assert voronoi_zones([], AREA) == []
    (only,) = voronoi_zones(SITES[:1], AREA)
    assert only.area_km2 > 200
