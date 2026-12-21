"""Read-only GraphQL API over the same data as the REST endpoints (Strawberry).

One request can ask for exactly the fields it needs across stations, measurements and
points of interest, e.g.

    { airQualityStations { name level no2 measurements(hours: 6) { measuredAt value } }
      searchPointsOfInterest(query: "arte junto a la ría", limit: 3) { mode results { name score } } }

GraphiQL (interactive explorer) is served on GET /graphql (through the gateway: /api/graphql).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import strawberry
from strawberry.fastapi import GraphQLRouter

from . import linkeddata as ld
from . import repo, semantic
from .config import get_settings
from .db import connect
from .ingestion.parsers import pick_lang
from .routing.exposure import eaqi_level


def _space() -> ld.Space:
    return ld.Space(get_settings().public_base_url)


@strawberry.type(description="Hourly measurement of one pollutant (µg/m³)")
class Measurement:
    measured_at: datetime
    pollutant: str
    value: float | None
    validated: bool | None


@strawberry.type(description="Bilbaobizi bike-sharing station with its latest status")
class BikeStation:
    id: strawberry.ID
    name: str
    lat: float
    lon: float
    capacity: int | None
    bikes_available: int | None
    ebikes_available: int | None
    docks_available: int | None
    reported_at: datetime | None
    linked_data: str = strawberry.field(description="IRI of this station as Linked Data")
    distance_m: float | None = None


@strawberry.type(description="Air-quality station (Open Data Euskadi) with its latest values")
class AirQualityStation:
    id: strawberry.ID
    name: str
    municipality: str | None
    lat: float
    lon: float
    no2: float | None
    pm10: float | None
    level: str = strawberry.field(description="European AQ index level: good … very_poor, or unknown")
    measured_at: datetime | None
    linked_data: str

    @strawberry.field(description="Hourly history of this station (default: last 24 h)")
    def measurements(self, pollutant: str | None = None, hours: int = 24) -> list[Measurement]:
        hours = max(1, min(hours, 720))
        since = datetime.now(timezone.utc) - timedelta(hours=hours)
        with connect() as conn:
            rows = repo.aq_measurements(conn, str(self.id), pollutant, since, None)
        return [Measurement(measured_at=r["measured_at"], pollutant=r["pollutant"], value=r["value_ugm3"],
                            validated=r.get("validated")) for r in rows]


@strawberry.type(description="Point of interest from Wikidata")
class PointOfInterest:
    id: strawberry.ID
    name: str
    description: str | None
    category: str
    lat: float
    lon: float
    image_url: str | None
    wikipedia_url: str | None
    wikidata_url: str | None
    linked_data: str
    score: float | None = strawberry.field(default=None, description="Similarity 0..1 (semantic search only)")


@strawberry.type
class PoiSearch:
    mode: str = strawberry.field(description="semantic (embeddings) or text (fallback)")
    results: list[PointOfInterest]


def _bike(r: dict) -> BikeStation:
    return BikeStation(
        id=strawberry.ID(str(r["station_id"])), name=r["name"], lat=r["lat"], lon=r["lon"],
        capacity=r.get("capacity"), bikes_available=r.get("bikes_available"),
        ebikes_available=r.get("ebikes_available"), docks_available=r.get("docks_available"),
        reported_at=r.get("reported_at"), linked_data=_space().bike_station(r["station_id"]).value,
        distance_m=float(r["distance_m"]) if r.get("distance_m") is not None else None,
    )


def _aq(r: dict) -> AirQualityStation:
    return AirQualityStation(
        id=strawberry.ID(str(r["station_id"])), name=r["name"], municipality=r.get("municipality"),
        lat=r["lat"], lon=r["lon"], no2=r["no2"], pm10=r["pm10"], level=eaqi_level(r["no2"], r["pm10"]),
        measured_at=r["measured_at"], linked_data=_space().aq_station(r["station_id"]).value,
    )


def _poi(r: dict, lang: str) -> PointOfInterest:
    pid = r["poi_id"]
    return PointOfInterest(
        id=strawberry.ID(pid), name=pick_lang(r.get("names"), lang, r["name"]),
        description=pick_lang(r.get("descriptions"), lang, r["description"]), category=r["category"],
        lat=r["lat"], lon=r["lon"], image_url=r["image_url"],
        wikipedia_url=pick_lang(r.get("wikipedia_urls"), lang, r["wikipedia_url"]),
        wikidata_url=f"https://www.wikidata.org/wiki/{pid}" if pid.startswith("Q") else None,
        linked_data=_space().poi(pid).value, score=r.get("score"),
    )


def _lang(lang: str) -> str:
    return lang if lang in ("es", "eu", "en") else "es"


@strawberry.type
class Query:
    @strawberry.field(description="Bilbaobizi stations, optionally only those with at least `minBikes` bikes")
    def bike_stations(self, min_bikes: int | None = None) -> list[BikeStation]:
        with connect() as conn:
            return [_bike(r) for r in repo.bike_stations(conn, None, min_bikes)]

    @strawberry.field(description="Nearest Bilbaobizi stations to a point")
    def nearest_bike_stations(self, lat: float, lon: float, limit: int = 3) -> list[BikeStation]:
        with connect() as conn:
            return [_bike(r) for r in repo.nearest_bike_stations(conn, lon, lat, max(1, min(limit, 20)))]

    @strawberry.field(description="Air-quality stations with their latest NO2 / PM10 values")
    def air_quality_stations(self) -> list[AirQualityStation]:
        with connect() as conn:
            return [_aq(r) for r in repo.aq_latest(conn)]

    @strawberry.field
    def air_quality_station(self, id: strawberry.ID) -> AirQualityStation | None:
        with connect() as conn:
            row = next((r for r in repo.aq_latest(conn) if str(r["station_id"]) == str(id)), None)
        return _aq(row) if row else None

    @strawberry.field(description="Points of interest from Wikidata, names in es | eu | en")
    def points_of_interest(self, category: str | None = None, lang: str = "es", limit: int | None = None) -> list[PointOfInterest]:
        with connect() as conn:
            rows = repo.pois(conn, None, category)
        rows = rows[:limit] if limit else rows
        return [_poi(r, _lang(lang)) for r in rows]

    @strawberry.field(description="Semantic search of points of interest (same as GET /pois/search)")
    def search_points_of_interest(self, query: str, lang: str = "es", limit: int = 8) -> PoiSearch:
        with connect() as conn:
            rows, mode = semantic.search(conn, query[:200], max(1, min(limit, 30)))
        return PoiSearch(mode=mode, results=[_poi(r, _lang(lang)) for r in rows])


schema = strawberry.Schema(query=Query)
graphql_router = GraphQLRouter(schema)
