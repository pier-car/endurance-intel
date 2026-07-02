"""FASE 1 — Seed: popola la coda di lavoro con gli ID dei cavalli d'elite."""

from __future__ import annotations

import logging
from pathlib import Path

from ..config import DEFAULT_DB_PATH
from ..sources import get_source
from ..sources.base import HorseSource
from ..store import database as db

log = logging.getLogger("endurance.pipeline.seed")


def run_seed(
    source: HorseSource | None = None,
    source_name: str = "enduranceonline",
    db_path: str | Path = DEFAULT_DB_PATH,
) -> dict[str, int]:
    """Scopre gli ID iniziali dalla fonte e li accoda come PENDING."""
    db.init_db(db_path)
    stats = {"found": 0, "new": 0}
    conn = db.connect(db_path)
    owns_source = source is None
    if source is None:
        source = get_source(source_name)
        source.open()
    try:
        with db.transaction(conn):
            for horse_id, id_type in source.discover_ids():
                stats["found"] += 1
                if db.enqueue(conn, horse_id, id_type, source=source.name):
                    stats["new"] += 1
    finally:
        if owns_source:
            source.close()
        conn.close()
    log.info("Seed done — found=%d new=%d", stats["found"], stats["new"])
    return stats
