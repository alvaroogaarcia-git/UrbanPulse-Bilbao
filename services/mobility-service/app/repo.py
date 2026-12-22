"""SQL access for mobility_db (SQLAlchemy Core + PostGIS functions)."""
from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from .config import get_settings
from .routing.exposure import StationReading


def f(v: Any) -> float | None:
    """Decimal/None → float/None."""
    if v is None:
        return None
    return float(v) if isinstance(v, Decimal) else v


def _bbox_clause(bbox, alias: str) -> tuple[str, dict]:
    if bbox is None:
        return "", {}
    return (
        f" AND {alias}.geom && ST_MakeEnvelope(:minx, :miny, :maxx, :maxy, 4326)",
        {"minx": bbox[0], "miny": bbox[1], "maxx": bbox[2], "maxy": bbox[3]},
    )


# ------------------------------------------------------------------ bikes
def bike_stations(conn: Connection, bbox=None, min_bikes: int | None = None) -> list[dict]:
    clause, params = _bbox_clause(bbox, "s")
    sql = f"""
        SELECT s.station_id, s.name, s.capacity, s.source,
               ST_X(s.geom) AS lon, ST_Y(s.geom) AS lat,
               st.bikes_available, st.ebikes_available, st.docks_available,
               st.is_renting, st.reported_at
        FROM bike_station s
        LEFT JOIN LATERAL (
            SELECT * FROM bike_station_status x
            WHERE x.station_id = s.station_id
            ORDER BY x.reported_at DESC LIMIT 1
        ) st ON true
        WHERE true {clause}
        ORDER BY s.name
    """
    rows = [dict(r._mapping) for r in conn.execute(text(sql), params)]
    if min_bikes is not None:
        rows = [r for r in rows if (r["bikes_available"] or 0) >= min_bikes]
    return rows


def bike_summary(conn: Connection) -> dict:
    row = conn.execute(text("""
        SELECT count(*) FILTER (WHERE st.is_renting) AS stations_online,
               coalesce(sum(st.bikes_available), 0)  AS bikes,
               coalesce(sum(st.ebikes_available), 0) AS ebikes,
               max(st.reported_at)                   AS updated
        FROM bike_station s
        LEFT JOIN LATERAL (
            SELECT * FROM bike_station_status x WHERE x.station_id = s.station_id
            ORDER BY x.reported_at DESC LIMIT 1
        ) st ON true
    """)).one()
    return dict(row._mapping)


def nearest_bike_stations(conn: Connection, lon: float, lat: float, limit: int = 3) -> list[dict]:
    sql = """
        SELECT s.station_id, s.name, ST_X(s.geom) AS lon, ST_Y(s.geom) AS lat,
               round(ST_Distance(s.geom::geography, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography)) AS distance_m,
               st.bikes_available, st.ebikes_available, st.docks_available
        FROM bike_station s
        LEFT JOIN LATERAL (
            SELECT * FROM bike_station_status x WHERE x.station_id = s.station_id
            ORDER BY x.reported_at DESC LIMIT 1
        ) st ON true
        ORDER BY s.geom <-> ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)
        LIMIT :limit
    """
    return [dict(r._mapping) for r in conn.execute(text(sql), {"lon": lon, "lat": lat, "limit": limit})]


# ------------------------------------------------------------ air quality
_AQ_LATEST_SQL = """
    SELECT s.station_id, s.name, s.municipality, s.station_type, s.source,
           ST_X(s.geom) AS lon, ST_Y(s.geom) AS lat,
           no2.value_ugm3 AS no2, no2.measured_at AS no2_at,
           pm.value_ugm3  AS pm10, pm.measured_at AS pm10_at
    FROM aq_station s
    LEFT JOIN LATERAL (
        SELECT value_ugm3, measured_at FROM aq_measurement m
        WHERE m.station_id = s.station_id AND m.pollutant = 'NO2'
        ORDER BY m.measured_at DESC LIMIT 1
    ) no2 ON true
    LEFT JOIN LATERAL (
        SELECT value_ugm3, measured_at FROM aq_measurement m
        WHERE m.station_id = s.station_id AND m.pollutant = 'PM10'
        ORDER BY m.measured_at DESC LIMIT 1
    ) pm ON true
    WHERE s.active {clause}
    ORDER BY s.name
"""


def aq_latest(conn: Connection, bbox=None) -> list[dict]:
    clause, params = _bbox_clause(bbox, "s")
    rows = []
    for r in conn.execute(text(_AQ_LATEST_SQL.format(clause=clause)), params):
        d = dict(r._mapping)
        d["no2"], d["pm10"] = f(d["no2"]), f(d["pm10"])
        stamps = [t for t in (d["no2_at"], d["pm10_at"]) if t is not None]
        d["measured_at"] = max(stamps) if stamps else None
        rows.append(d)
    return rows


def aq_readings_for_scoring(conn: Connection, max_age_hours: int,
                            stale_limit_hours: int | None = None) -> tuple[list[StationReading], datetime | None]:
    """Latest NO2/PM10 per active station, as one consistent snapshot of the network.

    The reference is the newest hour published by any station (normally the last hour; older
    when Open Data Euskadi is late publishing). Values more than max_age_hours older than that
    reference are ignored, and so is everything if the reference itself is older than
    stale_limit_hours. The reference time is returned so the client can show how old the data is."""
    if stale_limit_hours is None:
        stale_limit_hours = get_settings().aq_stale_limit_hours
    rows = conn.execute(text(_AQ_LATEST_SQL.format(clause=""))).all()
    now = conn.execute(text("SELECT now()")).scalar_one()
    stamps = [t for r in rows for t in (r._mapping["no2_at"], r._mapping["pm10_at"]) if t is not None]
    newest = max(stamps) if stamps else None
    if newest is None or (now - newest).total_seconds() > stale_limit_hours * 3600:
        return [], None

    def fresh(t) -> bool:
        return t is not None and (newest - t).total_seconds() <= max_age_hours * 3600

    readings, ref = [], None
    for r in rows:
        m = r._mapping
        no2 = f(m["no2"]) if fresh(m["no2_at"]) else None
        pm10 = f(m["pm10"]) if fresh(m["pm10_at"]) else None
        if no2 is None and pm10 is None:
            continue
        readings.append(StationReading(m["station_id"], m["lon"], m["lat"], no2, pm10))
        for t in (m["no2_at"], m["pm10_at"]):
            if fresh(t) and (ref is None or t > ref):
                ref = t
    return readings, ref


def aq_station_exists(conn: Connection, station_id: str) -> bool:
    return conn.execute(text("SELECT 1 FROM aq_station WHERE station_id = :id"), {"id": station_id}).first() is not None


def aq_measurements(conn: Connection, station_id: str, pollutant: str | None, dt_from, dt_to) -> list[dict]:
    sql = """
        SELECT measured_at, pollutant::text AS pollutant, value_ugm3, validated
        FROM aq_measurement
        WHERE station_id = :id
          AND (CAST(:pol AS text) IS NULL OR pollutant::text = :pol)
          AND measured_at >= coalesce(CAST(:dfrom AS timestamptz), now() - interval '48 hours')
          AND measured_at <= coalesce(CAST(:dto AS timestamptz), now())
        ORDER BY measured_at, pollutant
    """
    rows = conn.execute(text(sql), {"id": station_id, "pol": pollutant, "dfrom": dt_from, "dto": dt_to})
    return [{**dict(r._mapping), "value_ugm3": f(r.value_ugm3)} for r in rows]


# ----------------------------------------------------------------- routes
def sample_route_points(conn: Connection, coords_2d: list[list[float]], length_m: float, step_m: float) -> list[tuple[float, float]]:
    """Points every `step_m` along the line, using PostGIS ST_LineInterpolatePoints."""
    frac = min(1.0, step_m / max(length_m, 1.0))
    geojson = json.dumps({"type": "LineString", "coordinates": coords_2d})
    sql = """
        WITH l AS (SELECT ST_SetSRID(ST_GeomFromGeoJSON(CAST(:g AS text)), 4326) AS g)
        SELECT ST_X(d.geom) AS lon, ST_Y(d.geom) AS lat
        FROM l, LATERAL ST_DumpPoints(ST_LineInterpolatePoints(l.g, :frac, true)) AS d
    """
    pts = [(r.lon, r.lat) for r in conn.execute(text(sql), {"g": geojson, "frac": frac})]
    return [(coords_2d[0][0], coords_2d[0][1])] + pts


def insert_plan(conn: Connection, *, origin, destination, mode, priority, routing_source, aq_ref, ttl_hours) -> dict:
    row = conn.execute(text("""
        INSERT INTO route_plan (origin, origin_label, destination, destination_label, mode, priority,
                                routing_source, aq_reference_hour, expires_at)
        VALUES (ST_SetSRID(ST_MakePoint(:olon, :olat), 4326), :olabel,
                ST_SetSRID(ST_MakePoint(:dlon, :dlat), 4326), :dlabel,
                CAST(:mode AS travel_mode), CAST(:priority AS route_priority),
                :src, :aqref, now() + make_interval(hours => CAST(:ttl AS int)))
        RETURNING plan_id, expires_at
    """), {
        "olon": origin.lon, "olat": origin.lat, "olabel": origin.label,
        "dlon": destination.lon, "dlat": destination.lat, "dlabel": destination.label,
        "mode": mode, "priority": priority, "src": routing_source, "aqref": aq_ref, "ttl": ttl_hours,
    }).one()
    return dict(row._mapping)


def insert_alternatives(conn: Connection, plan_id: UUID, alts: list[dict]) -> None:
    conn.execute(text("""
        INSERT INTO route_alternative (plan_id, alt_index, geom, distance_m, duration_s, ascent_m, descent_m,
                                       no2_avg_ugm3, pm10_avg_ugm3, exposure_index, co2_saved_g, score, recommended)
        VALUES (:plan_id, :alt_index, ST_SetSRID(ST_GeomFromGeoJSON(CAST(:geom AS text)), 4326), :distance_m, :duration_s,
                :ascent_m, :descent_m, :no2, :pm10, :idx, :co2, :score, :recommended)
    """), [{**a, "plan_id": plan_id} for a in alts])


_PLAN_SQL = """
    SELECT p.plan_id, p.mode::text AS mode, p.priority::text AS priority, p.routing_source,
           p.aq_reference_hour, p.expires_at,
           ST_X(p.origin) AS olon, ST_Y(p.origin) AS olat, p.origin_label,
           ST_X(p.destination) AS dlon, ST_Y(p.destination) AS dlat, p.destination_label
    FROM route_plan p
    WHERE p.plan_id = :id AND p.expires_at > now()
"""

_ALT_SQL = """
    SELECT alt_index, ST_AsGeoJSON(geom) AS geojson, distance_m, duration_s, ascent_m, descent_m,
           no2_avg_ugm3, pm10_avg_ugm3, exposure_index, co2_saved_g, score, recommended
    FROM route_alternative
    WHERE plan_id = :id {extra}
    ORDER BY alt_index
"""


def _alt_dict(r) -> dict:
    m = r._mapping
    return {
        "alt_index": m["alt_index"],
        "geometry": json.loads(m["geojson"]),
        "distance_m": m["distance_m"],
        "duration_s": m["duration_s"],
        "ascent_m": m["ascent_m"],
        "descent_m": m["descent_m"],
        "exposure": {
            "no2_avg_ugm3": f(m["no2_avg_ugm3"]),
            "pm10_avg_ugm3": f(m["pm10_avg_ugm3"]),
            "index": f(m["exposure_index"]),
        },
        "co2_saved_g": m["co2_saved_g"],
        "score": f(m["score"]),
        "recommended": m["recommended"],
    }


def _plan_dict(r) -> dict:
    m = r._mapping
    return {
        "plan_id": m["plan_id"],
        "origin": {"lat": m["olat"], "lon": m["olon"], "label": m["origin_label"]},
        "destination": {"lat": m["dlat"], "lon": m["dlon"], "label": m["destination_label"]},
        "mode": m["mode"],
        "priority": m["priority"],
        "routing_source": m["routing_source"],
        "aq_reference_hour": m["aq_reference_hour"],
        "expires_at": m["expires_at"],
    }


def get_plan(conn: Connection, plan_id: UUID) -> dict | None:
    row = conn.execute(text(_PLAN_SQL), {"id": plan_id}).first()
    if row is None:
        return None
    plan = _plan_dict(row)
    plan["alternatives"] = [_alt_dict(r) for r in conn.execute(text(_ALT_SQL.format(extra="")), {"id": plan_id})]
    return plan


def get_alternative(conn: Connection, plan_id: UUID, alt_index: int) -> dict | None:
    row = conn.execute(text(_PLAN_SQL), {"id": plan_id}).first()
    if row is None:
        return None
    alt = conn.execute(text(_ALT_SQL.format(extra="AND alt_index = :idx")), {"id": plan_id, "idx": alt_index}).first()
    if alt is None:
        return None
    plan = _plan_dict(row)
    return {**_alt_dict(alt), "plan_id": plan["plan_id"], "mode": plan["mode"],
            "origin": plan["origin"], "destination": plan["destination"]}


# -------------------------------------------------------- points of interest
_POI_COLS = """p.poi_id, p.name, p.description, p.category, p.image_url, p.wikipedia_url, p.source,
               p.names, p.descriptions, p.wikipedia_urls,
               ST_X(p.geom) AS lon, ST_Y(p.geom) AS lat"""


def pois(conn: Connection, bbox=None, category: str | None = None) -> list[dict]:
    clause, params = _bbox_clause(bbox, "p")
    sql = f"""
        SELECT {_POI_COLS} FROM poi p
        WHERE (CAST(:cat AS text) IS NULL OR p.category = :cat) {clause}
        ORDER BY p.name
    """
    return [dict(r._mapping) for r in conn.execute(text(sql), {"cat": category, **params})]


def poi(conn: Connection, poi_id: str) -> dict | None:
    row = conn.execute(text(f"SELECT {_POI_COLS} FROM poi p WHERE p.poi_id = :id"), {"id": poi_id}).first()
    return dict(row._mapping) if row else None


def pois_along_route(conn: Connection, plan_id: UUID, alt_index: int, radius_m: float, limit: int) -> list[dict] | None:
    """POIs within radius_m of the alternative's line, ordered by position along the route.
    Returns None if the plan/alternative does not exist or expired."""
    exists = conn.execute(text("""
        SELECT 1 FROM route_alternative a JOIN route_plan pl USING (plan_id)
        WHERE a.plan_id = :id AND a.alt_index = :idx AND pl.expires_at > now()
    """), {"id": plan_id, "idx": alt_index}).first()
    if exists is None:
        return None
    sql = f"""
        SELECT {_POI_COLS},
               round(ST_Distance(p.geom::geography, a.geom::geography)) AS distance_m,
               ST_LineLocatePoint(a.geom, p.geom) AS position
        FROM route_alternative a
        JOIN poi p ON ST_DWithin(p.geom::geography, a.geom::geography, :radius)
        WHERE a.plan_id = :id AND a.alt_index = :idx
        ORDER BY position
        LIMIT :lim
    """
    rows = conn.execute(text(sql), {"id": plan_id, "idx": alt_index, "radius": radius_m, "lim": limit})
    return [{**dict(r._mapping), "distance_m": int(r.distance_m), "position": round(float(r.position), 3)} for r in rows]


# --------------------------------------------------------------- health
def last_success(conn: Connection, source: str) -> tuple[datetime | None, str | None]:
    ok = conn.execute(text("""
        SELECT max(finished_at) FROM ingestion_run
        WHERE source = :s AND status IN ('ok', 'fallback')
    """), {"s": source}).scalar()
    last = conn.execute(text("""
        SELECT status FROM ingestion_run WHERE source = :s AND status <> 'running'
        ORDER BY started_at DESC LIMIT 1
    """), {"s": source}).scalar()
    return ok, last
