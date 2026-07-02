"""Modelli dati del dominio endurance (dataclass semplici, serializzabili)."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass(slots=True)
class Horse:
    """Anagrafica di un cavallo.

    ``horse_id`` e ``id_type`` (FISE/FEI) identificano il record presso la
    fonte; ``sire``/``dam`` sono i riferimenti ai genitori (quando noti).
    """

    horse_id: str
    id_type: str  # 'FISE' | 'FEI' | 'INTERNAL'
    name: Optional[str] = None
    birth_year: Optional[int] = None
    sex: Optional[str] = None  # 'M' | 'F' | 'G' (gelding/castrone) | None
    breed: Optional[str] = None
    country: Optional[str] = None
    sire_id: Optional[str] = None
    sire_id_type: Optional[str] = None
    sire_name: Optional[str] = None
    dam_id: Optional[str] = None
    dam_id_type: Optional[str] = None
    dam_name: Optional[str] = None
    source_url: Optional[str] = None

    @property
    def key(self) -> tuple[str, str]:
        return (self.horse_id, self.id_type)

    def to_row(self) -> dict:
        return asdict(self)


@dataclass(slots=True)
class RaceResult:
    """Un risultato di gara per un cavallo."""

    horse_id: str
    id_type: str
    race_date: Optional[str] = None  # ISO 'YYYY-MM-DD'
    race_name: Optional[str] = None
    distance_km: Optional[float] = None
    speed_kmh: Optional[float] = None
    position: Optional[str] = None
    status_raw: Optional[str] = None
    status_norm: Optional[str] = None  # vedi core.normalize.Status
    source_url: Optional[str] = None

    def to_row(self) -> dict:
        return asdict(self)


@dataclass(slots=True)
class QueueItem:
    """Elemento della coda di lavoro per lo scraping ricorsivo."""

    horse_id: str
    id_type: str
    status: str = "PENDING"  # PENDING | IN_PROGRESS | COMPLETED | FAILED
    source: Optional[str] = None
    error: Optional[str] = None
    attempts: int = 0


@dataclass(slots=True)
class PedigreeNode:
    """Nodo dell'albero genealogico usato dal calcolo del COI."""

    horse_id: str
    id_type: str
    name: Optional[str] = None
    sire: Optional["PedigreeNode"] = None
    dam: Optional["PedigreeNode"] = None
    ancestors_seen: set = field(default_factory=set)
