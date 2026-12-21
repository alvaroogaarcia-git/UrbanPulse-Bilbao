from datetime import datetime, timezone

from app import gazetteer
from app.ingestion.mock_data import MOCK_AQ_STATIONS, mock_aq_readings, mock_bike_status
from app.ingestion.parsers import (
    gbfs_feed_urls,
    normalise_pollutant,
    parse_aq_measurements,
    parse_aq_stations,
    parse_local_datetime,
    parse_station_information,
    parse_station_status,
    parse_vehicle_types,
)

# ----------------------------------------------------------- GBFS v3.0 ----
DISCOVERY_V3 = {
    "last_updated": "2026-12-03T10:00:00+01:00",
    "ttl": 60,
    "version": "3.0",
    "data": {
        "feeds": [
            {"name": "system_information", "url": "https://x/system_information.json"},
            {"name": "station_information", "url": "https://x/station_information.json"},
            {"name": "station_status", "url": "https://x/station_status.json"},
            {"name": "vehicle_types", "url": "https://x/vehicle_types.json"},
        ]
    },
}

STATION_INFO_V3 = {
    "data": {
        "stations": [
            {"station_id": "12", "name": [{"text": "Plaza Moyua", "language": "es"}], "lat": 43.263, "lon": -2.9349, "capacity": 20},
            {"station_id": "bad"},  # skipped: no coordinates
        ]
    }
}

VEHICLE_TYPES_V3 = {
    "data": {
        "vehicle_types": [
            {"vehicle_type_id": "ebike", "form_factor": "bicycle", "propulsion_type": "electric_assist"},
            {"vehicle_type_id": "bike", "form_factor": "bicycle", "propulsion_type": "human"},
        ]
    }
}

STATION_STATUS_V3 = {
    "last_updated": "2026-12-03T10:00:00+01:00",
    "data": {
        "stations": [
            {
                "station_id": "12",
                "num_vehicles_available": 7,
                "vehicle_types_available": [{"vehicle_type_id": "ebike", "count": 5}, {"vehicle_type_id": "bike", "count": 2}],
                "num_docks_available": 13,
                "is_renting": True,
                "last_reported": "2026-12-03T09:59:30+01:00",
            }
        ]
    },
}


def test_gbfs_v3_feeds_and_v2_fallback():
    assert gbfs_feed_urls(DISCOVERY_V3)["station_status"].endswith("station_status.json")
    v2 = {"data": {"es": {"feeds": [{"name": "station_status", "url": "u"}]}}}
    assert gbfs_feed_urls(v2) == {"station_status": "u"}


def test_gbfs_station_information_localized_name():
    stations = parse_station_information(STATION_INFO_V3)
    assert len(stations) == 1
    assert stations[0].name == "Plaza Moyua"
    assert stations[0].capacity == 20


def test_gbfs_status_counts_ebikes():
    electric = parse_vehicle_types(VEHICLE_TYPES_V3)
    assert electric == {"ebike"}
    st = parse_station_status(STATION_STATUS_V3, electric)[0]
    assert (st.bikes_available, st.ebikes_available, st.docks_available) == (7, 5, 13)
    assert st.reported_at == datetime(2026, 12, 3, 8, 59, 30, tzinfo=timezone.utc)


def test_gbfs_status_v2_epoch():
    doc = {"last_updated": 1764756000, "data": {"stations": [{"station_id": "1", "num_bikes_available": 3, "num_docks_available": 4, "is_renting": 1, "last_reported": 1764755900}]}}
    st = parse_station_status(doc, set())[0]
    assert st.bikes_available == 3 and st.is_renting is True
    assert st.reported_at.tzinfo is not None


# ------------------------------------------------ Euskadi AQ adapter ----
def test_aq_stations_spanish_fields_and_comma_decimals():
    doc = [
        {"Nombre": "Mazarredo", "Municipio": "Bilbao", "Latitud": "43,2668", "Longitud": "-2,9349", "Id": "MZ"},
        {"Nombre": "UTM only", "X": 505000, "Y": 4790000},  # skipped
    ]
    st = parse_aq_stations(doc)
    assert len(st) == 1
    assert st[0].station_id == "MZ" and st[0].lat == 43.2668 and st[0].municipality == "Bilbao"


def test_aq_stations_wrapped_geojson_like():
    doc = {"stations": [{"id": "EU", "name": "Europa", "location": {"coordinates": [-2.9081, 43.2573]}}]}
    assert parse_aq_stations(doc)[0].lon == -2.9081


def test_aq_measurements_wide_rows():
    doc = [{"Fecha": "2026-12-03", "Hora": "10:00", "NO2 (µg/m3)": "31", "PM10 (µg/m3)": 18, "Station": "x"}]
    r = parse_aq_measurements(doc)
    assert {x.pollutant for x in r} == {"NO2", "PM10"}
    assert r[0].measured_at.hour == 10


def test_aq_measurements_long_rows_and_nested():
    long_doc = {"items": [{"date": "2026-12-03T10:00:00Z", "pollutant": "NO2", "value": 22.5}]}
    nested_doc = [{"date": "2026-12-03T11:00:00+01:00", "measurements": [{"name": "PM2,5", "value": 9}, {"name": "PM10", "value": 15}]}]
    assert parse_aq_measurements(long_doc)[0].value == 22.5
    assert {x.pollutant for x in parse_aq_measurements(nested_doc)} == {"PM2_5", "PM10"}


def test_hour_24_rolls_to_next_day():
    doc = [{"Fecha": "03/12/2026", "Hora": "24:00", "NO2": 10}]
    r = parse_aq_measurements(doc)[0]
    assert (r.measured_at.day, r.measured_at.hour) == (4, 0)


def test_pollutant_normalisation_and_dates():
    assert normalise_pollutant("PM2.5") == "PM2_5"
    assert normalise_pollutant("no2 (ug/m3)") == "NO2"
    assert normalise_pollutant("Mazarredo") is None
    assert parse_local_datetime("03/12/2026 10:00").utcoffset().total_seconds() == 3600


# ------------------------------------------------------- mock + misc ----
def test_mock_aq_has_rush_hour_peak():
    data = mock_aq_readings(24, now=datetime(2026, 12, 2, 23, 30, tzinfo=timezone.utc))  # Wed
    rows = data["MOCK-MAZARREDO"]
    no2 = {r.measured_at.hour: r.value for r in rows if r.pollutant == "NO2"}
    assert no2[9] > no2[3]
    assert len(rows) == 48
    assert {s.name for s in MOCK_AQ_STATIONS} == {"Europa", "Mazarredo"}


def test_mock_bikes_within_capacity():
    for s in mock_bike_status():
        assert 0 <= s.bikes_available and s.bikes_available + s.docks_available > 0


def test_gazetteer_accent_insensitive():
    assert gazetteer.search("moyua")[0]["label"].startswith("Plaza Moyúa")
    assert gazetteer.search("san mames")[0]["lat"] > 43


def test_measurements_url_placeholders():
    from app.ingestion.parsers import build_measurements_url

    now = datetime(2026, 12, 3, 10, 0)
    url = build_measurements_url("https://api.euskadi.eus/air-quality/", "/stations/{stationId}/measurements", "BI 01", now, 24)
    assert url == "https://api.euskadi.eus/air-quality/stations/BI%2001/measurements"
    url2 = build_measurements_url("https://h", "/m/{stationId}/from/{from}/to/{to}", "7", now, 24)
    assert url2 == "https://h/m/7/from/2026-12-02T10:00/to/2026-12-03T10:00"


def test_ebikes_never_exceed_available_vehicles():
    doc = {"data": {"stations": [{"station_id": "9", "num_vehicles_available": 3, "num_docks_available": 10,
           "vehicle_types_available": [{"vehicle_type_id": "ebike", "count": 5}], "last_reported": "2026-12-03T10:00:00Z"}]}}
    st = parse_station_status(doc, {"ebike"})[0]
    assert (st.bikes_available, st.ebikes_available) == (3, 3)


# ------------------------------------------- real api.euskadi.eus shapes ----
API_STATIONS = {"type": "FeatureCollection", "features": [
    {"type": "Feature", "geometry": {"type": "Point", "coordinates": [-2.9349, 43.2668]},
     "properties": {"id": "54", "name": "MAZARREDO", "address": "Alameda Mazarredo",
                    "location": {"municipality": "Bilbao", "county": "Bizkaia", "municipalityId": "020", "countyId": "48"},
                    "_links": {"self": {"id": "54", "name": "MAZARREDO", "href": "https://api.euskadi.eus/air-quality/stations/54"}}}},
]}

API_HOURLY = [
    {"date": "2026-12-20T00:00:00Z", "station": [{"id": "54", "name": "MAZARREDO", "airQualityStation": "Buena", "measurements": [
        {"name": "NO2", "value": 31.0, "unit": "µg/m3", "airquality": "Buena"},
        {"name": "NOX", "value": 50.0, "unit": "µg/m3"},
        {"name": "O3", "value": 40.0, "unit": "µg/m3", "airquality": "Buena"},
        {"name": "O3 8h", "value": 55.0, "unit": "µg/m3"},
        {"name": "PM10", "value": 18.0, "unit": "µg/m3", "airquality": "Buena"},
        {"name": "Tº", "value": 8.5, "unit": "ºC"},
    ]}]},
    {"date": "2026-12-20T01:00:00Z", "station": [{"id": "54", "name": "MAZARREDO", "measurements": [
        {"name": "NO2", "value": 27.0, "unit": "µg/m3"}, {"name": "PM10", "value": None, "unit": "µg/m3"}]}]},
]


def test_real_api_stations_geojson():
    st = parse_aq_stations(API_STATIONS)
    assert len(st) == 1
    assert (st[0].station_id, st[0].name, st[0].municipality) == ("54", "MAZARREDO", "Bilbao")
    assert (st[0].lon, st[0].lat) == (-2.9349, 43.2668)


def test_real_api_hourly_measurements():
    r = parse_aq_measurements(API_HOURLY)
    got = sorted((x.measured_at.isoformat(), x.pollutant, x.value) for x in r)
    assert got == [
        ("2026-12-20T00:00:00+00:00", "NO2", 31.0),
        ("2026-12-20T00:00:00+00:00", "O3", 40.0),     # "O3 8h" is NOT counted as O3
        ("2026-12-20T00:00:00+00:00", "PM10", 18.0),
        ("2026-12-20T01:00:00+00:00", "NO2", 27.0),    # null PM10 skipped
    ]


def test_real_api_measurements_url():
    from app.ingestion.parsers import build_measurements_url

    url = build_measurements_url("https://api.euskadi.eus/air-quality",
                                 "/measurements/hourly/stations/{stationId}/from/{from}/to/{to}",
                                 "54", datetime(2026, 12, 21, 8, 0, tzinfo=timezone.utc), 24)
    assert url == "https://api.euskadi.eus/air-quality/measurements/hourly/stations/54/from/2026-12-20T08:00/to/2026-12-21T08:00"


def test_euskadi_unpublished_hour_is_ignored():
    """The API returns the current hour with every value at 0.0 and no quality labels."""
    from app.ingestion.parsers import aq_placeholder_hours, parse_aq_measurements

    def hour(date, no2, pm10, published=True):
        ms = [{"name": "NO2", "value": no2, "unit": "µg/m3"}, {"name": "PM10", "value": pm10, "unit": "µg/m3"},
              {"name": "H", "value": 0.0 if not published else 78.0, "unit": "%"}]
        if published:
            for m in ms[:2]:
                m["airquality"] = "Muy buena"
        st = {"id": "100", "name": "ALONSOTEGI", "measurements": ms}
        if published:
            st["airQualityStation"] = "Muy buena"
        return {"date": date, "station": [st]}

    doc = [hour("2026-12-21T10:00", 6.0, 3.0), hour("2026-12-21T11:00", 0.0, 0.0, published=False)]
    rs = parse_aq_measurements(doc)
    assert sorted((r.pollutant, r.value) for r in rs) == [("NO2", 6.0), ("PM10", 3.0)]
    assert {r.measured_at.hour for r in rs} == {10}
    (ph,) = aq_placeholder_hours(doc)
    assert ph.hour == 11
    # a published hour with a real 0.0 is kept
    assert len(parse_aq_measurements([hour("2026-12-21T09:00", 0.0, 4.0)])) == 2
