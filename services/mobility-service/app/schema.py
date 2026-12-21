"""Idempotent schema upgrades applied at start-up.

The SQL in infra/postgres/init only runs on an empty database volume. Tables added
after the first release are created here with IF NOT EXISTS, so existing
installations get them without resetting their data.
"""
import logging

from sqlalchemy import text

from .db import transaction

log = logging.getLogger("schema")

UPGRADES = [
    """
    CREATE TABLE IF NOT EXISTS poi (
        poi_id         varchar(64)  PRIMARY KEY,
        name           varchar(300) NOT NULL,
        description    text,
        category       varchar(20)  NOT NULL,
        geom           geometry(Point, 4326) NOT NULL,
        image_url      text,
        wikipedia_url  text,
        source         varchar(10)  NOT NULL DEFAULT 'wikidata',
        updated_at     timestamptz  NOT NULL DEFAULT now()
    )
    """,
    "CREATE INDEX IF NOT EXISTS poi_geom_gix ON poi USING GIST (geom)",
    # Multilingual labels (es/eu/en) from Wikidata
    "ALTER TABLE poi ADD COLUMN IF NOT EXISTS names jsonb",
    "ALTER TABLE poi ADD COLUMN IF NOT EXISTS descriptions jsonb",
    "ALTER TABLE poi ADD COLUMN IF NOT EXISTS wikipedia_urls jsonb",
    # Semantic search: L2-normalised sentence embedding, so the dot product is the cosine similarity
    "ALTER TABLE poi ADD COLUMN IF NOT EXISTS embedding real[]",
    "ALTER TABLE poi ADD COLUMN IF NOT EXISTS embedding_model varchar(120)",
    "ALTER TABLE poi ADD COLUMN IF NOT EXISTS embedding_text_hash char(64)",
]


def ensure_schema() -> None:
    try:
        with transaction() as conn:
            for ddl in UPGRADES:
                conn.execute(text(ddl))
        log.info("Schema up to date")
    except Exception:
        log.exception("Schema upgrade failed")
