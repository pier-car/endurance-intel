"""Analisi salute: pattern di eliminazioni, anche per linea di sangue.

Distinguere le eliminazioni *metaboliche* da quelle per *zoppia (GAIT)* per
linea paterna aiuta l'allevatore a evitare accoppiamenti a rischio.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from ..config import DEFAULT_DB_PATH
from ..core.normalize import Status
from ..store import database as db


def elimination_patterns(db_path: str | Path = DEFAULT_DB_PATH) -> dict:
    """Distribuzione globale degli esiti gara (conteggi e percentuali)."""
    conn = db.connect(db_path)
    try:
        rows = conn.execute(
            "SELECT status_norm AS s, COUNT(*) AS n FROM race_results "
            "GROUP BY status_norm"
        ).fetchall()
    finally:
        conn.close()
    counts = {s: 0 for s in Status.ALL}
    for r in rows:
        counts[r["s"] or Status.UNKNOWN] = counts.get(r["s"] or Status.UNKNOWN, 0) + r["n"]
    total = sum(counts.values())
    pct = {k: (round(v / total, 3) if total else 0.0) for k, v in counts.items()}
    return {"counts": counts, "pct": pct, "total": total}


def bloodline_health(
    role: str = "sire",
    min_starts: int = 3,
    db_path: str | Path = DEFAULT_DB_PATH,
) -> list[dict]:
    """Salute della prole per linea (sire/dam): tassi metabolic e GAIT.

    Restituisce, per ciascun riproduttore con almeno ``min_starts`` partenze
    complessive della prole, le percentuali di eliminazioni per tipo.
    """
    id_col = f"{role}_id"
    name_col = f"{role}_name"
    conn = db.connect(db_path)
    try:
        rows = conn.execute(
            f"""
            SELECT h.{id_col} AS pid, h.{name_col} AS pname,
                   r.status_norm AS status, r.distance_km AS dist
              FROM horses h
              JOIN race_results r
                ON r.horse_id = h.horse_id AND r.id_type = h.id_type
             WHERE h.{id_col} IS NOT NULL AND h.{id_col} != ''
            """
        ).fetchall()
    finally:
        conn.close()

    agg: dict[str, dict] = {}
    for r in rows:
        g = agg.setdefault(r["pid"], {
            "name": r["pname"], "total": 0, "finish": 0,
            "metabolic": 0, "gait": 0, "other": 0,
        })
        if not g["name"] and r["pname"]:
            g["name"] = r["pname"]
        g["total"] += 1
        status = r["status"]
        if status == Status.FINISHER:
            g["finish"] += 1
        elif status == Status.METABOLIC:
            g["metabolic"] += 1
        elif status == Status.GAIT:
            g["gait"] += 1
        elif status in (Status.RETIRED, Status.OTHER_ELIM):
            g["other"] += 1

    out: list[dict] = []
    for pid, g in agg.items():
        total = g["total"]
        if total < min_starts:
            continue
        out.append({
            "parent_id": pid,
            "parent_name": g["name"],
            "role": role,
            "total_starts": total,
            "finish_rate": round(g["finish"] / total, 3),
            "metabolic_rate": round(g["metabolic"] / total, 3),
            "gait_rate": round(g["gait"] / total, 3),
            "other_elim_rate": round(g["other"] / total, 3),
        })
    out.sort(key=lambda d: (d["metabolic_rate"] + d["gait_rate"]))
    return out
