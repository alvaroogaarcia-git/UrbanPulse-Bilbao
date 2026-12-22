"""Open Data Euskadi air-quality adapter (CC BY 4.0 — "Open Data Euskadi").

Isolated adapter:
  1. station catalogue  (EUSKADI_AQ_STATIONS_URL)          → AQ_STATION
  2. hourly measurements (EUSKADI_AQ_BASE_URL +
     EUSKADI_AQ_MEASUREMENTS_PATH, placeholders below)     → AQ_MEASUREMENT

Path placeholders: {stationId} {from} {to} (YYYY-MM-DDTHH:MM, UTC) {fromDate} {toDate}
(YYYY-MM-DD). Real API: /measurements/hourly/stations/{stationId}/from/{from}/to/{to}
with numeric station ids from GET /stations (GeoJSON).

AQ_MODE: auto (live, fall back to mock) · live · mock.
"""
import logging
from datetime import datetime, timezone

import httpx
from sqlalchemy import text

from ..config import get_settings
from ..db import transaction
from ..geo import in_area
from . import runlog
from .mock_data import MOCK_AQ_STATIONS, mock_aq_readings
from .parsers import (
    AqReading,
    AqStationInfo,
    aq_placeholder_hours,
    build_measurements_url,
    parse_aq_measurements,
    parse_aq_stations,
)

log = logging.getLogger("ingestion.aq")

_UPSERT_STATION = text("""
    INSERT INTO aq_station (station_id, name, municipality, geom, station_type, source, active)
    VALUES (:station_id, :name, :municipality, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326),
            :station_type, :source, true)
    ON CONFLICT (station_id) DO UPDATE
       SET name = EXCLUDED.name, municipality = EXCLUDED.municipality, geom = EXCLUDED.geom,
           station_type = EXCLUDED.station_type, source = EXCLUDED.source, active = true
""")

_UPSERT_MEASUREMENT = text("""
    INSERT INTO aq_measurement (station_id, measured_at, pollutant, value_ugm3, validated)
    VALUES (:station_id, :measured_at, CAST(:pollutant AS pollutant), :value, :validated)
    ON CONFLICT (station_id, measured_at, pollutant) DO UPDATE SET value_ugm3 = EXCLUDED.value_ugm3
""")


class LiveAqUnavailable(RuntimeError):
    pass


def _store(stations: list[AqStationInfo], readings: dict[str, list[AqReading]], source: str, validated: bool,
           placeholders: dict[str, list[datetime]] | None = None) -> int:
    with transaction() as conn:
        conn.execute(_UPSERT_STATION, [{**st.__dict__, "source": source} for st in stations])
        # Remove zeros stored from unpublished hours (by earlier versions, or before publication)
        for sid, hours in (placeholders or {}).items():
            if hours:
                conn.execute(text("DELETE FROM aq_measurement WHERE station_id = :sid AND measured_at = ANY(:ts)"),
                             {"sid": sid, "ts": hours})
        rows = [
            {"station_id": sid, "measured_at": r.measured_at, "pollutant": r.pollutant,
             "value": r.value, "validated": validated}
            for sid, rs in readings.items() for r in rs
        ]
        if rows:
            conn.execute(_UPSERT_MEASUREMENT, rows)
        # Only one data set is shown at a time: live data hides the demo stations
        # and vice versa (stale live stations would otherwise mix with mock ones).
        other = "mock" if source == "euskadi" else "euskadi"
        if rows:
            conn.execute(text("UPDATE aq_station SET active = false WHERE source = :o"), {"o": other})
    return len(rows)


def ingest_live() -> int:
    s = get_settings()
    now = datetime.now(timezone.utc)  # the API takes from/to in UTC
    with httpx.Client(timeout=s.http_timeout_s, follow_redirects=True,
                      headers={"Accept": "application/json", "User-Agent": "UrbanPulseBilbao/0.1"}) as client:
        cat = client.get(s.euskadi_aq_stations_url)
        cat.raise_for_status()
        stations = [st for st in parse_aq_stations(cat.json()) if in_area(st.lon, st.lat, s.service_area)]
        if not stations:
            raise LiveAqUnavailable("no stations with usable coordinates inside the service area")

        readings: dict[str, list[AqReading]] = {}
        placeholders: dict[str, list[datetime]] = {}
        errors = []
        for st in stations:
            try:
                rs: list[AqReading] = []
                # Last 24 h first; if the station has published nothing in that window
                # (publication delays happen), fetch a longer one to get its latest real data.
                for hours in dict.fromkeys((s.aq_lookback_hours, max(s.aq_lookback_hours, s.aq_catchup_hours))):
                    url = build_measurements_url(s.euskadi_aq_base_url, s.euskadi_aq_measurements_path,
                                                 st.station_id, now, hours)
                    resp = client.get(url)
                    resp.raise_for_status()
                    doc = resp.json()
                    placeholders[st.station_id] = aq_placeholder_hours(doc)
                    rs = [r for r in parse_aq_measurements(doc) if r.pollutant in ("NO2", "PM10", "PM2_5", "O3")]
                    if rs:
                        break
                if rs:
                    readings[st.station_id] = rs
            except Exception as exc:  # one station failing must not stop the others
                errors.append(f"{st.station_id}: {exc}")
        if not readings:
            raise LiveAqUnavailable(f"no measurements parsed ({len(errors)} station errors; first: {errors[:1]})")
    if errors:
        log.warning("AQ: %d stations failed: %s", len(errors), errors[:3])
    return _store(stations, readings, "euskadi", validated=False, placeholders=placeholders)


def ingest_mock() -> int:
    s = get_settings()
    return _store(MOCK_AQ_STATIONS, mock_aq_readings(s.aq_lookback_hours), "mock", validated=False)


def run() -> None:
    try:
        _run()
    finally:
        # push the new values to every open browser (Server-Sent Events)
        from ..routers.events import publish_aq_update

        publish_aq_update()


def _run() -> None:
    s = get_settings()
    run_id = runlog.start("euskadi_aq")
    if s.aq_mode == "mock":
        n = ingest_mock()
        runlog.finish(run_id, "fallback", n, error="AQ_MODE=mock")
        return
    try:
        n = ingest_live()
        runlog.finish(run_id, "ok", n)
        log.info("AQ: %d measurements stored", n)
    except Exception as exc:
        log.warning("AQ live ingestion failed: %s", exc)
        if s.aq_mode == "auto":
            n = ingest_mock()
            runlog.finish(run_id, "fallback", n, error=str(exc))
        else:
            runlog.finish(run_id, "error", 0, error=str(exc))
