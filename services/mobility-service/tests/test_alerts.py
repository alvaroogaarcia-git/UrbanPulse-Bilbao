"""Route pollution alerts and the SSE helpers."""
import asyncio
import json

from app.alerts import EventHub, densify, distance_to_route_m, route_alerts, sse_message
from app.routing.exposure import StationReading

# A ~1.3 km east-west route through central Bilbao
ROUTE = [[-2.945, 43.263], [-2.930, 43.263]]


def test_distance_to_route():
    assert distance_to_route_m(-2.9375, 43.263, ROUTE) < 1          # on the line
    d = distance_to_route_m(-2.9375, 43.2675, ROUTE)                   # ~500 m north
    assert 480 < d < 520
    assert 1000 < distance_to_route_m(-2.917, 43.263, ROUTE) < 1100   # ~1.05 km past the east end


def test_densify_samples_sparse_lines():
    pts = densify(ROUTE, 100)
    assert len(pts) >= 12 and pts[0] == (-2.945, 43.263) and pts[-1] == (-2.930, 43.263)


def test_alert_when_poor_station_is_near():
    stations = [StationReading("A", -2.9375, 43.2645, 250.0, None),   # very poor, ~170 m from the route
                StationReading("B", -2.90, 43.30, 10.0, 10.0)]       # clean, far away
    (a,) = route_alerts([{"id": "r1", "name": "Work", "coordinates": ROUTE}], stations, 25, 45, {"A": "Mazarredo"})
    assert a.route_id == "r1" and a.severity == "danger"
    assert "station_poor_nearby" in a.reasons and a.stations == ["Mazarredo"]
    assert a.exposure_index is not None and a.exposure_index > 1


def test_no_alert_with_clean_air():
    stations = [StationReading("A", -2.9375, 43.2645, 12.0, 8.0)]
    assert route_alerts([{"id": "r1", "name": "Work", "coordinates": ROUTE}], stations, 25, 45) == []


def test_exposure_alone_gives_a_warning():
    stations = [StationReading("A", -2.92, 43.275, 35.0, None)]  # ~1.5 km away but NO2 above the WHO 25
    (a,) = route_alerts([{"id": "r", "name": "x", "coordinates": ROUTE}], stations, 25, 45)
    assert a.severity == "warning" and a.reasons == ["exposure_above_who"]


def test_sse_message_format():
    msg = sse_message("aq-update", {"a": "é", "n": 1}, "7")
    assert msg == 'id: 7\nevent: aq-update\ndata: {"a":"é","n":1}\n\n'
    assert json.loads(msg.split("data: ")[1])["n"] == 1


def test_hub_fan_out_and_slow_clients():
    async def go():
        hub = EventHub(queue_size=2)
        hub.bind(asyncio.get_running_loop())
        q1, q2 = hub.subscribe(), hub.subscribe()
        for i in range(3):
            hub.publish("e", i)
        assert [q1.get_nowait()[1], q1.get_nowait()[1]] == [1, 2]   # oldest dropped
        hub.unsubscribe(q2)
        hub.publish_threadsafe("e", 9)
        await asyncio.sleep(0)
        assert q1.get_nowait() == ("e", 9) and hub.subscribers == 1
    asyncio.run(go())
