"""Wikidata (SPARQL JSON results) parsing and the interpolated pollution grid."""
from app.ingestion.parsers import commons_thumbnail, parse_wikidata_pois, wikidata_sparql_query
from app.routing.exposure import StationReading, idw_grid, pollutant_level

WD = "http://www.wikidata.org/entity/"
GEO = "http://www.opengis.net/ont/geosparql#wktLiteral"


def b(qid, label, typ, lon, lat, image=None, article=None, desc=None):
    row = {
        "item": {"type": "uri", "value": WD + qid},
        "itemLabel": {"xml:lang": "es", "type": "literal", "value": label},
        "coord": {"datatype": GEO, "type": "literal", "value": f"Point({lon} {lat})"},
        "type": {"type": "uri", "value": WD + typ},
    }
    if image:
        row["image"] = {"type": "uri", "value": image}
    if article:
        row["article"] = {"type": "uri", "value": article}
    if desc:
        row["itemDescription"] = {"xml:lang": "es", "type": "literal", "value": desc}
    return row


SPARQL_RESULT = {"head": {"vars": ["item", "itemLabel", "itemDescription", "coord", "image", "article", "type"]},
                 "results": {"bindings": [
    # same item twice: tourist attraction (low rank) then museum (high rank) with image
    b("Q100", "Museo X", "Q570116", -2.934, 43.2687),
    b("Q100", "Museo X", "Q33506", -2.934, 43.2687,
      image="http://commons.wikimedia.org/wiki/Special:FilePath/Museo%20X.jpg",
      article="https://es.wikipedia.org/wiki/Museo_X", desc="museo de arte"),
    b("Q200", "Puente Y", "Q12280", -2.9277, 43.2646),
    b("Q300", "Q300", "Q22698", -2.94, 43.26),            # no label → skipped
    b("Q400", "Raro", "Q5", -2.94, 43.26),                # unknown type → skipped
]}}


def test_parse_wikidata_dedupes_and_ranks_categories():
    pois = {p.poi_id: p for p in parse_wikidata_pois(SPARQL_RESULT)}
    assert set(pois) == {"Q100", "Q200"}
    m = pois["Q100"]
    assert m.category == "museum" and m.description == "museo de arte"
    assert (m.lon, m.lat) == (-2.934, 43.2687)
    assert m.image_url == "https://commons.wikimedia.org/wiki/Special:FilePath/Museo%20X.jpg?width=320"
    assert m.wikipedia_url.endswith("Museo_X")
    assert pois["Q200"].category == "bridge" and pois["Q200"].image_url is None


def test_sparql_query_mentions_city_and_types():
    q = wikidata_sparql_query("Q8692")
    assert "wd:Q8692" in q and "wdt:P625" in q and "wd:Q33506" in q and "LIMIT" in q


def test_commons_thumbnail():
    assert commons_thumbnail(None) is None
    assert commons_thumbnail("http://a/b.jpg", 100) == "https://a/b.jpg?width=100"


def test_idw_grid_masks_far_cells_and_interpolates():
    stations = [StationReading("A", -2.935, 43.267, 40.0, 20.0), StationReading("B", -2.902, 43.255, 10.0, None)]
    bbox = (-3.05, 43.20, -2.85, 43.33)
    cells, lat_step, lon_step = idw_grid(stations, "NO2", bbox, 500)
    assert cells and lat_step > 0 and lon_step > 0
    assert all(10.0 <= c.value <= 40.0 for c in cells)          # IDW stays within station range
    # cells far from both stations (e.g. the bbox corners) are omitted
    assert not any(c.lon < -3.0 and c.lat < 43.21 for c in cells)
    pm_cells, _, _ = idw_grid(stations, "PM10", bbox, 500)
    assert pm_cells and len(pm_cells) < len(cells)                # only station A has PM10
    assert idw_grid([], "NO2", bbox, 500)[0] == []


def test_pollutant_level():
    assert pollutant_level("NO2", 30) == "good"
    assert pollutant_level("PM10", 45) == "moderate"
    assert pollutant_level("NO2", None) == "unknown"
