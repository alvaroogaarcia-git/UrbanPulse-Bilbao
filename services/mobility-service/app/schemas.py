"""Pydantic models — mirror api/mobility-service.openapi.yaml (camelCase JSON)."""
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

TravelMode = Literal["walking", "cycling", "ebike"]
Priority = Literal["fastest", "cleanest", "balanced"]
Pollutant = Literal["NO2", "PM10", "PM2_5", "O3"]
AqLevel = Literal["good", "fair", "moderate", "poor", "very_poor", "unknown"]


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


# ---------------------------------------------------------------- GeoJSON
class PointGeometry(CamelModel):
    type: Literal["Point"] = "Point"
    coordinates: list[float]


class LineStringGeometry(CamelModel):
    type: Literal["LineString"] = "LineString"
    coordinates: list[list[float]]


class LatLon(CamelModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    label: str | None = Field(default=None, max_length=200)


# ---------------------------------------------------------------- Bikes
class BikeStationProperties(CamelModel):
    station_id: str
    name: str
    capacity: int | None = None
    bikes_available: int | None = None
    ebikes_available: int | None = None
    docks_available: int | None = None
    is_renting: bool | None = None
    reported_at: datetime | None = None
    source: str


class BikeStationFeature(CamelModel):
    type: Literal["Feature"] = "Feature"
    geometry: PointGeometry
    properties: BikeStationProperties


class BikeStationCollection(CamelModel):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    data_updated_at: datetime | None = None
    features: list[BikeStationFeature]


class BikeSummary(CamelModel):
    stations_online: int
    bikes_available: int
    ebikes_available: int
    data_updated_at: datetime | None = None


# ---------------------------------------------------------- Air quality
class AqStationProperties(CamelModel):
    station_id: str
    name: str
    municipality: str | None = None
    station_type: str | None = None
    measured_at: datetime | None = None
    no2: float | None = None
    pm10: float | None = None
    level: AqLevel
    source: str


class AqStationFeature(CamelModel):
    type: Literal["Feature"] = "Feature"
    geometry: PointGeometry
    properties: AqStationProperties


class AqStationCollection(CamelModel):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    data_updated_at: datetime | None = None
    features: list[AqStationFeature]


class AqMeasurement(CamelModel):
    measured_at: datetime
    pollutant: Pollutant
    value_ugm3: float
    validated: bool


class WorstStation(CamelModel):
    station_id: str
    name: str
    level: AqLevel


class AqSummary(CamelModel):
    reference_hour: datetime | None = None
    avg_no2: float | None = None
    avg_pm10: float | None = None
    worst_station: WorstStation | None = None
    source: str | None = None


class AqGridCell(CamelModel):
    lat: float
    lon: float
    value: float
    level: AqLevel


class AqGrid(CamelModel):
    pollutant: Literal["NO2", "PM10"]
    reference_hour: datetime | None = None
    cell_size_m: int
    lat_step: float
    lon_step: float
    stations_used: int
    method: str = "IDW (power 2) from stations with data <= 3 h old; cells > 3 km from any station omitted"
    cells: list[AqGridCell]


class AqZoneProperties(CamelModel):
    station_id: str
    name: str
    pollutant: Literal["NO2", "PM10"]
    value: float | None = Field(description="Latest hourly value (µg/m³)")
    level: AqLevel
    measured_at: datetime | None = None
    area_km2: float
    source: str | None = None


class AqZoneFeature(CamelModel):
    type: Literal["Feature"] = "Feature"
    geometry: dict = Field(description="GeoJSON Polygon (WGS84)")
    properties: AqZoneProperties


class AqZoneCollection(CamelModel):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    pollutant: Literal["NO2", "PM10"]
    reference_hour: datetime | None = None
    max_radius_m: int
    features: list[AqZoneFeature]


# --------------------------------------------------------------- POIs
PoiCategory = Literal["museum", "monument", "culture", "religious", "bridge", "park", "square", "sport", "attraction"]


class PoiProperties(CamelModel):
    poi_id: str
    name: str
    description: str | None = None
    category: PoiCategory
    image_url: str | None = None
    wikipedia_url: str | None = None
    wikidata_url: str | None = None
    source: Literal["wikidata", "demo"]


class PoiFeature(CamelModel):
    type: Literal["Feature"] = "Feature"
    geometry: PointGeometry
    properties: PoiProperties


class PoiCollection(CamelModel):
    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[PoiFeature]


class RoutePoi(PoiProperties):
    lat: float
    lon: float
    distance_m: int
    position: float = Field(description="0 = start of the route, 1 = end")


class PoiSearchHit(PoiProperties):
    lat: float
    lon: float
    score: float | None = Field(default=None, description="Cosine similarity 0..1 (semantic mode only)")


class PoiSearchResult(CamelModel):
    query: str
    mode: Literal["semantic", "text"] = Field(description="semantic = embeddings; text = fallback text match")
    model: str | None = None
    results: list[PoiSearchHit]


# ---------------------------------------------------------------- Routes
class RoutePlanRequest(CamelModel):
    origin: LatLon
    destination: LatLon
    mode: TravelMode
    priority: Priority = "balanced"


class Exposure(CamelModel):
    no2_avg_ugm3: float | None = None
    pm10_avg_ugm3: float | None = None
    index: float | None = None


class RouteAlternative(CamelModel):
    alt_index: int
    geometry: LineStringGeometry
    distance_m: int
    duration_s: int
    ascent_m: int
    descent_m: int
    exposure: Exposure
    co2_saved_g: int
    score: float
    recommended: bool


class RoutePlan(CamelModel):
    plan_id: UUID
    origin: LatLon
    destination: LatLon
    mode: TravelMode
    priority: Priority
    routing_source: Literal["ors", "osrm", "fallback"]
    aq_reference_hour: datetime | None = None
    expires_at: datetime
    alternatives: list[RouteAlternative]


class AlternativeSnapshot(RouteAlternative):
    plan_id: UUID
    mode: TravelMode
    origin: LatLon
    destination: LatLon


class Place(CamelModel):
    label: str
    lat: float
    lon: float


# -------------------------------------------------------------- Assistant
class ChatMessage(CamelModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=2000)


class ChatContext(CamelModel):
    position: LatLon | None = None
    mode: TravelMode | None = None


class ChatRequest(CamelModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=20)
    context: ChatContext | None = None


class ChatResponse(CamelModel):
    reply: str
    tool_calls: list[str] = []
    route_plan: RoutePlan | None = None


# ---------------------------------------------------------------- Health
class Health(CamelModel):
    status: Literal["ok", "degraded"]
    db: Literal["up", "down"]
    gbfs_last_success: datetime | None = None
    aq_last_success: datetime | None = None
    aq_last_status: str | None = None
    wikidata_last_success: datetime | None = None
    routing: Literal["ors", "osrm", "fallback"]
    assistant_enabled: bool
    semantic_search: Literal["ready", "loading", "text-only", "disabled"] | None = None
    live_listeners: int | None = Field(default=None, description="Open Server-Sent Events connections")
