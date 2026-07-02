"""Package store: schema SQLite e accesso ai dati."""

from __future__ import annotations

from .database import (
    connect,
    init_db,
    transaction,
    enqueue,
    fetch_pending,
    mark_status,
    queue_counts,
    upsert_horse,
    get_horse,
    find_horses_by_name,
    all_horses,
    upsert_result,
    results_for,
    link_identities,
)

__all__ = [
    "connect", "init_db", "transaction", "enqueue", "fetch_pending",
    "mark_status", "queue_counts", "upsert_horse", "get_horse",
    "find_horses_by_name", "all_horses", "upsert_result", "results_for",
    "link_identities",
]
