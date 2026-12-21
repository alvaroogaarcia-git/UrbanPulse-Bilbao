"""Linked Data: our stations, observations and points of interest as RDF (JSON-LD or Turtle).

Content negotiation: `Accept: text/turtle` or `application/ld+json` (default), or `?format=ttl|jsonld`.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Header, Query
from fastapi.responses import Response

from .. import linkeddata as ld
from .. import repo
from ..config import get_settings
from ..db import connect
from ..errors import AppError

router = APIRouter(prefix="/ld", tags=["Linked Data"])

FORMAT = Query(default=None, pattern="^(ttl|turtle|jsonld|json-ld|json)$",
               description="Overrides the Accept header: ttl (Turtle) or jsonld (JSON-LD)")


def _space() -> ld.Space:
    return ld.Space(get_settings().public_base_url)


def _respond(triples: list[ld.Triple], sp: ld.Space, accept: str | None, fmt: str | None, filename: str) -> Response:
    mime = ld.negotiate(accept, fmt)
    ext = "ttl" if mime == ld.TURTLE else "jsonld"
    return Response(
        content=ld.render(triples, sp.prefixes(), mime),
        media_type=f"{mime}; charset=utf-8",
        headers={
            "Vary": "Accept",
            "Content-Disposition": f'inline; filename="{filename}.{ext}"',
            "Link": f'<{sp.dataset().value}>; rel="describedby"',
        },
    )


@router.get("/dataset", summary="Whole dataset (VoID description + every resource)")
def dataset(accept: str | None = Header(default=None), format: str | None = FORMAT):
    sp = _space()
    with connect() as conn:
        bikes = repo.bike_stations(conn)
        aq = repo.aq_latest(conn)
        pois = repo.pois(conn)
    body: list[ld.Triple] = []
    for r in bikes:
        body += ld.bike_station_triples(sp, r)
    for r in aq:
        body += ld.aq_station_triples(sp, r)
    for r in pois:
        body += ld.poi_triples(sp, r)
    examples = [sp.bike_station(b["station_id"]) for b in bikes[:1]] + \
               [sp.aq_station(a["station_id"]) for a in aq[:1]] + [sp.poi(p["poi_id"]) for p in pois[:1]]
    head = ld.dataset_triples(sp, 0, datetime.now(timezone.utc), examples)
    n = len(set(body)) + len(head)
    triples = ld.dataset_triples(sp, n, datetime.now(timezone.utc), examples) + body
    return _respond(triples, sp, accept, format, "urbanpulse-bilbao-dataset")


@router.get("/vocab", summary="UrbanPulse vocabulary (our own classes and properties)")
def vocab(accept: str | None = Header(default=None), format: str | None = FORMAT):
    sp = _space()
    return _respond(ld.vocabulary_triples(sp), sp, accept, format, "urbanpulse-vocab")


@router.get("/bike-stations/{station_id}", summary="A Bilbaobizi station as Linked Data")
def bike_station(station_id: str, accept: str | None = Header(default=None), format: str | None = FORMAT):
    sp = _space()
    with connect() as conn:
        row = next((r for r in repo.bike_stations(conn) if str(r["station_id"]) == station_id), None)
    if row is None:
        raise AppError(404, "STATION_NOT_FOUND", f"Bike station '{station_id}' not found")
    return _respond(ld.bike_station_triples(sp, row), sp, accept, format, f"bike-station-{station_id}")


@router.get("/air-quality-stations/{station_id}", summary="An air-quality station and its latest observations")
def aq_station(station_id: str, accept: str | None = Header(default=None), format: str | None = FORMAT):
    sp = _space()
    with connect() as conn:
        row = next((r for r in repo.aq_latest(conn) if str(r["station_id"]) == station_id), None)
    if row is None:
        raise AppError(404, "STATION_NOT_FOUND", f"Air-quality station '{station_id}' not found")
    return _respond(ld.aq_station_triples(sp, row), sp, accept, format, f"air-quality-station-{station_id}")


@router.get("/pois/{poi_id}", summary="A point of interest, linked to Wikidata with owl:sameAs")
def poi(poi_id: str, accept: str | None = Header(default=None), format: str | None = FORMAT):
    sp = _space()
    with connect() as conn:
        row = repo.poi(conn, poi_id)
    if row is None:
        raise AppError(404, "POI_NOT_FOUND", f"Point of interest '{poi_id}' not found")
    return _respond(ld.poi_triples(sp, row), sp, accept, format, f"poi-{poi_id.replace(':', '-')}")
