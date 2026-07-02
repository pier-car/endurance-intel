"""Produttivita' dei riproduttori: quali stalloni/fattrici generano figli forti.

Metrica chiave (che nessuno pubblica): non "chi ha vinto", ma la qualita'
AGGREGATA della prole — tasso di finisher, attitudine alle lunghe distanze,
velocita' media, incidenza di eliminazioni.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Optional

from ..config import DEFAULT_DB_PATH
from ..core.normalize import Status
from ..store import database as db

Parent = Literal["sire", "dam"]


@dataclass(slots=True)
class ProducerStats:
    parent_id: Optional[str]
    parent_name: Optional[str]
    role: Parent
    n_offspring: int
    n_offspring_raced: int
    total_starts: int
    finish_rate: float           # % gare completate dai figli
    long_distance_starts: int    # partenze >=120 km
    long_distance_finish_rate: float
    avg_speed_kmh: Optional[float]
    metabolic_rate: float        # % eliminazioni metaboliche sulle gare
    gait_rate: float             # % eliminazioni per zoppia sulle gare

    def as_dict(self) -> dict:
        return {
            "parent_id": self.parent_id,
            "parent_name": self.parent_name,
            "role": self.role,
            "n_offspring": self.n_offspring,
            "n_offspring_raced": self.n_offspring_raced,
            "total_starts": self.total_starts,
            "finish_rate": round(self.finish_rate, 3),
            "long_distance_starts": self.long_distance_starts,
            "long_distance_finish_rate": round(self.long_distance_finish_rate, 3),
            "avg_speed_kmh": round(self.avg_speed_kmh, 2) if self.avg_speed_kmh else None,
            "metabolic_rate": round(self.metabolic_rate, 3),
            "gait_rate": round(self.gait_rate, 3),
        }


def _safe_ratio(num: int, den: int) -> float:
    return (num / den) if den else 0.0


def producer_ranking(
    role: Parent = "sire",
    min_offspring: int = 2,
    long_distance_km: float = 120.0,
    db_path: str | Path = DEFAULT_DB_PATH,
    order_by: str = "long_distance_finish_rate",
) -> list[ProducerStats]:
    """Classifica i riproduttori (``sire`` o ``dam``) per qualita' della prole.

    Raggruppa i cavalli per genitore, unisce i risultati gara della prole e
    calcola le metriche aggregate. Filtra chi ha meno di ``min_offspring`` figli.
    """
    id_col = f"{role}_id"
    name_col = f"{role}_name"
    conn = db.connect(db_path)
    try:
        # figli per genitore
        offspring_rows = conn.execute(
            f"""
            SELECT {id_col} AS pid, {name_col} AS pname,
                   horse_id, id_type
              FROM horses
             WHERE {id_col} IS NOT NULL AND {id_col} != ''
            """
        ).fetchall()

        groups: dict[str, dict] = {}
        for r in offspring_rows:
            pid = r["pid"]
            g = groups.setdefault(pid, {"name": r["pname"], "children": []})
            if not g["name"] and r["pname"]:
                g["name"] = r["pname"]
            g["children"].append((r["horse_id"], r["id_type"]))

        stats: list[ProducerStats] = []
        for pid, g in groups.items():
            children = g["children"]
            if len(children) < min_offspring:
                continue
            total = finishers = ld_starts = ld_finishers = 0
            metabolic = gait = raced_children = 0
            speed_sum = 0.0
            speed_n = 0
            for hid, htype in children:
                child_results = db.results_for(conn, hid, htype)
                if child_results:
                    raced_children += 1
                for res in child_results:
                    total += 1
                    status = res["status_norm"]
                    dist = res["distance_km"] or 0
                    if status == Status.FINISHER:
                        finishers += 1
                    elif status == Status.METABOLIC:
                        metabolic += 1
                    elif status == Status.GAIT:
                        gait += 1
                    if dist >= long_distance_km:
                        ld_starts += 1
                        if status == Status.FINISHER:
                            ld_finishers += 1
                    if res["speed_kmh"]:
                        speed_sum += res["speed_kmh"]
                        speed_n += 1

            stats.append(ProducerStats(
                parent_id=pid,
                parent_name=g["name"],
                role=role,
                n_offspring=len(children),
                n_offspring_raced=raced_children,
                total_starts=total,
                finish_rate=_safe_ratio(finishers, total),
                long_distance_starts=ld_starts,
                long_distance_finish_rate=_safe_ratio(ld_finishers, ld_starts),
                avg_speed_kmh=(speed_sum / speed_n) if speed_n else None,
                metabolic_rate=_safe_ratio(metabolic, total),
                gait_rate=_safe_ratio(gait, total),
            ))
    finally:
        conn.close()

    def sort_key(s: ProducerStats):
        return getattr(s, order_by, s.finish_rate)

    stats.sort(key=sort_key, reverse=True)
    return stats
