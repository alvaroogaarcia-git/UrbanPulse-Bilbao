"""Linked Data publishing (pure functions): our entities as RDF, serialised as JSON-LD or Turtle.

Vocabularies: schema.org (names, places, images), GeoSPARQL + W3C WGS84 (geometry),
SOSA (air-quality observations), Dublin Core terms (source, license, dates), VoID
(dataset description) and OWL (owl:sameAs links to Wikidata). Terms that no standard
vocabulary covers (bike availability, POI category) live in our own small vocabulary
published at <base>/vocab.

Every IRI is an HTTP URL under <public base>/api/mobility/ld/… that returns its own
description (Linked Data principle: dereferenceable URIs).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable

PREFIXES: dict[str, str] = {
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    "owl": "http://www.w3.org/2002/07/owl#",
    "schema": "https://schema.org/",
    "geo": "http://www.opengis.net/ont/geosparql#",
    "wgs": "http://www.w3.org/2003/01/geo/wgs84_pos#",
    "sosa": "http://www.w3.org/ns/sosa/",
    "dcterms": "http://purl.org/dc/terms/",
    "void": "http://rdfs.org/ns/void#",
    "wd": "http://www.wikidata.org/entity/",
}

CC_BY_4 = "https://creativecommons.org/licenses/by/4.0/"
CC0 = "https://creativecommons.org/publicdomain/zero/1.0/"
BILBAO = PREFIXES["wd"] + "Q8692"
GBFS_SOURCE = "https://bilbao.publicbikesystem.net/customer/gbfs/v3.0/gbfs.json"
AQ_SOURCE = "https://opendata.euskadi.eus/catalogo/-/calidad-aire-en-euskadi/"
WIKIDATA_SOURCE = "https://www.wikidata.org/"


# ------------------------------------------------------------------ terms
@dataclass(frozen=True)
class IRI:
    value: str


@dataclass(frozen=True)
class Lit:
    value: str
    datatype: str | None = None  # full IRI
    lang: str | None = None


Term = IRI | Lit
Triple = tuple[IRI, IRI, Term]

XSD = PREFIXES["xsd"]


def xsd(local: str) -> str:
    return XSD + local


def dec(v: float) -> Lit:
    """xsd:decimal lexical form (never exponent notation)."""
    s = f"{float(v):.6f}".rstrip("0")
    return Lit(s + "0" if s.endswith(".") else s, xsd("decimal"))


def integer(v: int) -> Lit:
    return Lit(str(int(v)), xsd("integer"))


def dt(v: datetime) -> Lit:
    if v.tzinfo is None:
        v = v.replace(tzinfo=timezone.utc)
    return Lit(v.isoformat(), xsd("dateTime"))


def boolean(v: bool) -> Lit:
    return Lit("true" if v else "false", xsd("boolean"))


def P(curie: str) -> IRI:
    """Expand a CURIE like 'schema:name' (or 'a' for rdf:type)."""
    if curie == "a":
        return IRI(PREFIXES["rdf"] + "type")
    prefix, local = curie.split(":", 1)
    return IRI(PREFIXES[prefix] + local)


# ------------------------------------------------------------ the IRI space
class Space:
    """IRIs of our resources under <public base>/api/mobility/ld/."""

    def __init__(self, public_base_url: str):
        self.base = public_base_url.rstrip("/") + "/api/mobility/ld/"
        self.vocab = self.base + "vocab#"

    def up(self, local: str) -> IRI:
        return IRI(self.vocab + local)

    def bike_station(self, sid: str) -> IRI:
        return IRI(self.base + "bike-stations/" + _seg(sid))

    def aq_station(self, sid: str) -> IRI:
        return IRI(self.base + "air-quality-stations/" + _seg(sid))

    def observation(self, sid: str, pollutant: str, at: datetime) -> IRI:
        stamp = at.astimezone(timezone.utc).strftime("%Y%m%dT%H%MZ")
        return IRI(f"{self.base}air-quality-stations/{_seg(sid)}/observations/{pollutant}-{stamp}")

    def poi(self, pid: str) -> IRI:
        return IRI(self.base + "pois/" + _seg(pid))

    def dataset(self) -> IRI:
        return IRI(self.base + "dataset")

    def prefixes(self) -> dict[str, str]:
        return {**PREFIXES, "up": self.vocab}


def _seg(s: str) -> str:
    """A safe path segment (station ids are numbers or short codes)."""
    return re.sub(r"[^A-Za-z0-9._:-]", "_", str(s))


def _geometry(sp: Space, subj: IRI, lon: float, lat: float) -> list[Triple]:
    g = IRI(subj.value + "#geometry")
    return [
        (subj, P("geo:hasGeometry"), g),
        (g, P("a"), P("geo:Geometry")),
        (g, P("geo:asWKT"), Lit(f"POINT({lon} {lat})", PREFIXES["geo"] + "wktLiteral")),
        (subj, P("wgs:lat"), dec(lat)),
        (subj, P("wgs:long"), dec(lon)),
    ]


# --------------------------------------------------------------- entities
def bike_station_triples(sp: Space, r: dict) -> list[Triple]:
    s = sp.bike_station(r["station_id"])
    t: list[Triple] = [
        (s, P("a"), sp.up("BikeStation")),
        (s, P("a"), P("schema:Place")),
        (s, P("schema:name"), Lit(r["name"])),
        (s, P("schema:identifier"), Lit(str(r["station_id"]))),
        (s, P("schema:containedInPlace"), IRI(BILBAO)),
        (s, P("dcterms:source"), IRI(GBFS_SOURCE)),
        (s, P("dcterms:license"), IRI(CC_BY_4)),
        *_geometry(sp, s, r["lon"], r["lat"]),
    ]
    if r.get("capacity") is not None:
        t.append((s, sp.up("capacity"), integer(r["capacity"])))
    for col, prop in (("bikes_available", "bikesAvailable"), ("ebikes_available", "ebikesAvailable"),
                      ("docks_available", "docksAvailable")):
        if r.get(col) is not None:
            t.append((s, sp.up(prop), integer(r[col])))
    if r.get("is_renting") is not None:
        t.append((s, sp.up("isRenting"), boolean(r["is_renting"])))
    if r.get("reported_at"):
        t.append((s, P("dcterms:modified"), dt(r["reported_at"])))
    return t


def aq_station_triples(sp: Space, r: dict) -> list[Triple]:
    s = sp.aq_station(r["station_id"])
    t: list[Triple] = [
        (s, P("a"), sp.up("AirQualityStation")),
        (s, P("a"), P("sosa:Platform")),
        (s, P("schema:name"), Lit(r["name"])),
        (s, P("schema:identifier"), Lit(str(r["station_id"]))),
        (s, P("schema:containedInPlace"), IRI(BILBAO)),
        (s, P("dcterms:source"), IRI(AQ_SOURCE)),
        (s, P("dcterms:license"), IRI(CC_BY_4)),
        *_geometry(sp, s, r["lon"], r["lat"]),
    ]
    if r.get("municipality"):
        t.append((s, P("schema:addressLocality"), Lit(r["municipality"])))
    for pol, val_col, at_col in (("NO2", "no2", "no2_at"), ("PM10", "pm10", "pm10_at")):
        if r.get(val_col) is None or r.get(at_col) is None:
            continue
        o = sp.observation(r["station_id"], pol, r[at_col])
        t += [
            (s, sp.up("latestObservation"), o),
            (o, P("a"), P("sosa:Observation")),
            (o, P("sosa:observedProperty"), sp.up(pol)),
            (o, P("sosa:hasFeatureOfInterest"), s),
            (o, P("sosa:hasSimpleResult"), dec(r[val_col])),
            (o, P("sosa:resultTime"), dt(r[at_col])),
            (o, P("schema:unitText"), Lit("µg/m³")),
        ]
    return t


def poi_triples(sp: Space, r: dict) -> list[Triple]:
    s = sp.poi(r["poi_id"])
    names = r.get("names") or {}
    descs = r.get("descriptions") or {}
    t: list[Triple] = [
        (s, P("a"), sp.up("PointOfInterest")),
        (s, P("a"), P("schema:TouristAttraction")),
        (s, sp.up("category"), Lit(r["category"])),
        (s, P("schema:containedInPlace"), IRI(BILBAO)),
        *_geometry(sp, s, r["lon"], r["lat"]),
    ]
    if names:
        t += [(s, P("schema:name"), Lit(v, lang=k)) for k, v in sorted(names.items()) if v]
    else:
        t.append((s, P("schema:name"), Lit(r["name"])))
    if descs:
        t += [(s, P("schema:description"), Lit(v, lang=k)) for k, v in sorted(descs.items()) if v]
    elif r.get("description"):
        t.append((s, P("schema:description"), Lit(r["description"])))
    if str(r["poi_id"]).startswith("Q"):
        t += [
            (s, P("owl:sameAs"), IRI(PREFIXES["wd"] + r["poi_id"])),
            (s, P("dcterms:source"), IRI(WIKIDATA_SOURCE)),
            (s, P("dcterms:license"), IRI(CC0)),
        ]
    if r.get("image_url"):
        t.append((s, P("schema:image"), IRI(r["image_url"])))
    urls = r.get("wikipedia_urls") or ({"es": r["wikipedia_url"]} if r.get("wikipedia_url") else {})
    t += [(s, P("schema:subjectOf"), IRI(u)) for _, u in sorted(urls.items()) if u]
    return t


def vocabulary_triples(sp: Space) -> list[Triple]:
    """Our own terms, each with a label and how it relates to standard vocabularies."""
    cls = [
        ("BikeStation", "Bilbaobizi bike-sharing station", "schema:Place"),
        ("AirQualityStation", "Air-quality monitoring station", "sosa:Platform"),
        ("PointOfInterest", "Point of interest imported from Wikidata", "schema:TouristAttraction"),
    ]
    props = [
        ("capacity", "number of docks", "xsd:integer"),
        ("bikesAvailable", "bikes available now", "xsd:integer"),
        ("ebikesAvailable", "e-bikes available now", "xsd:integer"),
        ("docksAvailable", "free docks now", "xsd:integer"),
        ("isRenting", "station is renting bikes", "xsd:boolean"),
        ("category", "point-of-interest category", "xsd:string"),
        ("latestObservation", "latest hourly observation of the station", "sosa:Observation"),
    ]
    t: list[Triple] = []
    for name, label, parent in cls:
        c = sp.up(name)
        t += [(c, P("a"), P("rdfs:Class")), (c, P("rdfs:label"), Lit(label, lang="en")),
              (c, P("rdfs:subClassOf"), P(parent))]
    for name, label, rng in props:
        p = sp.up(name)
        t += [(p, P("a"), P("rdf:Property")), (p, P("rdfs:label"), Lit(label, lang="en")),
              (p, P("rdfs:range"), P(rng))]
    for pol, label in (("NO2", "Nitrogen dioxide (NO2), hourly mean"), ("PM10", "Particulate matter PM10, hourly mean")):
        o = sp.up(pol)
        t += [(o, P("a"), P("sosa:ObservableProperty")), (o, P("rdfs:label"), Lit(label, lang="en"))]
    return t


def dataset_triples(sp: Space, n_triples: int, modified: datetime, examples: list[IRI]) -> list[Triple]:
    d = sp.dataset()
    t: list[Triple] = [
        (d, P("a"), P("void:Dataset")),
        (d, P("dcterms:title"), Lit("UrbanPulse Bilbao open mobility data", lang="en")),
        (d, P("dcterms:title"), Lit("Datos abiertos de movilidad de UrbanPulse Bilbao", lang="es")),
        (d, P("dcterms:description"), Lit(
            "Bilbaobizi stations, air-quality stations with their latest NO2/PM10 observations and "
            "points of interest linked to Wikidata, as published by UrbanPulse Bilbao.", lang="en")),
        (d, P("dcterms:modified"), dt(modified)),
        (d, P("dcterms:license"), IRI(CC_BY_4)),
        (d, P("dcterms:source"), IRI(GBFS_SOURCE)),
        (d, P("dcterms:source"), IRI(AQ_SOURCE)),
        (d, P("dcterms:source"), IRI(WIKIDATA_SOURCE)),
        (d, P("void:dataDump"), IRI(sp.base + "dataset?format=ttl")),
        (d, P("void:triples"), integer(n_triples)),
        (d, P("void:uriSpace"), Lit(sp.base)),
    ]
    for ns in ("schema", "geo", "sosa", "dcterms", "owl"):
        t.append((d, P("void:vocabulary"), IRI(PREFIXES[ns])))
    t.append((d, P("void:vocabulary"), IRI(sp.vocab)))
    t += [(d, P("void:exampleResource"), e) for e in examples[:3]]
    return t


# ------------------------------------------------------------- serialisers
_PN_LOCAL = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*$")


def _compact(iri: str, prefixes: dict[str, str]) -> str | None:
    for p, ns in sorted(prefixes.items(), key=lambda kv: -len(kv[1])):
        if iri.startswith(ns):
            local = iri[len(ns):]
            if local == "" or _PN_LOCAL.match(local):
                return f"{p}:{local}"
    return None


def _ttl_iri(iri: str, prefixes: dict[str, str]) -> str:
    if iri == PREFIXES["rdf"] + "type":
        return "a"
    c = _compact(iri, prefixes)
    return c if c else "<" + iri.replace(">", "%3E").replace(" ", "%20") + ">"


def _ttl_escape(s: str) -> str:
    return (s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r"))


def _ttl_term(t: Term, prefixes: dict[str, str]) -> str:
    if isinstance(t, IRI):
        c = _compact(t.value, prefixes)
        return c if c else "<" + t.value.replace(">", "%3E").replace(" ", "%20") + ">"
    out = f'"{_ttl_escape(t.value)}"'
    if t.lang:
        return f"{out}@{t.lang}"
    if t.datatype and t.datatype != xsd("string"):
        return f"{out}^^{_ttl_term(IRI(t.datatype), prefixes)}"
    return out


def _grouped(triples: Iterable[Triple]) -> dict[str, dict[str, list[Term]]]:
    """subject → predicate → objects, keeping first-seen order and dropping duplicates."""
    out: dict[str, dict[str, list[Term]]] = {}
    for s, p, o in triples:
        objs = out.setdefault(s.value, {}).setdefault(p.value, [])
        if o not in objs:
            objs.append(o)
    return out


def to_turtle(triples: list[Triple], prefixes: dict[str, str]) -> str:
    used = _grouped(triples)
    lines = [f"@prefix {p}: <{ns}> ." for p, ns in prefixes.items()]
    lines.append("")
    for s, preds in used.items():
        parts = []
        for p, objs in preds.items():
            parts.append(f"{_ttl_iri(p, prefixes)} " + ", ".join(_ttl_term(o, prefixes) for o in objs))
        lines.append(_ttl_term(IRI(s), prefixes) + "\n    " + " ;\n    ".join(parts) + " .\n")
    return "\n".join(lines)


def _jsonld_value(o: Term, prefixes: dict[str, str]):
    if isinstance(o, IRI):
        return {"@id": _compact(o.value, prefixes) or o.value}
    if o.lang:
        return {"@value": o.value, "@language": o.lang}
    if o.datatype and o.datatype != xsd("string"):
        return {"@value": o.value, "@type": _compact(o.datatype, prefixes) or o.datatype}
    return o.value


def to_jsonld(triples: list[Triple], prefixes: dict[str, str]) -> dict:
    rdf_type = PREFIXES["rdf"] + "type"
    graph = []
    for s, preds in _grouped(triples).items():
        node: dict = {"@id": _compact(s, prefixes) or s}
        for p, objs in preds.items():
            if p == rdf_type:
                node["@type"] = [_compact(o.value, prefixes) or o.value for o in objs if isinstance(o, IRI)]
                continue
            key = _compact(p, prefixes) or p
            vals = [_jsonld_value(o, prefixes) for o in objs]
            node[key] = vals[0] if len(vals) == 1 else vals
        graph.append(node)
    return {"@context": dict(prefixes), "@graph": graph}


# --------------------------------------------------------- content negotiation
TURTLE = "text/turtle"
JSONLD = "application/ld+json"


def negotiate(accept: str | None, fmt: str | None) -> str:
    """?format=ttl|jsonld wins; otherwise the Accept header (Turtle only if preferred over JSON-LD)."""
    if fmt in ("ttl", "turtle"):
        return TURTLE
    if fmt in ("jsonld", "json-ld", "json"):
        return JSONLD
    best, best_q = JSONLD, -1.0
    for part in (accept or "").split(","):
        bits = [b.strip() for b in part.split(";")]
        mime = bits[0].lower()
        q = 1.0
        for b in bits[1:]:
            if b.startswith("q="):
                try:
                    q = float(b[2:])
                except ValueError:
                    q = 0.0
        if mime in (TURTLE, "application/x-turtle") and q > best_q:
            best, best_q = TURTLE, q
        elif mime in (JSONLD, "application/json", "*/*") and q > best_q:
            best, best_q = JSONLD, q
    return best


def render(triples: list[Triple], prefixes: dict[str, str], mime: str) -> str:
    if mime == TURTLE:
        return to_turtle(triples, prefixes)
    return json.dumps(to_jsonld(triples, prefixes), ensure_ascii=False, indent=2)
