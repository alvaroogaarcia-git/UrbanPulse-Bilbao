"""Pollution alerts for saved routes (pure functions) and the in-process event hub for SSE.

When new air-quality data arrives, the service pushes it to every open browser
(Server-Sent Events). Each browser then asks which of its saved routes are affected:
a route raises an alert when the estimated exposure along it (same IDW model as the
route planner) reaches the WHO guideline, or when a station with a "poor" or worse
European AQ level is close to the route.
"""
from __future__ import annotations

import asyncio
import json
import math
from dataclasses import dataclass, field

from .geo import EARTH_RADIUS_M, haversine_m
from .routing.exposure import StationReading, eaqi_level, level_rank, route_exposure

NEAR_ROUTE_M = 500.0
WARN_INDEX = 1.0   # exposure at the WHO 24-h guideline
DANGER_INDEX = 1.5
BAD_LEVEL = "poor"


@dataclass
class RouteAlert:
    route_id: str
    name: str
    severity: str  # warning | danger
    exposure_index: float | None
    reasons: list[str] = field(default_factory=list)
    stations: list[str] = field(default_factory=list)


def _xy(lon: float, lat: float, lat0: float) -> tuple[float, float]:
    """Local equirectangular projection in metres (fine at city scale)."""
    return (math.radians(lon) * EARTH_RADIUS_M * math.cos(math.radians(lat0)), math.radians(lat) * EARTH_RADIUS_M)


def distance_to_route_m(lon: float, lat: float, coords: list[list[float]]) -> float:
    """Shortest distance from a point to a polyline [[lon, lat], …]."""
    if not coords:
        return math.inf
    if len(coords) == 1:
        return haversine_m(lon, lat, coords[0][0], coords[0][1])
    px, py = _xy(lon, lat, lat)
    best = math.inf
    for a, b in zip(coords, coords[1:]):
        ax, ay = _xy(a[0], a[1], lat)
        bx, by = _xy(b[0], b[1], lat)
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
        best = min(best, math.hypot(px - (ax + t * dx), py - (ay + t * dy)))
    return best


def densify(coords: list[list[float]], step_m: float = 100.0) -> list[tuple[float, float]]:
    """Points at most step_m apart along the polyline (so sparse lines are sampled fairly)."""
    if not coords:
        return []
    out = [(coords[0][0], coords[0][1])]
    for a, b in zip(coords, coords[1:]):
        d = haversine_m(a[0], a[1], b[0], b[1])
        n = max(1, int(d // step_m))
        out += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(1, n + 1)]
    return out


def route_alerts(
    routes: list[dict],
    stations: list[StationReading],
    who_no2: float,
    who_pm10: float,
    names: dict[str, str] | None = None,
) -> list[RouteAlert]:
    """routes: [{"id", "name", "coordinates": [[lon, lat], …]}]. Returns only affected routes."""
    names = names or {}
    alerts: list[RouteAlert] = []
    for r in routes:
        coords = [c[:2] for c in r.get("coordinates") or [] if len(c) >= 2]
        if len(coords) < 2:
            continue
        exp = route_exposure(densify(coords), stations, who_no2, who_pm10)
        reasons: list[str] = []
        near: list[str] = []
        worst = -1
        for s in stations:
            lvl = eaqi_level(s.no2, s.pm10)
            if level_rank(lvl) >= level_rank(BAD_LEVEL) and distance_to_route_m(s.lon, s.lat, coords) <= NEAR_ROUTE_M:
                near.append(names.get(s.station_id, s.station_id))
                worst = max(worst, level_rank(lvl))
        if near:
            reasons.append("station_poor_nearby")
        if exp.index is not None and exp.index >= WARN_INDEX:
            reasons.append("exposure_above_who")
        if not reasons:
            continue
        danger = (exp.index is not None and exp.index >= DANGER_INDEX) or worst >= level_rank("very_poor")
        alerts.append(RouteAlert(
            route_id=str(r.get("id")), name=str(r.get("name") or ""), severity="danger" if danger else "warning",
            exposure_index=None if exp.index is None else round(exp.index, 2), reasons=reasons, stations=near,
        ))
    return alerts


# ------------------------------------------------------------------ SSE hub
def sse_message(event: str, data, event_id: str | None = None) -> str:
    """One Server-Sent Events message (data is JSON-encoded on a single line)."""
    lines = []
    if event_id:
        lines.append(f"id: {event_id}")
    lines.append(f"event: {event}")
    lines.append("data: " + json.dumps(data, default=str, ensure_ascii=False, separators=(",", ":")))
    return "\n".join(lines) + "\n\n"


class EventHub:
    """Fan-out of events to every open SSE connection of this process."""

    def __init__(self, queue_size: int = 20):
        self._subs: set[asyncio.Queue] = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._queue_size = queue_size

    def bind(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    @property
    def subscribers(self) -> int:
        return len(self._subs)

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=self._queue_size)
        self._subs.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subs.discard(q)

    def publish(self, event: str, data) -> None:
        """Call from the event loop. A slow client just loses old events."""
        for q in list(self._subs):
            if q.full():
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            q.put_nowait((event, data))

    def publish_threadsafe(self, event: str, data) -> None:
        """Call from a worker thread (e.g. the ingestion scheduler)."""
        if self._loop is not None and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self.publish, event, data)


hub = EventHub()
