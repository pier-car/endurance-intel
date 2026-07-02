"""Dataset di esempio: 4 generazioni di cavalli arabi da endurance + risultati.

Serve a far girare l'INTERA catena (store -> analytics -> dashboard) senza rete,
per validare il valore del progetto prima di raccogliere dati reali. I nomi
sono ispirati a cavalli reali ma i dati sono inventati a scopo dimostrativo.
"""

from __future__ import annotations

import random
from pathlib import Path

from ..config import DEFAULT_DB_PATH
from ..core.models import Horse, RaceResult
from ..core.normalize import Status, normalize_status
from ..store import database as db

# (horse_id, name, birth_year, sex, sire_id, dam_id)
# Generazione 0 = fondatori (genitori sconosciuti).
_HORSES: list[tuple[str, str, int, str, str | None, str | None]] = [
    # --- Fondatori (G0) ---
    ("F001", "PADRE OMBRA", 2004, "M", None, None),
    ("F002", "PADRE LUCE", 2005, "M", None, None),
    ("F003", "MADRE STELLA", 2004, "F", None, None),
    ("F004", "MADRE LUNA", 2006, "F", None, None),
    ("F005", "MADRE ALBA", 2005, "F", None, None),
    ("F006", "PADRE VENTO", 2003, "M", None, None),
    # --- Generazione 1 ---
    ("G101", "GARDU PINTU", 2010, "M", "F001", "F003"),   # futuro stallone chiave
    ("G102", "MONTANARU", 2010, "M", "F002", "F004"),
    ("G103", "PRISCILLA DEI MORI", 2011, "F", "F006", "F005"),
    ("G104", "NURIBIA", 2011, "F", "F001", "F004"),        # cond. F001 con G101
    ("G105", "KADEAU", 2012, "M", "F002", "F003"),
    # --- Generazione 2 ---
    ("G201", "FORRESTH", 2015, "G", "G101", "G103"),
    ("G202", "ZETON", 2015, "M", "G102", "G104"),
    ("G203", "MORROW", 2016, "G", "G101", "G104"),         # G101 x G104 (F001 nonno doppio)
    ("G204", "JUMAA", 2016, "F", "G105", "G103"),
    ("G205", "CILIEGIO", 2015, "M", "G102", "G103"),
    ("G206", "DUCHESSA", 2016, "F", "G101", "G103"),       # full-sib di FORRESTH
    # --- Generazione 3 (prole recente, per test COI accoppiamenti) ---
    ("G301", "ELDOR", 2019, "M", "G201", "G204"),
    ("G302", "SANTOREGGIA", 2019, "F", "G202", "G206"),
    ("G303", "COLORADO", 2020, "G", "G203", "G204"),
    ("G304", "FELICIDAD", 2020, "F", "G205", "G206"),
]

_NAME_TO_ID = {name: hid for hid, name, *_ in _HORSES}


def _distance_profile(seed: int) -> list[float]:
    rnd = random.Random(seed)
    dists = []
    for _ in range(rnd.randint(4, 12)):
        dists.append(rnd.choice([90, 90, 120, 120, 160, 160, 160]))
    return dists


def _make_results(horse_id: str, quality: float, seed: int) -> list[RaceResult]:
    """Genera risultati coerenti con una 'qualita' del cavallo (0..1)."""
    rnd = random.Random(seed)
    results: list[RaceResult] = []
    year = 2018
    for i, dist in enumerate(_distance_profile(seed)):
        # probabilita' di finire cresce con la qualita', cala con la distanza
        p_finish = max(0.15, min(0.95, quality - (dist - 90) / 400))
        roll = rnd.random()
        if roll < p_finish:
            status = "Completed"
            speed = round(rnd.uniform(14, 22) * (0.8 + quality * 0.4), 1)
        elif roll < p_finish + (1 - p_finish) * 0.45:
            status = "Eliminated - Metabolic"
            speed = None
        elif roll < p_finish + (1 - p_finish) * 0.8:
            status = "Eliminated - Lameness (Gait)"
            speed = None
        else:
            status = "Retired - Rider Option"
            speed = None
        results.append(RaceResult(
            horse_id=horse_id, id_type="FISE",
            race_date=f"{year + (i // 3)}-{(i % 12) + 1:02d}-15",
            race_name=f"CEI {dist} - Prova {i + 1}",
            distance_km=float(dist),
            speed_kmh=speed,
            position=str(rnd.randint(1, 20)) if status == "Completed" else None,
            status_raw=status,
            status_norm=normalize_status(status),
        ))
    return results


# Qualita' intrinseca per cavallo -> determina la performance dei figli.
# GARDU PINTU (G101) e' un ottimo stallone; MONTANARU (G102) meno affidabile.
_QUALITY = {
    "G101": 0.85, "G102": 0.55, "G103": 0.78, "G104": 0.62, "G105": 0.70,
    "G201": 0.88, "G202": 0.58, "G203": 0.82, "G204": 0.72, "G205": 0.60,
    "G206": 0.80, "G301": 0.75, "G302": 0.68, "G303": 0.77, "G304": 0.71,
    "F001": 0.80, "F002": 0.50, "F003": 0.75, "F004": 0.60,
    "F005": 0.70, "F006": 0.65,
}


def load_sample(db_path: str | Path = DEFAULT_DB_PATH, *, reset: bool = True) -> dict:
    """Popola il DB con il dataset di esempio. Ritorna un riepilogo."""
    path = Path(db_path)
    if reset and path.exists() and str(path) != ":memory:":
        for suffix in ("", "-wal", "-shm"):
            p = Path(str(path) + suffix)
            if p.exists():
                p.unlink()
    db.init_db(db_path)
    conn = db.connect(db_path)
    n_horses = n_results = 0
    try:
        with db.transaction(conn):
            for hid, name, birth, sex, sire, dam in _HORSES:
                horse = Horse(
                    horse_id=hid, id_type="FISE", name=name,
                    birth_year=birth, sex=sex, breed="Arabo", country="ITA",
                    sire_id=sire, sire_id_type=("FISE" if sire else None),
                    sire_name=_id_name(sire),
                    dam_id=dam, dam_id_type=("FISE" if dam else None),
                    dam_name=_id_name(dam),
                    source_url="sample://dataset",
                )
                db.upsert_horse(conn, horse)
                n_horses += 1
            for i, (hid, name, birth, sex, sire, dam) in enumerate(_HORSES):
                if birth < 2015:
                    continue  # i fondatori/anziani senza storico gara qui
                for res in _make_results(hid, _QUALITY.get(hid, 0.6), seed=i + 1):
                    db.upsert_result(conn, res)
                    n_results += 1
    finally:
        conn.close()
    return {"horses": n_horses, "results": n_results, "db": str(path)}


def _id_name(hid: str | None) -> str | None:
    if not hid:
        return None
    for h, name, *_ in _HORSES:
        if h == hid:
            return name
    return None


def name_to_id(name: str) -> str | None:
    """Aiuta la CLI: converte un nome cavallo nel suo ID (case-insensitive)."""
    key = name.strip().upper()
    for hid, hname, *_ in _HORSES:
        if hname.upper() == key:
            return hid
    return None
