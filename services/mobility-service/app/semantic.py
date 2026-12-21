"""Semantic search over the Wikidata points of interest.

Each POI becomes a short multilingual text (names, descriptions and category in
Spanish, Basque and English). A local multilingual sentence-embedding model
(fastembed / ONNX, no API key, no data leaves the server) turns it into a
384-dimension vector, L2-normalised and stored in PostgreSQL (`poi.embedding real[]`).
A query is embedded the same way and ranked by cosine similarity, computed in SQL
as the dot product of the two normalised vectors.

If the model cannot be loaded (no network on first start, low memory…), search falls
back to plain text matching and says so in the response (`mode: "text"`).
"""
from __future__ import annotations

import hashlib
import logging
import math
import threading
import time

log = logging.getLogger("semantic")

CATEGORY_LABELS: dict[str, dict[str, str]] = {
    "museum": {"es": "museo", "eu": "museoa", "en": "museum"},
    "monument": {"es": "monumento", "eu": "monumentua", "en": "monument"},
    "culture": {"es": "cultura, teatro, centro cultural", "eu": "kultura, antzokia", "en": "culture, theatre, arts centre"},
    "religious": {"es": "iglesia, templo religioso", "eu": "eliza", "en": "church, religious building"},
    "bridge": {"es": "puente sobre la ría", "eu": "zubia", "en": "bridge over the river"},
    "park": {"es": "parque, zona verde tranquila", "eu": "parkea, berdegunea", "en": "park, quiet green space"},
    "square": {"es": "plaza", "eu": "plaza", "en": "square"},
    "sport": {"es": "estadio, deporte", "eu": "kirol zelaia", "en": "stadium, sport"},
    "attraction": {"es": "atracción turística", "eu": "erakargarri turistikoa", "en": "tourist attraction"},
}


# ------------------------------------------------------------- pure helpers
def poi_text(row: dict) -> str:
    """The text we embed for a POI (multilingual on purpose: queries can be in any of the 3 languages)."""
    parts: list[str] = []
    names = row.get("names") or {}
    descs = row.get("descriptions") or {}
    seen: set[str] = set()
    for value in [row.get("name"), *names.values()]:
        if value and value not in seen:
            seen.add(value)
            parts.append(value)
    for value in [row.get("description"), *descs.values()]:
        if value and value not in seen:
            seen.add(value)
            parts.append(value)
    cat = CATEGORY_LABELS.get(row.get("category") or "", {})
    parts += [v for v in cat.values() if v]
    return ". ".join(parts)


def text_hash(s: str, model: str) -> str:
    return hashlib.sha256(f"{model}\n{s}".encode()).hexdigest()


def normalise(v) -> list[float]:
    v = [float(x) for x in v]
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v] if n > 0 else v


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(normalise(a), normalise(b)))


# ---------------------------------------------------------------- the model
_lock = threading.Lock()
_model = None
_error: str | None = None
_error_at = 0.0
RETRY_AFTER_S = 600


def get_settings():  # imported lazily: keeps the pure helpers importable without the web stack
    from .config import get_settings as _gs

    return _gs()


def text(sql: str):
    from sqlalchemy import text as _text

    return _text(sql)


def model_status() -> dict:
    s = get_settings()
    return {"enabled": s.semantic_enabled, "model": s.semantic_model, "loaded": _model is not None, "error": _error}


def _get_model():
    """Load the embedding model once; after a failure, retry at most every 10 minutes."""
    global _model, _error, _error_at
    s = get_settings()
    if not s.semantic_enabled:
        raise RuntimeError("semantic search disabled (SEMANTIC_ENABLED=false)")
    if _model is not None:
        return _model
    if _error and time.monotonic() - _error_at < RETRY_AFTER_S:
        raise RuntimeError(_error)
    with _lock:
        if _model is None:
            try:
                from fastembed import TextEmbedding

                _model = TextEmbedding(model_name=s.semantic_model, cache_dir=s.semantic_cache_dir)
                _error = None
                log.info("Embedding model loaded: %s", s.semantic_model)
            except Exception as exc:  # import error, download error, unsupported model…
                _error, _error_at = f"{type(exc).__name__}: {exc}", time.monotonic()
                log.warning("Embedding model unavailable: %s", _error)
                raise RuntimeError(_error) from exc
    return _model


def embed(texts: list[str]) -> list[list[float]]:
    return [normalise(v) for v in _get_model().embed(texts)]


# ------------------------------------------------------------------ storage
def embed_pending(batch: int = 64) -> int:
    """(Re)compute vectors for POIs whose text or model changed. Returns how many were updated."""
    from .db import transaction

    s = get_settings()
    with transaction() as conn:
        rows = [dict(r._mapping) for r in conn.execute(text(
            "SELECT poi_id, name, description, category, names, descriptions, embedding_text_hash, embedding_model "
            "FROM poi"))]
    todo = []
    for r in rows:
        t = poi_text(r)
        h = text_hash(t, s.semantic_model)
        if r["embedding_text_hash"] != h:
            todo.append((r["poi_id"], t, h))
    if not todo:
        return 0
    done = 0
    for i in range(0, len(todo), batch):
        chunk = todo[i:i + batch]
        vectors = embed([t for _, t, _ in chunk])
        with transaction() as conn:
            conn.execute(text("""
                UPDATE poi SET embedding = CAST(:v AS real[]), embedding_model = :m, embedding_text_hash = :h
                WHERE poi_id = :id
            """), [{"v": v, "m": s.semantic_model, "h": h, "id": pid} for (pid, _, h), v in zip(chunk, vectors)])
        done += len(chunk)
    log.info("Embedded %d points of interest", done)
    return done


_POI_COLS = """p.poi_id, p.name, p.description, p.category, p.image_url, p.wikipedia_url, p.source,
               p.names, p.descriptions, p.wikipedia_urls, ST_X(p.geom) AS lon, ST_Y(p.geom) AS lat"""


def search(conn, query: str, limit: int = 10) -> tuple[list[dict], str]:
    """Returns (rows with a `score` in 0..1, mode). mode = 'semantic' or 'text' (fallback)."""
    try:
        (qv,) = embed([query])
        rows = conn.execute(text(f"""
            SELECT {_POI_COLS},
                   (SELECT sum(a * b) FROM unnest(p.embedding, CAST(:q AS real[])) AS t(a, b)) AS score
            FROM poi p
            WHERE p.embedding IS NOT NULL
            ORDER BY score DESC
            LIMIT :lim
        """), {"q": qv, "lim": limit}).all()
        if rows:
            return [{**dict(r._mapping), "score": round(max(0.0, float(r.score)), 3)} for r in rows], "semantic"
    except RuntimeError:
        pass  # model unavailable → text search below
    like = f"%{query.strip().lower()}%"
    rows = conn.execute(text(f"""
        SELECT {_POI_COLS}, 1.0 AS score FROM poi p
        WHERE lower(p.name) LIKE :q OR lower(coalesce(p.description, '')) LIKE :q
           OR lower(coalesce(p.names::text, '')) LIKE :q OR lower(coalesce(p.descriptions::text, '')) LIKE :q
           OR p.category = :raw
        ORDER BY p.name LIMIT :lim
    """), {"q": like, "raw": query.strip().lower(), "lim": limit}).all()
    return [{**dict(r._mapping), "score": None} for r in rows], "text"
