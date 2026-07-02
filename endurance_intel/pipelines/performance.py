"""FASE 3 — Performance: risultati gara per ogni cavallo in anagrafica."""

from __future__ import annotations

import logging
from pathlib import Path

from ..config import DEFAULT_DB_PATH
from ..sources import get_source
from ..sources.base import HorseSource
from ..store import database as db

log = logging.getLogger("endurance.pipeline.performance")


def run_performance(
    source: HorseSource | None = None,
    source_name: str = "enduranceonline",
    db_path: str | Path = DEFAULT_DB_PATH,
    limit: int | None = None,
) -> dict[str, int]:
    """Scarica i risultati per i cavalli gia' presenti in ``horses``."""
    db.init_db(db_path)
    stats = {"horses": 0, "results": 0, "failed": 0}
    conn = db.connect(db_path)
    owns_source = source is None
    if source is None:
        source = get_source(source_name)
        source.open()
    try:
        horses = db.all_horses(conn)
        if limit is not None:
            horses = horses[:limit]
        for h in horses:
            stats["horses"] += 1
            try:
                results = source.fetch_results(h["horse_id"], h["id_type"])
            except Exception as exc:
                log.error("Results falliti %s/%s: %s",
                          h["id_type"], h["horse_id"], exc)
                stats["failed"] += 1
                continue
            with db.transaction(conn):
                for r in results:
                    db.upsert_result(conn, r)
                    stats["results"] += 1
    finally:
        if owns_source:
            source.close()
        conn.close()
    log.info("Performance done — horses=%d results=%d failed=%d",
             stats["horses"], stats["results"], stats["failed"])
    return stats
