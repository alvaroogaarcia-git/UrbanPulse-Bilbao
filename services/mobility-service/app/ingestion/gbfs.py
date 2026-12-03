"""Bilbaobizi GBFS v3.0 ingestion (CC BY 4.0)."""
import logging

import httpx
from sqlalchemy import text

from ..config import get_settings
from ..db import transaction
from . import runlog
from .mock_data import MOCK_BIKE_STATIONS, mock_bike_status
from .parsers import (
    BikeStationInfo,
    BikeStatus,
    gbfs_feed_urls,
    parse_station_information,
    parse_station_status,
    parse_vehicle_types,
)

log = logging.getLogger("ingestion.gbfs")

_UPSERT_STATION = text("""
    INSERT INTO bike_station (station_id, name, geom, capacity, source, updated_at)
    VALUES (:station_id, :name, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326), :capacity, :source, now())
    ON CONFLICT (station_id) DO UPDATE
       SET name = EXCLUDED.name, geom = EXCLUDED.geom, capacity = EXCLUDED.capacity,
           source = EXCLUDED.source, updated_at = now()
""")

_INSERT_STATUS = text("""
    INSERT INTO bike_station_status (station_id, reported_at, bikes_available, ebikes_available,
                                     docks_available, is_renting)
    VALUES (:station_id, :reported_at, :bikes_available, :ebikes_available, :docks_available, :is_renting)
    ON CONFLICT (station_id, reported_at) DO NOTHING
""")


def fetch_live() -> tuple[list[BikeStationInfo], list[BikeStatus]]:
    s = get_settings()
    headers = {"User-Agent": "UrbanPulseBilbao/0.1 (student project)"}
    with httpx.Client(timeout=s.http_timeout_s, headers=headers, follow_redirects=True) as client:
        discovery = client.get(s.gbfs_discovery_url)
        discovery.raise_for_status()
        feeds = gbfs_feed_urls(discovery.json())
        if "station_information" not in feeds or "station_status" not in feeds:
            raise RuntimeError(f"GBFS discovery without station feeds: {sorted(feeds)}")
        info_resp = client.get(feeds["station_information"])
        info_resp.raise_for_status()
        stations = parse_station_information(info_resp.json())
        electric: set[str] = set()
        if "vehicle_types" in feeds:
            vt = client.get(feeds["vehicle_types"])
            if vt.is_success:
                electric = parse_vehicle_types(vt.json())
        status_resp = client.get(feeds["station_status"])
        status_resp.raise_for_status()
        statuses = parse_station_status(status_resp.json(), electric)
    if not stations:
        raise RuntimeError("GBFS station_information contained no valid stations")
    return stations, statuses


def _store(stations: list[BikeStationInfo], statuses: list[BikeStatus], source: str) -> int:
    known = {st.station_id for st in stations}
    with transaction() as conn:
        conn.execute(_UPSERT_STATION, [{**st.__dict__, "source": source} for st in stations])
        rows = [st.__dict__ for st in statuses if st.station_id in known]
        if rows:
            conn.execute(_INSERT_STATUS, rows)
        if source == "gbfs":
            # Live data available → remove demo stations (statuses cascade)
            conn.execute(text("DELETE FROM bike_station WHERE source = 'mock'"))
    return len(rows)


def _only_mock_or_empty() -> bool:
    with transaction() as conn:
        live = conn.execute(text("SELECT count(*) FROM bike_station WHERE source = 'gbfs'")).scalar_one()
    return live == 0


def run() -> None:
    settings = get_settings()
    run_id = runlog.start("gbfs")
    try:
        stations, statuses = fetch_live()
        n = _store(stations, statuses, "gbfs")
        runlog.finish(run_id, "ok", n)
        log.info("GBFS: %d stations, %d status rows", len(stations), n)
    except Exception as exc:  # network, HTTP, schema…
        log.warning("GBFS ingestion failed: %s", exc)
        if settings.gbfs_mock_if_empty and _only_mock_or_empty():
            n = _store(MOCK_BIKE_STATIONS, mock_bike_status(), "mock")
            runlog.finish(run_id, "fallback", n, error=str(exc))
        else:
            runlog.finish(run_id, "error", 0, error=str(exc))
