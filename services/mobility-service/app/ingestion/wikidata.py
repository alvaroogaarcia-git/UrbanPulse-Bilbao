"""Points of interest from Wikidata (Web of Data) via its public SPARQL endpoint.

Runs at start-up and once a day. Data: CC0 (Wikidata); images from Wikimedia
Commons (license per file, linked from the popup).
"""
import json
import logging

import httpx
from sqlalchemy import text

from ..config import get_settings
from ..db import transaction
from ..geo import in_area
from . import runlog
from .mock_data import MOCK_POIS
from .parsers import PoiInfo, parse_wikidata_pois, wikidata_sparql_query

log = logging.getLogger("ingestion.wikidata")

_UPSERT = text("""
    INSERT INTO poi (poi_id, name, description, category, geom, image_url, wikipedia_url, source, updated_at,
                     names, descriptions, wikipedia_urls)
    VALUES (:poi_id, :name, :description, :category, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326),
            :image_url, :wikipedia_url, :source, now(),
            CAST(:names AS jsonb), CAST(:descriptions AS jsonb), CAST(:wikipedia_urls AS jsonb))
    ON CONFLICT (poi_id) DO UPDATE
       SET name = EXCLUDED.name, description = EXCLUDED.description, category = EXCLUDED.category,
           geom = EXCLUDED.geom, image_url = EXCLUDED.image_url, wikipedia_url = EXCLUDED.wikipedia_url,
           source = EXCLUDED.source, updated_at = now(), names = EXCLUDED.names,
           descriptions = EXCLUDED.descriptions, wikipedia_urls = EXCLUDED.wikipedia_urls
""")


def fetch_live() -> list[PoiInfo]:
    s = get_settings()
    resp = httpx.post(
        s.wikidata_sparql_url,
        data={"query": wikidata_sparql_query(s.wikidata_city_qid)},
        headers={
            "Accept": "application/sparql-results+json",
            # Wikimedia requires an identifying User-Agent for API clients
            "User-Agent": "UrbanPulseBilbao/0.1 (university project; https://github.com/alvaroogaarcia-git/UrbanPulse-Bilbao)",
        },
        timeout=60.0,
    )
    resp.raise_for_status()
    pois = [p for p in parse_wikidata_pois(resp.json()) if in_area(p.lon, p.lat, s.service_area)]
    if not pois:
        raise RuntimeError("Wikidata returned no points of interest inside the service area")
    return pois


def _store(pois: list[PoiInfo], source: str) -> int:
    with transaction() as conn:
        conn.execute(_UPSERT, [{**p.__dict__, "source": source,
                                **{k: json.dumps(getattr(p, k)) if getattr(p, k) else None
                                   for k in ("names", "descriptions", "wikipedia_urls")}} for p in pois])
        if source == "wikidata":
            # Live data replaces the demo set and items that disappeared from Wikidata
            conn.execute(text("DELETE FROM poi WHERE source = 'demo' OR (source = 'wikidata' AND NOT (poi_id = ANY(:ids)))"),
                         {"ids": [p.poi_id for p in pois]})
    return len(pois)


def run() -> None:
    s = get_settings()
    if not s.wikidata_enabled:
        _embed_after()
        return
    run_id = runlog.start("wikidata")
    try:
        n = _store(fetch_live(), "wikidata")
        runlog.finish(run_id, "ok", n)
        log.info("Wikidata: %d points of interest", n)
    except Exception as exc:
        log.warning("Wikidata ingestion failed: %s", exc)
        with transaction() as conn:
            empty = conn.execute(text("SELECT count(*) FROM poi")).scalar_one() == 0
        if empty:
            runlog.finish(run_id, "fallback", _store(MOCK_POIS, "demo"), error=str(exc))
        else:
            runlog.finish(run_id, "error", 0, error=str(exc))
    _embed_after()


def _embed_after() -> None:
    """Refresh the semantic-search vectors of new or changed POIs (never fails the ingestion)."""
    try:
        from ..semantic import embed_pending

        embed_pending()
    except Exception as exc:  # model not available, etc.
        log.warning("POI embeddings skipped: %s", exc)
