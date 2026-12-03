"""INGESTION_RUN bookkeeping (data freshness monitoring)."""
from sqlalchemy import text

from ..db import transaction


def start(source: str) -> int:
    with transaction() as conn:
        return conn.execute(
            text("INSERT INTO ingestion_run (source) VALUES (:s) RETURNING id"), {"s": source}
        ).scalar_one()


def finish(run_id: int, status: str, records: int = 0, error: str | None = None) -> None:
    with transaction() as conn:
        conn.execute(
            text("""
                UPDATE ingestion_run
                SET finished_at = now(), status = :st, records = :n, error = :err
                WHERE id = :id
            """),
            {"id": run_id, "st": status, "n": records, "err": (error or None) and error[:2000]},
        )
