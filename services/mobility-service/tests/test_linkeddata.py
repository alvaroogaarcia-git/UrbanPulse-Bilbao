"""Linked Data: IRIs, triples per entity, Turtle / JSON-LD serialisation, content negotiation."""
import json
from datetime import datetime, timezone

from app import linkeddata as ld
from app.ingestion.parsers import parse_wikidata_pois, pick_lang, wikidata_sparql_query

SP = ld.Space("https://example.org/")
AT = datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc)


def test_space_iris_are_dereferenceable_urls():
    assert SP.base == "https://example.org/api/mobility/ld/"
    assert SP.bike_station("12").value == "https://example.org/api/mobility/ld/bike-stations/12"
    assert SP.poi("demo:zubizuri").value.endswith("/pois/demo:zubizuri")
    assert SP.observation("7", "NO2", AT).value.endswith("/air-quality-stations/7/observations/NO2-20261221T1000Z")
    assert SP.up("BikeStation").value == "https://example.org/api/mobility/ld/vocab#BikeStation"


def test_poi_links_to_wikidata_with_languages():
    row = {"poi_id": "Q1", "name": "Zubizuri", "description": None, "category": "bridge", "lon": -2.9277,
           "lat": 43.2646, "image_url": None, "wikipedia_url": None,
           "names": {"es": "Zubizuri", "en": "Zubizuri bridge"}, "descriptions": {"eu": "zubia"},
           "wikipedia_urls": {"es": "https://es.wikipedia.org/wiki/Zubizuri"}}
    t = ld.poi_triples(SP, row)
    objs = {(p.value, o.value if isinstance(o, ld.IRI) else (o.value, o.lang)) for _, p, o in t}
    assert ("http://www.w3.org/2002/07/owl#sameAs", "http://www.wikidata.org/entity/Q1") in objs
    assert ("https://schema.org/name", ("Zubizuri bridge", "en")) in objs
    assert ("https://schema.org/description", ("zubia", "eu")) in objs
    assert ("http://www.opengis.net/ont/geosparql#asWKT", ("POINT(-2.9277 43.2646)", None)) in objs


def test_aq_station_has_sosa_observations():
    row = {"station_id": "7", "name": "Mazarredo", "municipality": "Bilbao", "lon": -2.93, "lat": 43.26,
           "no2": 41.0, "no2_at": AT, "pm10": None, "pm10_at": None}
    t = ld.aq_station_triples(SP, row)
    obs = [s for s, p, o in t if p == ld.P("a") and o == ld.P("sosa:Observation")]
    assert len(obs) == 1
    result = [o for s, p, o in t if s == obs[0] and p == ld.P("sosa:hasSimpleResult")]
    assert result == [ld.Lit("41.0", ld.xsd("decimal"))]


def test_turtle_output_is_prefixed_and_escaped():
    row = {"station_id": "1", "name": 'Plaza "Moyúa"', "capacity": 20, "lon": -2.935, "lat": 43.263,
           "bikes_available": 5, "ebikes_available": 2, "docks_available": 13, "is_renting": True, "reported_at": AT}
    ttl = ld.to_turtle(ld.bike_station_triples(SP, row), SP.prefixes())
    assert "@prefix schema: <https://schema.org/> ." in ttl
    assert '<https://example.org/api/mobility/ld/bike-stations/1>\n    a up:BikeStation, schema:Place ;' in ttl
    assert 'schema:name "Plaza \\"Moyúa\\""' in ttl
    assert 'up:bikesAvailable "5"^^xsd:integer' in ttl
    assert '"2026-12-21T10:00:00+00:00"^^xsd:dateTime' in ttl
    # every statement block ends with " ."
    blocks = [b for b in ttl.split("\n\n") if b.strip() and not b.startswith("@prefix")]
    assert blocks and all(b.rstrip().endswith(" .") for b in blocks)


def test_jsonld_graph_uses_context_curies():
    row = {"poi_id": "Q1", "name": "X", "description": "d", "category": "park", "lon": 1.0, "lat": 2.0,
           "image_url": "https://img/x.jpg", "wikipedia_url": None}
    doc = ld.to_jsonld(ld.poi_triples(SP, row), SP.prefixes())
    assert doc["@context"]["schema"] == "https://schema.org/"
    node = next(n for n in doc["@graph"] if n["@id"].endswith("/pois/Q1"))
    assert node["@type"] == ["up:PointOfInterest", "schema:TouristAttraction"]
    assert node["owl:sameAs"] == {"@id": "wd:Q1"}
    assert node["schema:name"] == "X"
    assert node["wgs:lat"] == {"@value": "2.0", "@type": "xsd:decimal"}
    json.dumps(doc)


def test_decimal_never_uses_exponent():
    assert ld.dec(0.00001).value == "0.00001"
    assert ld.dec(43.0).value == "43.0"


def test_content_negotiation():
    assert ld.negotiate(None, None) == ld.JSONLD
    assert ld.negotiate("text/turtle", None) == ld.TURTLE
    assert ld.negotiate("application/ld+json;q=0.5, text/turtle;q=0.9", None) == ld.TURTLE
    assert ld.negotiate("text/turtle;q=0.2, */*", None) == ld.JSONLD
    assert ld.negotiate("text/turtle", "jsonld") == ld.JSONLD
    assert ld.negotiate(None, "ttl") == ld.TURTLE


def test_dataset_and_vocabulary():
    d = ld.dataset_triples(SP, 123, AT, [SP.poi("Q1")])
    assert (SP.dataset(), ld.P("void:triples"), ld.integer(123)) in d
    v = ld.vocabulary_triples(SP)
    assert (SP.up("NO2"), ld.P("a"), ld.P("sosa:ObservableProperty")) in v


def test_multilingual_sparql_shape():
    q = wikidata_sparql_query("Q8692")
    assert "?label_eu" in q and "https://en.wikipedia.org/" in q and "wikibase:label" not in q
    doc = {"results": {"bindings": [{
        "item": {"type": "uri", "value": "http://www.wikidata.org/entity/Q9"},
        "coord": {"type": "literal", "value": "Point(-2.93 43.26)"},
        "type": {"type": "uri", "value": "http://www.wikidata.org/entity/Q33506"},
        "label_eu": {"type": "literal", "value": "Museoa"},
        "label_en": {"type": "literal", "value": "Museum"},
        "desc_en": {"type": "literal", "value": "art museum"},
        "article_eu": {"type": "uri", "value": "https://eu.wikipedia.org/wiki/Museoa"},
    }]}}
    (p,) = parse_wikidata_pois(doc)
    assert p.name == "Museoa"  # no Spanish label → Basque before English
    assert p.names == {"eu": "Museoa", "en": "Museum"}
    assert p.wikipedia_url == "https://eu.wikipedia.org/wiki/Museoa"
    assert pick_lang(p.names, "en") == "Museum"
    assert pick_lang(p.descriptions, "es") == "art museum"
    assert pick_lang(None, "es", "fallback") == "fallback"
