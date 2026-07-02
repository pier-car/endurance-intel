"""Import di una genealogia ANICA (PDF) nel database."""

from __future__ import annotations

import logging
from pathlib import Path

from ..config import DEFAULT_DB_PATH
from ..sources.anica_pdf import parse_pedigree_pdf
from ..store import database as db

log = logging.getLogger("endurance.pipeline.anica")


def import_anica_pdf(
    pdf_path: str | Path, db_path: str | Path = DEFAULT_DB_PATH
) -> dict:
    """Importa gli antenati dal PDF ANICA nella tabella ``horses``."""
    db.init_db(db_path)
    horses = parse_pedigree_pdf(pdf_path)
    conn = db.connect(db_path)
    n = 0
    try:
        with db.transaction(conn):
            for horse in horses:
                db.upsert_horse(conn, horse)
                n += 1
    finally:
        conn.close()
    subject = horses[0].name if horses else None
    log.info("ANICA import: %d cavalli da %s (soggetto: %s)", n, pdf_path, subject)
    return {"imported": n, "subject": subject, "pdf": str(pdf_path)}
