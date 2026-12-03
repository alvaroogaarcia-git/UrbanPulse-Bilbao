import pytest

from app.geo import haversine_m, parse_bbox, polyline_length_m
from app.routing.exposure import StationReading, eaqi_level, idw, route_exposure
from app.routing.fallback import fallback_routes
from app.routing.models import parse_ors_directions, parse_osrm_routes
from app.routing.scoring import Candidate, co2_saved_g, score_alternatives

MOYUA = (-2.9349, 43.2630)
SAN_MAMES = (-2.9493, 43.2642)


def test_haversine_moyua_san_mames_is_about_1_2_km():
    d = haversine_m(*MOYUA, *SAN_MAMES)
    assert 1100 < d < 1300


def test_parse_bbox_valid_and_invalid():
    assert parse_bbox("-2.98,43.24,-2.90,43.28") == (-2.98, 43.24, -2.90, 43.28)
    assert parse_bbox(None) is None
    with pytest.raises(ValueError):
        parse_bbox("-2.90,43.24,-2.98,43.28")  # inverted
    with pytest.raises(ValueError):
        parse_bbox("1,2,3")


def test_idw_equals_value_at_station_and_none_when_far():
    pts = [(-2.93, 43.26, 40.0), (-2.95, 43.27, 10.0)]
    assert idw(-2.93, 43.26, pts) == pytest.approx(40.0, rel=0.05)
    assert idw(0.0, 0.0, pts) is None  # beyond max distance


def test_route_exposure_index_relative_to_who():
    stations = [StationReading("A", -2.93, 43.26, no2=25.0, pm10=45.0)]
    res = route_exposure([(-2.93, 43.26), (-2.931, 43.261)], stations, who_no2=25, who_pm10=45)
    assert res.index == pytest.approx(1.0, abs=1e-3)
    assert res.no2_avg == pytest.approx(25.0)


def test_route_exposure_without_stations_is_unknown():
    res = route_exposure([(-2.93, 43.26)], [], 25, 45)
    assert res.index is None and res.no2_avg is None


def test_eaqi_levels():
    assert eaqi_level(20, 10) == "good"
    assert eaqi_level(95, 10) == "moderate"
    assert eaqi_level(20, 60) == "poor"
    assert eaqi_level(None, None) == "unknown"


def test_co2_saved_uses_car_factor():
    assert co2_saved_g(5000, "walking", 120.0) == 600
    assert co2_saved_g(5000, "ebike", 120.0, ebike_ef_g_per_km=10.0) == 550


def test_scoring_priorities_pick_different_routes():
    fast_dirty = Candidate(duration_s=600, exposure_index=1.6, ascent_m=5)
    slow_clean = Candidate(duration_s=780, exposure_index=0.8, ascent_m=5)
    _, best_fast = score_alternatives([fast_dirty, slow_clean], "fastest")
    _, best_clean = score_alternatives([fast_dirty, slow_clean], "cleanest")
    assert best_fast == 0
    assert best_clean == 1


def test_scoring_without_aq_falls_back_to_duration():
    a = Candidate(600, None, 0)
    b = Candidate(700, None, 0)
    _, best = score_alternatives([a, b], "cleanest")
    assert best == 0


def test_fallback_routes_three_alternatives_with_plausible_metrics():
    routes = fallback_routes(*MOYUA, *SAN_MAMES, "walking")
    assert len(routes) == 3
    straight = haversine_m(*MOYUA, *SAN_MAMES)
    for r in routes:
        assert r.coords[0] == [round(MOYUA[0], 6), round(MOYUA[1], 6)]
        assert r.distance_m >= straight
        assert 600 < r.duration_s < 2400  # ~1.5 km at 4.8 km/h
    assert routes[1].distance_m > routes[0].distance_m


def test_parse_ors_directions():
    doc = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": [[-2.9349, 43.263, 20.1], [-2.9493, 43.2642, 25.3]]},
                "properties": {"summary": {"distance": 1450.2, "duration": 1044.0}, "ascent": 12.0, "descent": 7.0},
            }
        ],
    }
    routes = parse_ors_directions(doc)
    assert len(routes) == 1
    assert routes[0].distance_m == pytest.approx(1450.2)
    assert routes[0].ascent_m == 12.0
    assert polyline_length_m(routes[0].coords) > 1000


def test_parse_osrm_routes_and_ebike_speed():
    doc = {"code": "Ok", "routes": [
        {"geometry": {"type": "LineString", "coordinates": [[-2.9349, 43.263], [-2.94, 43.2635], [-2.9493, 43.2642]]},
         "distance": 1380.5, "duration": 330.0},
        {"geometry": {"type": "LineString", "coordinates": [[-2.9349, 43.263], [-2.9493, 43.2642]]},
         "distance": 1500.0, "duration": 360.0},
    ]}
    bike = parse_osrm_routes(doc, "cycling")
    ebike = parse_osrm_routes(doc, "ebike")
    assert len(bike) == 2 and bike[0].distance_m == 1380.5 and bike[0].ascent_m == 0
    assert ebike[0].duration_s < bike[0].duration_s
    assert parse_osrm_routes({"code": "NoRoute", "routes": []}, "walking") == []
