"""Realistic, deterministic demo data used when live feeds are unavailable.

Air quality: two Bilbao stations of the Basque network (Europa — urban
background; Mazarredo — traffic) with a weekday double rush-hour NO2 profile.
Values are plausible hourly averages for Bilbao, NOT real measurements.
Coordinates are approximate.
"""
from __future__ import annotations

import hashlib
import math
from datetime import datetime, timedelta, timezone

from .parsers import LOCAL_TZ, AqReading, AqStationInfo, BikeStationInfo, BikeStatus, PoiInfo

MOCK_AQ_STATIONS = [
    AqStationInfo("MOCK-EUROPA", "Europa", "Bilbao", -2.9081, 43.2573, "urban background"),
    AqStationInfo("MOCK-MAZARREDO", "Mazarredo", "Bilbao", -2.9349, 43.2668, "traffic"),
]

# station_id → (NO2 base, PM10 base) in µg/m³
_AQ_BASE = {"MOCK-EUROPA": (17.0, 13.0), "MOCK-MAZARREDO": (27.0, 17.0)}

MOCK_BIKE_STATIONS = [
    BikeStationInfo("MOCK-MOYUA", "Plaza Moyúa", -2.9349, 43.2630, 20),
    BikeStationInfo("MOCK-ABANDO", "Abando", -2.9262, 43.2612, 24),
    BikeStationInfo("MOCK-ARRIAGA", "Arriaga", -2.9249, 43.2592, 18),
    BikeStationInfo("MOCK-GUGGENHEIM", "Guggenheim", -2.9338, 43.2685, 20),
    BikeStationInfo("MOCK-SANMAMES", "San Mamés", -2.9488, 43.2640, 22),
    BikeStationInfo("MOCK-DEUSTO", "Universidad de Deusto", -2.9385, 43.2709, 16),
]


def _noise(key: str, amplitude: float) -> float:
    h = int(hashlib.sha256(key.encode()).hexdigest()[:8], 16)
    return ((h % 1000) / 1000 - 0.5) * 2 * amplitude


def _traffic_factor(local: datetime) -> float:
    h = local.hour + local.minute / 60
    morning = 0.9 * math.exp(-((h - 8.5) ** 2) / 2.0)
    evening = 1.0 * math.exp(-((h - 19.0) ** 2) / 3.0)
    factor = 1.0 + morning + evening
    if local.weekday() >= 5:  # weekend: less commuting traffic
        factor = 1.0 + 0.4 * (factor - 1.0)
    return factor


def mock_aq_readings(hours: int, now: datetime | None = None) -> dict[str, list[AqReading]]:
    """Hourly NO2/PM10 for the last `hours` hours (inclusive of the current hour)."""
    now = (now or datetime.now(timezone.utc)).astimezone(LOCAL_TZ)
    current = now.replace(minute=0, second=0, microsecond=0)
    out: dict[str, list[AqReading]] = {}
    for st in MOCK_AQ_STATIONS:
        no2_base, pm_base = _AQ_BASE[st.station_id]
        rows = []
        for i in range(hours):
            t = current - timedelta(hours=i)
            f = _traffic_factor(t)
            key = f"{st.station_id}-{t.isoformat()}"
            no2 = max(3.0, no2_base * f + _noise(key + "no2", 4.0))
            pm10 = max(3.0, pm_base * (0.85 + 0.15 * f) + _noise(key + "pm10", 2.5))
            rows.append(AqReading(t, "NO2", round(no2, 1)))
            rows.append(AqReading(t, "PM10", round(pm10, 1)))
        out[st.station_id] = rows
    return out


def mock_bike_status(now: datetime | None = None) -> list[BikeStatus]:
    now = (now or datetime.now(timezone.utc)).replace(second=0, microsecond=0)
    out = []
    for st in MOCK_BIKE_STATIONS:
        cap = st.capacity or 20
        phase = (now.hour * 60 + now.minute) / 1440 * 2 * math.pi
        base = 0.5 + 0.35 * math.sin(phase + _noise(st.station_id, 3.0))
        bikes = max(0, min(cap, round(cap * base)))
        out.append(BikeStatus(st.station_id, now, bikes, bikes, cap - bikes, True))
    return out


# Demo points of interest, only used if Wikidata is unreachable and nothing was ingested yet.
MOCK_POIS = [
    PoiInfo("demo:guggenheim", "Museo Guggenheim Bilbao", "Museo de arte contemporáneo", "museum", -2.9340, 43.2687, None, None,
            names={"es": "Museo Guggenheim Bilbao", "eu": "Guggenheim Bilbao Museoa", "en": "Guggenheim Museum Bilbao"},
            descriptions={"es": "Museo de arte contemporáneo", "eu": "Arte garaikideko museoa", "en": "Contemporary art museum"}),
    PoiInfo("demo:bellas-artes", "Museo de Bellas Artes de Bilbao", "Museo de arte", "museum", -2.9389, 43.2660, None, None,
            names={"es": "Museo de Bellas Artes de Bilbao", "eu": "Bilboko Arte Ederren Museoa", "en": "Bilbao Fine Arts Museum"},
            descriptions={"es": "Museo de arte", "eu": "Arte museoa", "en": "Art museum"}),
    PoiInfo("demo:arriaga", "Teatro Arriaga", "Teatro", "culture", -2.9247, 43.2591, None, None,
            names={"es": "Teatro Arriaga", "eu": "Arriaga Antzokia", "en": "Arriaga Theatre"},
            descriptions={"es": "Teatro", "eu": "Antzokia", "en": "Theatre"}),
    PoiInfo("demo:catedral", "Catedral de Santiago", "Catedral", "religious", -2.9237, 43.2573, None, None,
            names={"es": "Catedral de Santiago", "eu": "Santiago Katedrala", "en": "Cathedral of Saint James"},
            descriptions={"es": "Catedral", "eu": "Katedrala", "en": "Cathedral"}),
    PoiInfo("demo:dona-casilda", "Parque de Doña Casilda", "Parque urbano", "park", -2.9425, 43.2652, None, None,
            names={"es": "Parque de Doña Casilda", "eu": "Doña Casilda parkea", "en": "Doña Casilda Park"},
            descriptions={"es": "Parque urbano", "eu": "Hiri parkea", "en": "Urban park"}),
    PoiInfo("demo:zubizuri", "Zubizuri", "Puente peatonal", "bridge", -2.9277, 43.2646, None, None,
            names={"es": "Zubizuri", "eu": "Zubizuri", "en": "Zubizuri"},
            descriptions={"es": "Puente peatonal", "eu": "Oinezkoen zubia", "en": "Footbridge"}),
    PoiInfo("demo:san-mames", "Estadio de San Mamés", "Estadio de fútbol", "sport", -2.9496, 43.2642, None, None,
            names={"es": "Estadio de San Mamés", "eu": "San Mames estadioa", "en": "San Mamés Stadium"},
            descriptions={"es": "Estadio de fútbol", "eu": "Futbol zelaia", "en": "Football stadium"}),
    PoiInfo("demo:plaza-nueva", "Plaza Nueva", "Plaza porticada", "square", -2.9240, 43.2595, None, None,
            names={"es": "Plaza Nueva", "eu": "Plaza Berria", "en": "Plaza Nueva"},
            descriptions={"es": "Plaza porticada", "eu": "Arkupeko plaza", "en": "Arcaded square"}),
]
