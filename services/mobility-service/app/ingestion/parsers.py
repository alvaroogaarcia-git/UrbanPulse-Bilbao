"""Pure parsers for the external feeds.

* GBFS: supports v3.0 (Bilbaobizi) and is tolerant to v2.x documents.
* Open Data Euskadi air quality: the adapter is deliberately defensive — it
  accepts several JSON shapes (list or wrapped list; wide rows with one column
  per pollutant, long rows with pollutant/value, or nested measurement lists)
  and Spanish/English/Basque field names. Anything it cannot understand is
  skipped; if nothing usable remains, the caller falls back to mock data.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import quote
from zoneinfo import ZoneInfo

LOCAL_TZ = ZoneInfo("Europe/Madrid")


# ---------------------------------------------------------------- GBFS ----
@dataclass(frozen=True)
class BikeStationInfo:
    station_id: str
    name: str
    lon: float
    lat: float
    capacity: int | None


@dataclass(frozen=True)
class BikeStatus:
    station_id: str
    reported_at: datetime
    bikes_available: int
    ebikes_available: int
    docks_available: int
    is_renting: bool


def gbfs_feed_urls(discovery: dict) -> dict[str, str]:
    """Map feed name → URL from gbfs.json (v3: data.feeds, v2: data.<lang>.feeds)."""
    data = discovery.get("data") or {}
    feeds = data.get("feeds")
    if feeds is None:
        # v2.x: pick 'es' or 'en' or the first language
        lang_block = data.get("es") or data.get("en") or next(iter(data.values()), {})
        feeds = (lang_block or {}).get("feeds", [])
    return {f["name"]: f["url"] for f in feeds if "name" in f and "url" in f}


def gbfs_text(value) -> str:
    """GBFS v3 localized strings are [{text, language}]; v2 are plain strings."""
    if isinstance(value, list):
        for lang in ("es", "eu", "en"):
            for item in value:
                if isinstance(item, dict) and item.get("language", "").startswith(lang):
                    return str(item.get("text", ""))
        first = value[0] if value else {}
        return str(first.get("text", "")) if isinstance(first, dict) else str(first)
    return "" if value is None else str(value)


def gbfs_time(value, default: datetime) -> datetime:
    """v3: RFC3339 string; v2: POSIX seconds."""
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc)
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return default


def parse_station_information(doc: dict) -> list[BikeStationInfo]:
    out = []
    for s in (doc.get("data") or {}).get("stations", []):
        try:
            out.append(
                BikeStationInfo(
                    station_id=str(s["station_id"]),
                    name=gbfs_text(s.get("name")) or str(s["station_id"]),
                    lon=float(s["lon"]),
                    lat=float(s["lat"]),
                    capacity=int(s["capacity"]) if s.get("capacity") is not None else None,
                )
            )
        except (KeyError, TypeError, ValueError):
            continue
    return out


def parse_vehicle_types(doc: dict) -> set[str]:
    """IDs of vehicle types with electric propulsion."""
    types = (doc.get("data") or {}).get("vehicle_types", [])
    return {
        str(t["vehicle_type_id"])
        for t in types
        if "vehicle_type_id" in t and str(t.get("propulsion_type", "")).startswith("electric")
    }


def parse_station_status(doc: dict, electric_type_ids: set[str], now: datetime | None = None) -> list[BikeStatus]:
    now = now or datetime.now(timezone.utc)
    feed_time = gbfs_time(doc.get("last_updated"), now)
    out = []
    for s in (doc.get("data") or {}).get("stations", []):
        try:
            bikes = s.get("num_vehicles_available", s.get("num_bikes_available"))
            if bikes is None:
                continue
            ebikes = 0
            vta = s.get("vehicle_types_available")
            if isinstance(vta, list) and electric_type_ids:
                ebikes = sum(int(v.get("count", 0)) for v in vta if str(v.get("vehicle_type_id")) in electric_type_ids)
            elif s.get("num_ebikes_available") is not None:
                ebikes = int(s["num_ebikes_available"])
            # Some feeds count every vehicle docked per type (incl. disabled/reserved) in
            # vehicle_types_available: never report more e-bikes than available vehicles.
            ebikes = max(0, min(ebikes, int(bikes)))
            out.append(
                BikeStatus(
                    station_id=str(s["station_id"]),
                    reported_at=gbfs_time(s.get("last_reported"), feed_time),
                    bikes_available=int(bikes),
                    ebikes_available=ebikes,
                    docks_available=int(s.get("num_docks_available") or 0),
                    is_renting=bool(s.get("is_renting", True)),
                )
            )
        except (KeyError, TypeError, ValueError):
            continue
    return out


# ------------------------------------------------- Open Data Euskadi AQ ----
@dataclass(frozen=True)
class AqStationInfo:
    station_id: str
    name: str
    municipality: str | None
    lon: float
    lat: float
    station_type: str | None


@dataclass(frozen=True)
class AqReading:
    measured_at: datetime
    pollutant: str   # NO2 | PM10 | PM2_5 | O3
    value: float


def _norm_key(key: str) -> str:
    key = unicodedata.normalize("NFKD", str(key)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", key.lower())


def _pick(item: dict, *candidates: str):
    index = {_norm_key(k): v for k, v in item.items()}
    for c in candidates:
        v = index.get(_norm_key(c))
        if v not in (None, ""):
            return v
    return None


def _to_float(value) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).strip().replace(",", "."))
    except ValueError:
        return None


def _unwrap_list(doc) -> list:
    if isinstance(doc, list):
        return doc
    if isinstance(doc, dict):
        for key in ("features", "stations", "estaciones", "items", "data", "results", "measurements", "mediciones", "values"):
            v = doc.get(key)
            if isinstance(v, list):
                return v
            if isinstance(v, dict):
                inner = _unwrap_list(v)
                if inner:
                    return inner
    return []


def parse_aq_stations(doc) -> list[AqStationInfo]:
    out = []
    for item in _unwrap_list(doc):
        if not isinstance(item, dict):
            continue
        # api.euskadi.eus/air-quality/stations: GeoJSON Feature {geometry, properties{id, name, location{municipality}}}
        if isinstance(item.get("properties"), dict):
            item = {**item["properties"], "geometry": item.get("geometry")}
        if isinstance(item.get("location"), dict):
            item = {**item, "municipality": item["location"].get("municipality")}
        lat = _to_float(_pick(item, "latitude", "lat", "latitud", "coordenadalatitud"))
        lon = _to_float(_pick(item, "longitude", "lon", "lng", "longitud", "coordenadalongitud"))
        coords = _pick(item, "geometry", "coordinates", "coordenadas", "location")
        if (lat is None or lon is None) and coords is not None:
            if isinstance(coords, dict):
                if "coordinates" in coords and isinstance(coords["coordinates"], list):
                    lon, lat = _to_float(coords["coordinates"][0]), _to_float(coords["coordinates"][1])
                else:
                    lat = _to_float(_pick(coords, "latitude", "lat", "latitud"))
                    lon = _to_float(_pick(coords, "longitude", "lon", "lng", "longitud"))
            elif isinstance(coords, list) and len(coords) >= 2:
                lon, lat = _to_float(coords[0]), _to_float(coords[1])
        if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
            continue  # unknown or projected (UTM) coordinates
        name = _pick(item, "name", "nombre", "izena", "station", "estacion", "stationname")
        sid = _pick(item, "id", "stationid", "station_id", "codigo", "code", "kodea")
        if name is None and sid is None:
            continue
        out.append(
            AqStationInfo(
                station_id=str(sid if sid is not None else name).strip(),
                name=str(name if name is not None else sid).strip(),
                municipality=_opt_str(_pick(item, "municipality", "municipio", "town", "udalerria", "locality")),
                lon=lon,
                lat=lat,
                station_type=_opt_str(_pick(item, "type", "tipo", "stationtype", "tipoestacion", "mota")),
            )
        )
    return out


def _opt_str(v) -> str | None:
    return None if v is None else str(v).strip()


_POLLUTANT_PATTERNS = [
    (re.compile(r"^no2$"), "NO2"),
    (re.compile(r"^pm10$"), "PM10"),
    (re.compile(r"^pm25$"), "PM2_5"),
    (re.compile(r"^o3$"), "O3"),
]


def normalise_pollutant(name) -> str | None:
    if name is None:
        return None
    # "NO2 (µg/m3)" → "no2"; "PM2,5" → "pm25"; "O3 8h" → "o38h" (8-hour mean: not hourly O3)
    key = _norm_key(str(name).split("(")[0])
    for pattern, canonical in _POLLUTANT_PATTERNS:
        if pattern.search(key):
            return canonical
    return None


_DATE_FORMATS = (
    "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M",
    "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y",
)


def parse_local_datetime(value) -> datetime | None:
    """Parse common timestamp shapes; naive values are Europe/Madrid local time."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        ts = value / 1000 if value > 1e11 else value
        return datetime.fromtimestamp(ts, tz=timezone.utc)
    s = str(value).strip()
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        dt = None
        for fmt in _DATE_FORMATS:
            try:
                dt = datetime.strptime(s, fmt)
                break
            except ValueError:
                continue
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=LOCAL_TZ)


def _row_datetime(item: dict) -> datetime | None:
    dt = parse_local_datetime(_pick(item, "datetime", "date", "fecha", "data", "time", "timestamp", "measuredat", "datahora", "fechahora"))
    hour = _pick(item, "hour", "hora", "ordua")
    if dt is not None and hour is not None and dt.hour == 0 and dt.minute == 0:
        h = _to_float(str(hour).split(":")[0])
        if h is not None and 0 <= h <= 24:
            # Some Spanish datasets label the last hour of the day as "24:00"
            dt = dt + timedelta(days=1) if h == 24 else dt.replace(hour=int(h))
    return dt


def is_placeholder_hour(station_obj: dict) -> bool:
    """api.euskadi.eus returns the current, not yet published hour with every value at 0.0
    and without the quality labels ("airQualityStation" on the station, "airquality" on the
    pollutants). Such an hour is not a measurement and must be ignored."""
    if "airQualityStation" in station_obj:
        return False
    ms = station_obj.get("measurements")
    if not isinstance(ms, list) or not ms:
        return False
    values = [_to_float(m.get("value")) for m in ms if isinstance(m, dict)]
    return all(v in (None, 0.0) for v in values) and not any(isinstance(m, dict) and "airquality" in m for m in ms)


def aq_placeholder_hours(doc) -> list[datetime]:
    """Hours of the api.euskadi.eus document that are unpublished placeholders (see above)."""
    out: list[datetime] = []
    for item in _unwrap_list(doc):
        if isinstance(item, dict) and isinstance(item.get("station"), list):
            for st in item["station"]:
                if isinstance(st, dict) and is_placeholder_hour(st):
                    dt = _row_datetime({"date": item.get("date")})
                    if dt is not None:
                        out.append(dt)
    return out


def parse_aq_measurements(doc) -> list[AqReading]:
    readings: list[AqReading] = []
    for item in _unwrap_list(doc):
        if not isinstance(item, dict):
            continue
        # api.euskadi.eus hourly: [{date, station: [{id, name, measurements: [...]}]}]
        nested_stations = item.get("station") if isinstance(item.get("station"), list) else item.get("stations")
        if isinstance(nested_stations, list):
            for st in nested_stations:
                if isinstance(st, dict) and not is_placeholder_hour(st):
                    readings.extend(parse_aq_measurements([{"date": item.get("date"), **st}]))
            continue
        dt = _row_datetime(item)

        # Shape 1: nested list of {name, value}
        nested = _pick(item, "measurements", "mediciones", "values", "pollutants", "contaminantes")
        if isinstance(nested, list):
            for m in nested:
                if isinstance(m, dict):
                    pol = normalise_pollutant(_pick(m, "name", "pollutant", "contaminante", "code", "parameter"))
                    val = _to_float(_pick(m, "value", "valor", "concentration", "balioa"))
                    mdt = _row_datetime(m) or dt
                    if pol and val is not None and mdt is not None and val >= 0:
                        readings.append(AqReading(mdt, pol, val))
            continue

        if dt is None:
            continue

        # Shape 2: long row {pollutant, value}
        pol_name = _pick(item, "pollutant", "contaminante", "parameter", "name", "kutsatzailea")
        val = _to_float(_pick(item, "value", "valor", "concentration", "balioa"))
        pol = normalise_pollutant(pol_name)
        if pol and val is not None:
            if val >= 0:
                readings.append(AqReading(dt, pol, val))
            continue

        # Shape 3: wide row, one column per pollutant ("NO2 (µg/m3)": 31)
        for key, raw in item.items():
            pol = normalise_pollutant(key)
            v = _to_float(raw)
            if pol and v is not None and v >= 0:
                readings.append(AqReading(dt, pol, v))
    return readings


def build_measurements_url(base: str, path: str, station_id: str, now: datetime, lookback_h: int) -> str:
    start = now - timedelta(hours=lookback_h)
    replacements = {
        "{stationId}": quote(station_id, safe=""),
        "{from}": start.strftime("%Y-%m-%dT%H:%M"),
        "{to}": now.strftime("%Y-%m-%dT%H:%M"),
        "{fromDate}": start.strftime("%Y-%m-%d"),
        "{toDate}": now.strftime("%Y-%m-%d"),
    }
    for key, value in replacements.items():
        path = path.replace(key, value)
    return base.rstrip("/") + "/" + path.lstrip("/")


# ---------------------------------------------------- Wikidata (SPARQL) ----
@dataclass(frozen=True)
class PoiInfo:
    poi_id: str
    name: str
    description: str | None
    category: str
    lon: float
    lat: float
    image_url: str | None
    wikipedia_url: str | None
    # Multilingual data (es / eu / en) for the language selector and Linked Data
    names: dict[str, str] | None = None
    descriptions: dict[str, str] | None = None
    wikipedia_urls: dict[str, str] | None = None


# Wikidata classes (P31) we ingest → app category. Order = priority when an item has several.
WIKIDATA_TYPES: dict[str, str] = {
    "Q33506": "museum",       # museum
    "Q207694": "museum",      # art museum
    "Q1007870": "museum",     # art gallery
    "Q4989906": "monument",   # monument
    "Q24354": "culture",      # theatre building
    "Q1060829": "culture",    # concert hall
    "Q2977": "religious",     # cathedral
    "Q16970": "religious",    # church building
    "Q12280": "bridge",       # bridge
    "Q22698": "park",         # park
    "Q174782": "square",      # square
    "Q483110": "sport",       # stadium
    "Q570116": "attraction",  # tourist attraction
}
_CATEGORY_RANK = {c: i for i, c in enumerate(dict.fromkeys(WIKIDATA_TYPES.values()))}

_WKT_POINT = re.compile(r"Point\(\s*(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)\s*\)", re.I)


LANGS = ("es", "eu", "en")


def wikidata_sparql_query(city_qid: str, limit: int = 1500) -> str:
    """SPARQL: items located (transitively) in the city, with coordinates, a known type and
    labels / descriptions / Wikipedia articles in Spanish, Basque and English."""
    types = " ".join(f"wd:{q}" for q in WIKIDATA_TYPES)
    langs = "\n".join(
        f"  OPTIONAL {{ ?item rdfs:label ?label_{l} FILTER(LANG(?label_{l}) = \"{l}\") }}\n"
        f"  OPTIONAL {{ ?item schema:description ?desc_{l} FILTER(LANG(?desc_{l}) = \"{l}\") }}\n"
        f"  OPTIONAL {{ ?article_{l} schema:about ?item ; schema:isPartOf <https://{l}.wikipedia.org/> }}"
        for l in LANGS
    )
    sel = " ".join(f"?label_{l} ?desc_{l} ?article_{l}" for l in LANGS)
    return f"""
SELECT ?item ?coord ?image ?type {sel} WHERE {{
  ?item wdt:P131* wd:{city_qid} ;
        wdt:P625 ?coord ;
        wdt:P31 ?type .
  VALUES ?type {{ {types} }}
  OPTIONAL {{ ?item wdt:P18 ?image }}
{langs}
}}
LIMIT {limit}
""".strip()


def pick_lang(values: dict[str, str] | None, lang: str, fallback: str | None = None) -> str | None:
    """Value in the requested language, else Spanish, Basque, English, else the fallback."""
    values = values or {}
    for l in (lang, *LANGS):
        if values.get(l):
            return values[l]
    return fallback


def _binding(b: dict, key: str) -> str | None:
    v = b.get(key)
    return v.get("value") if isinstance(v, dict) else None


def commons_thumbnail(url: str | None, width: int = 320) -> str | None:
    """Special:FilePath URLs accept ?width= to get a thumbnail; force https."""
    if not url:
        return None
    url = url.replace("http://", "https://", 1)
    return url + ("&" if "?" in url else "?") + f"width={width}"


def parse_wikidata_pois(doc: dict) -> list[PoiInfo]:
    """Parse application/sparql-results+json; one PoiInfo per item (best category, first image)."""
    best: dict[str, PoiInfo] = {}
    for b in (doc.get("results") or {}).get("bindings", []):
        item = _binding(b, "item") or ""
        qid = item.rsplit("/", 1)[-1]
        type_qid = (_binding(b, "type") or "").rsplit("/", 1)[-1]
        category = WIKIDATA_TYPES.get(type_qid)
        m = _WKT_POINT.search(_binding(b, "coord") or "")
        names = {l: v for l in LANGS if (v := _binding(b, f"label_{l}"))}
        descs = {l: v for l in LANGS if (v := _binding(b, f"desc_{l}"))}
        arts = {l: v for l in LANGS if (v := _binding(b, f"article_{l}"))}
        # older result shape (label service): itemLabel / itemDescription / article
        if not names and _binding(b, "itemLabel") and _binding(b, "itemLabel") != qid:
            names = {"es": _binding(b, "itemLabel")}
        if not descs and _binding(b, "itemDescription"):
            descs = {"es": _binding(b, "itemDescription")}
        if not arts and _binding(b, "article"):
            arts = {"es": _binding(b, "article")}
        name = pick_lang(names, "es")
        if not qid.startswith("Q") or not category or not m or not name:
            continue  # items without a label in es/eu/en are skipped
        poi = PoiInfo(
            poi_id=qid,
            name=name,
            description=pick_lang(descs, "es"),
            category=category,
            lon=float(m.group(1)),
            lat=float(m.group(2)),
            image_url=commons_thumbnail(_binding(b, "image")),
            wikipedia_url=pick_lang(arts, "es"),
            names=names or None,
            descriptions=descs or None,
            wikipedia_urls=arts or None,
        )
        prev = best.get(qid)
        if prev is None or _CATEGORY_RANK[category] < _CATEGORY_RANK[prev.category]:
            best[qid] = PoiInfo(**{**poi.__dict__,
                                   "image_url": poi.image_url or (prev.image_url if prev else None),
                                   "wikipedia_url": poi.wikipedia_url or (prev.wikipedia_url if prev else None)})
        elif prev.image_url is None and poi.image_url:
            best[qid] = PoiInfo(**{**prev.__dict__, "image_url": poi.image_url})
    return list(best.values())
