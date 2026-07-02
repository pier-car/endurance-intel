"""FASE 2 — Pedigree: anagrafica + scoperta genealogica ricorsiva.

Per ogni ID PENDING recupera l'anagrafica e i genitori; i genitori con ID
valido vengono accodati come nuovi PENDING, abilitando la ricostruzione
ricorsiva dell'albero. Tutto in una singola transazione per ID (idempotenza).
"""

from __future__ import annotations

import logging
from pathlib import Path

from ..config import DEFAULT_DB_PATH
from ..sources import get_source
from ..sources.base import HorseSource
from ..store import database as db

log = logging.getLogger("endurance.pipeline.pedigree")


def _process_one(source: HorseSource, conn, horse_id: str, id_type: str) -> str:
    try:
        horse = source.fetch_horse(horse_id, id_type)
    except Exception as exc:
        log.error("Pedigree fallito %s/%s: %s", id_type, horse_id, exc)
        with db.transaction(conn):
            db.mark_status(conn, horse_id, id_type, "FAILED", error=str(exc)[:500])
        return "FAILED"

    with db.transaction(conn):
        db.upsert_horse(conn, horse)
        for pid, ptype in ((horse.sire_id, horse.sire_id_type),
                           (horse.dam_id, horse.dam_id_type)):
            if pid and ptype in ("FISE", "FEI"):
                db.enqueue(conn, pid, ptype, source=horse.source_url)
        db.mark_status(conn, horse_id, id_type, "COMPLETED")
    return "COMPLETED"


def run_pedigree(
    source: HorseSource | None = None,
    source_name: str = "enduranceonline",
    db_path: str | Path = DEFAULT_DB_PATH,
    max_iterations: int = 50,
    batch_size: int = 200,
) -> dict[str, int]:
    db.init_db(db_path)
    stats = {"completed": 0, "failed": 0, "iterations": 0}
    conn = db.connect(db_path)
    owns_source = source is None
    if source is None:
        source = get_source(source_name)
        source.open()
    try:
        for _ in range(max_iterations):
            pending = db.fetch_pending(conn, limit=batch_size)
            if not pending:
                break
            stats["iterations"] += 1
            for row in pending:
                status = _process_one(source, conn, row["horse_id"], row["id_type"])
                stats["completed" if status == "COMPLETED" else "failed"] += 1
    finally:
        if owns_source:
            source.close()
        conn.close()
    log.info("Pedigree done — iterations=%d completed=%d failed=%d",
             stats["iterations"], stats["completed"], stats["failed"])
    return stats
