"""Route planning use case: routes → exposure → CO2 → score → persist."""
import logging

from ..config import get_settings
from ..db import transaction
from ..errors import AppError
from ..geo import haversine_m, in_area, polyline_length_m, to_2d
from .. import repo
from ..schemas import RoutePlan, RoutePlanRequest
from . import ors_client, osrm_client
from .exposure import route_exposure
from .fallback import fallback_routes
from .models import RawRoute
from .scoring import Candidate, co2_saved_g, score_alternatives

log = logging.getLogger("routing.planner")

MIN_DISTANCE_M = 50.0


def _get_routes(req: RoutePlanRequest) -> tuple[list[RawRoute], str]:
    s = get_settings()
    o = (req.origin.lon, req.origin.lat)
    d = (req.destination.lon, req.destination.lat)
    # 1) OpenRouteService (API key): street network + elevation
    if s.ors_api_key:
        try:
            return ors_client.directions(req.mode, o, d), "ors"
        except ors_client.OrsError as exc:
            if not s.ors_fallback_on_error:
                raise AppError(502, "ROUTING_UPSTREAM_ERROR", str(exc)) from exc
            log.warning("ORS failed, trying OSRM: %s", exc)
    # 2) OSRM (keyless): street network, no elevation
    if s.osrm_enabled:
        try:
            return osrm_client.directions(req.mode, o, d), "osrm"
        except osrm_client.OsrmError as exc:
            log.warning("OSRM failed, using geometric fallback: %s", exc)
    # 3) Geometric approximation (offline)
    return fallback_routes(*o, *d, req.mode), "fallback"


def plan_route(req: RoutePlanRequest) -> RoutePlan:
    s = get_settings()
    for label, p in (("origin", req.origin), ("destination", req.destination)):
        if not in_area(p.lon, p.lat, s.service_area):
            raise AppError(422, "ROUTE_OUT_OF_AREA", f"The {label} is outside the Bilbao service area")
    if haversine_m(req.origin.lon, req.origin.lat, req.destination.lon, req.destination.lat) < MIN_DISTANCE_M:
        raise AppError(422, "ROUTE_TOO_SHORT", "Origin and destination are less than 50 m apart")

    raw_routes, source = _get_routes(req)
    if not raw_routes:
        raise AppError(502, "ROUTING_NO_RESULT", "No route could be computed")

    with transaction() as conn:
        stations, aq_ref = repo.aq_readings_for_scoring(conn, s.aq_max_age_hours)

        enriched = []
        for r in raw_routes:
            coords_2d = to_2d(r.coords)
            samples = repo.sample_route_points(conn, coords_2d, polyline_length_m(coords_2d), s.sample_step_m)
            exp = route_exposure(samples, stations, s.who_no2_ugm3, s.who_pm10_ugm3)
            enriched.append((r, coords_2d, exp))

        scores, best = score_alternatives(
            [Candidate(r.duration_s, exp.index, r.ascent_m) for r, _, exp in enriched], req.priority
        )

        plan_row = repo.insert_plan(
            conn,
            origin=req.origin,
            destination=req.destination,
            mode=req.mode,
            priority=req.priority,
            routing_source=source,
            aq_ref=aq_ref,
            ttl_hours=s.plan_ttl_hours,
        )

        alternatives = []
        db_rows = []
        for i, ((r, coords_2d, exp), score) in enumerate(zip(enriched, scores)):
            co2 = co2_saved_g(r.distance_m, req.mode, s.car_ef_g_per_km, s.ebike_ef_g_per_km)
            geometry = {"type": "LineString", "coordinates": r.coords}  # keep elevation in the response
            alternatives.append({
                "alt_index": i,
                "geometry": geometry,
                "distance_m": round(r.distance_m),
                "duration_s": round(r.duration_s),
                "ascent_m": round(r.ascent_m),
                "descent_m": round(r.descent_m),
                "exposure": {"no2_avg_ugm3": exp.no2_avg, "pm10_avg_ugm3": exp.pm10_avg, "index": exp.index},
                "co2_saved_g": co2,
                "score": score,
                "recommended": i == best,
            })
            db_rows.append({
                "alt_index": i,
                "geom": _json_line(coords_2d),
                "distance_m": round(r.distance_m),
                "duration_s": round(r.duration_s),
                "ascent_m": round(r.ascent_m),
                "descent_m": round(r.descent_m),
                "no2": exp.no2_avg,
                "pm10": exp.pm10_avg,
                "idx": exp.index,
                "co2": co2,
                "score": score,
                "recommended": i == best,
            })
        repo.insert_alternatives(conn, plan_row["plan_id"], db_rows)

    return RoutePlan.model_validate({
        "plan_id": plan_row["plan_id"],
        "origin": req.origin.model_dump(),
        "destination": req.destination.model_dump(),
        "mode": req.mode,
        "priority": req.priority,
        "routing_source": source,
        "aq_reference_hour": aq_ref,
        "expires_at": plan_row["expires_at"],
        "alternatives": alternatives,
    })


def _json_line(coords_2d: list[list[float]]) -> str:
    import json

    return json.dumps({"type": "LineString", "coordinates": coords_2d})
