"""Accesso al database SQLite: connessione, schema, upsert e query.

Usa solo la stdlib (``sqlite3``) cosi' il cuore del progetto e le analisi
funzionano senza dipendenze pesanti. Modalita' WAL per buone prestazioni.
"""

from __future__ import annotations

import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable, Iterator, Optional

from ..config import DEFAULT_DB_PATH, ensure_data_dir
from ..core.identity import alias_key
from ..core.models import Horse, RaceResult

_SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def connect(db_path: str | Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Apre una connessione SQLite (autocommit, row dict-like, WAL)."""
    path = Path(db_path)
    if path != Path(":memory:"):
        ensure_data_dir()
    conn = sqlite3.connect(str(path), timeout=30.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    return conn


def init_db(db_path: str | Path = DEFAULT_DB_PATH) -> None:
    """Crea le tabelle se non esistono."""
    schema = _SCHEMA_PATH.read_text(encoding="utf-8")
    conn = connect(db_path)
    try:
        conn.executescript(schema)
    finally:
        conn.close()


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Transazione esplicita (isolation_level=None -> BEGIN/COMMIT manuali)."""
    conn.execute("BEGIN")
    try:
        yield conn
    except Exception:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


# --- Coda di lavoro -------------------------------------------------------- #
def enqueue(conn: sqlite3.Connection, horse_id: str, id_type: str,
            source: Optional[str] = None) -> bool:
    """Inserisce un ID in coda se nuovo. True se aggiunto ora."""
    cur = conn.execute(
        "INSERT OR IGNORE INTO work_queue (horse_id, id_type, status, source) "
        "VALUES (?, ?, 'PENDING', ?)",
        (horse_id, id_type, source),
    )
    return cur.rowcount > 0


def fetch_pending(conn: sqlite3.Connection,
                  limit: Optional[int] = None) -> list[sqlite3.Row]:
    """Righe in stato PENDING (opzionalmente limitate)."""
    if limit is None:
        return conn.execute(
            "SELECT horse_id, id_type FROM work_queue WHERE status = 'PENDING'"
        ).fetchall()
    return conn.execute(
        "SELECT horse_id, id_type FROM work_queue "
        "WHERE status = 'PENDING' LIMIT ?",
        (int(limit),),
    ).fetchall()


def mark_status(conn: sqlite3.Connection, horse_id: str, id_type: str,
                status: str, error: Optional[str] = None) -> None:
    """Aggiorna lo stato in coda. Chiamare dentro una transazione."""
    conn.execute(
        "UPDATE work_queue SET status = ?, error = ?, attempts = attempts + 1, "
        "updated_at = datetime('now') WHERE horse_id = ? AND id_type = ?",
        (status, error, horse_id, id_type),
    )


def queue_counts(conn: sqlite3.Connection) -> dict[str, int]:
    rows = conn.execute(
        "SELECT status, COUNT(*) AS n FROM work_queue GROUP BY status"
    ).fetchall()
    return {r["status"]: r["n"] for r in rows}


# --- Anagrafica ------------------------------------------------------------ #
def upsert_horse(conn: sqlite3.Connection, horse: Horse) -> None:
    """Inserisce/aggiorna un cavallo e registra i suoi alias di identita'."""
    conn.execute(
        """
        INSERT OR REPLACE INTO horses (
            horse_id, id_type, name, birth_year, sex, breed, country,
            sire_id, sire_id_type, sire_name,
            dam_id, dam_id_type, dam_name,
            source_url, fetched_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
        """,
        (
            horse.horse_id, horse.id_type, horse.name, horse.birth_year,
            horse.sex, horse.breed, horse.country,
            horse.sire_id, horse.sire_id_type, horse.sire_name,
            horse.dam_id, horse.dam_id_type, horse.dam_name,
            horse.source_url,
        ),
    )
    _register_identity(conn, horse.horse_id, horse.id_type)


def get_horse(conn: sqlite3.Connection, horse_id: str,
              id_type: str) -> Optional[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM horses WHERE horse_id = ? AND id_type = ?",
        (horse_id, id_type),
    ).fetchone()


def find_horses_by_name(conn: sqlite3.Connection, name: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM horses WHERE UPPER(name) = UPPER(?)", (name,)
    ).fetchall()


def all_horses(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM horses").fetchall()


# --- Risultati ------------------------------------------------------------- #
def upsert_result(conn: sqlite3.Connection, result: RaceResult) -> None:
    conn.execute(
        """
        INSERT OR REPLACE INTO race_results (
            horse_id, id_type, race_date, race_name, distance_km, speed_kmh,
            position, status_raw, status_norm, source_url, fetched_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
        """,
        (
            result.horse_id, result.id_type, result.race_date or "",
            result.race_name or "", result.distance_km, result.speed_kmh,
            result.position, result.status_raw, result.status_norm,
            result.source_url,
        ),
    )


def results_for(conn: sqlite3.Connection, horse_id: str,
                id_type: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM race_results WHERE horse_id = ? AND id_type = ?",
        (horse_id, id_type),
    ).fetchall()


# --- Identita' ------------------------------------------------------------- #
def _register_identity(conn: sqlite3.Connection, horse_id: str,
                       id_type: str) -> str:
    key = alias_key(horse_id, id_type)
    row = conn.execute(
        "SELECT internal_id FROM horse_identity WHERE alias_key = ?", (key,)
    ).fetchone()
    if row:
        return row["internal_id"]
    internal = uuid.uuid4().hex
    conn.execute(
        "INSERT OR IGNORE INTO horse_identity (alias_key, internal_id) "
        "VALUES (?, ?)",
        (key, internal),
    )
    return internal


def link_identities(conn: sqlite3.Connection, aliases: Iterable[tuple[str, str]]) -> str:
    """Collega piu' alias (horse_id, id_type) allo stesso UUID interno.

    Se qualcuno degli alias e' gia' noto, riusa il suo internal_id.
    """
    keys = [alias_key(h, t) for h, t in aliases]
    existing = conn.execute(
        f"SELECT internal_id FROM horse_identity "
        f"WHERE alias_key IN ({','.join('?' * len(keys))}) LIMIT 1",
        keys,
    ).fetchone()
    internal = existing["internal_id"] if existing else uuid.uuid4().hex
    for key in keys:
        conn.execute(
            "INSERT OR REPLACE INTO horse_identity (alias_key, internal_id) "
            "VALUES (?, ?)",
            (key, internal),
        )
    return internal
