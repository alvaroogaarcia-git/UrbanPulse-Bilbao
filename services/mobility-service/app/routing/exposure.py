"""Air-pollution exposure along a route (pure functions).

* Concentrations at each sample point are interpolated by inverse distance
  weighting (IDW, power 2) from monitoring stations with recent data.
* The exposure index of a point is the mean of the available ratios
  NO2 / WHO_NO2 and PM10 / WHO_PM10 (WHO 2021 24-h guideline values), so
  1.0 means "at the guideline". With equally spaced samples and constant
  speed, the simple mean over samples is the time-weighted mean.
"""
import math
from dataclasses import dataclass

from ..geo import haversine_m


@dataclass(frozen=True)
class StationReading:
    station_id: str
    lon: float
    lat: float
    no2: float | None
    pm10: float | None


@dataclass(frozen=True)
class ExposureResult:
    no2_avg: float | None
    pm10_avg: float | None
    index: float | None


def idw(
    lon: float,
    lat: float,
    points: list[tuple[float, float, float]],
    power: float = 2.0,
    min_dist_m: float = 25.0,
    max_dist_m: float = 15_000.0,
) -> float | None:
    """Inverse-distance-weighted value at (lon, lat) from (lon, lat, value) points."""
    num = 0.0
    den = 0.0
    for p_lon, p_lat, value in points:
        d = haversine_m(lon, lat, p_lon, p_lat)
        if d > max_dist_m:
            continue
        if d < min_dist_m:
            d = min_dist_m
        w = 1.0 / d ** power
        num += w * value
        den += w
    return num / den if den > 0 else None


def route_exposure(
    samples: list[tuple[float, float]],
    stations: list[StationReading],
    who_no2: float,
    who_pm10: float,
) -> ExposureResult:
    no2_pts = [(s.lon, s.lat, s.no2) for s in stations if s.no2 is not None]
    pm_pts = [(s.lon, s.lat, s.pm10) for s in stations if s.pm10 is not None]
    if not samples or (not no2_pts and not pm_pts):
        return ExposureResult(None, None, None)

    no2_vals: list[float] = []
    pm_vals: list[float] = []
    idx_vals: list[float] = []
    for lon, lat in samples:
        no2 = idw(lon, lat, no2_pts) if no2_pts else None
        pm10 = idw(lon, lat, pm_pts) if pm_pts else None
        ratios = []
        if no2 is not None:
            no2_vals.append(no2)
            ratios.append(no2 / who_no2)
        if pm10 is not None:
            pm_vals.append(pm10)
            ratios.append(pm10 / who_pm10)
        if ratios:
            idx_vals.append(sum(ratios) / len(ratios))

    def mean(v):
        return round(sum(v) / len(v), 2) if v else None

    return ExposureResult(mean(no2_vals), mean(pm_vals), round(sum(idx_vals) / len(idx_vals), 3) if idx_vals else None)


# European Air Quality Index (EEA) hourly bands, µg/m³ — upper bounds per level
_EAQI_BANDS = {
    "NO2": [(40, "good"), (90, "fair"), (120, "moderate"), (230, "poor")],
    "PM10": [(20, "good"), (40, "fair"), (50, "moderate"), (100, "poor")],
}
_LEVEL_ORDER = ["good", "fair", "moderate", "poor", "very_poor"]


def _band(pollutant: str, value: float) -> str:
    for upper, level in _EAQI_BANDS[pollutant]:
        if value < upper:
            return level
    return "very_poor"


def eaqi_level(no2: float | None, pm10: float | None) -> str:
    """Worst EAQI level among the available pollutants, or 'unknown'."""
    levels = []
    if no2 is not None:
        levels.append(_band("NO2", no2))
    if pm10 is not None:
        levels.append(_band("PM10", pm10))
    if not levels:
        return "unknown"
    return max(levels, key=_LEVEL_ORDER.index)


def level_rank(level: str) -> int:
    return _LEVEL_ORDER.index(level) if level in _LEVEL_ORDER else -1


def pollutant_level(pollutant: str, value: float | None) -> str:
    """EAQI level for a single pollutant (NO2 or PM10)."""
    if value is None or pollutant not in _EAQI_BANDS:
        return "unknown"
    return _band(pollutant, value)


@dataclass(frozen=True)
class GridCell:
    lat: float
    lon: float
    value: float


def idw_grid(
    stations: list[StationReading],
    pollutant: str,
    bbox: tuple[float, float, float, float],
    cell_m: float,
    max_station_dist_m: float = 3000.0,
) -> tuple[list[GridCell], float, float]:
    """Estimate a pollutant on a regular grid by IDW.

    Cells farther than `max_station_dist_m` from every station are left out: an
    estimate there would be an extrapolation the network cannot support.
    Returns (cells, lat_step, lon_step) with cell centres in WGS84.
    """
    pts = [(s.lon, s.lat, s.no2 if pollutant == "NO2" else s.pm10) for s in stations]
    pts = [(lon, lat, v) for lon, lat, v in pts if v is not None]
    min_lon, min_lat, max_lon, max_lat = bbox
    lat_mid = (min_lat + max_lat) / 2
    lat_step = cell_m / 110_540.0
    lon_step = cell_m / (111_320.0 * math.cos(math.radians(lat_mid)))
    cells: list[GridCell] = []
    if not pts:
        return cells, lat_step, lon_step
    lat = min_lat + lat_step / 2
    while lat < max_lat:
        lon = min_lon + lon_step / 2
        while lon < max_lon:
            nearest = min(haversine_m(lon, lat, p[0], p[1]) for p in pts)
            if nearest <= max_station_dist_m:
                v = idw(lon, lat, pts, max_dist_m=15_000.0)
                if v is not None:
                    cells.append(GridCell(round(lat, 6), round(lon, 6), round(v, 1)))
            lon += lon_step
        lat += lat_step
    return cells, lat_step, lon_step
