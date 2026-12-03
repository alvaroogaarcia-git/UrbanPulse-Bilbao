"""Pure geometry helpers (no external dependencies)."""
import math

EARTH_RADIUS_M = 6_371_008.8

Coord = list[float]  # [lon, lat] or [lon, lat, elevation]


def haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def polyline_length_m(coords: list[Coord]) -> float:
    return sum(
        haversine_m(a[0], a[1], b[0], b[1]) for a, b in zip(coords, coords[1:])
    )


def parse_bbox(value: str | None) -> tuple[float, float, float, float] | None:
    """Parse 'minLon,minLat,maxLon,maxLat'. Raises ValueError if malformed."""
    if value is None or value.strip() == "":
        return None
    parts = [float(p) for p in value.split(",")]
    if len(parts) != 4:
        raise ValueError("bbox must have 4 comma-separated numbers")
    min_lon, min_lat, max_lon, max_lat = parts
    if not (-180 <= min_lon < max_lon <= 180 and -90 <= min_lat < max_lat <= 90):
        raise ValueError("bbox coordinates out of range or inverted")
    return min_lon, min_lat, max_lon, max_lat


def in_area(lon: float, lat: float, area: tuple[float, float, float, float]) -> bool:
    min_lon, min_lat, max_lon, max_lat = area
    return min_lon <= lon <= max_lon and min_lat <= lat <= max_lat


def to_2d(coords: list[Coord]) -> list[list[float]]:
    return [[c[0], c[1]] for c in coords]
