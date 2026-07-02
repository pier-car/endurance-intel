"""Interfaccia comune per le fonti dati (Endurance Online, FEI, ANICA, ...).

Ogni fonte implementa la stessa interfaccia cosi' che pipeline e analisi non
dipendano dai dettagli del singolo sito.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Iterable

from ..core.models import Horse, RaceResult


class HorseSource(ABC):
    """Contratto di una fonte dati sui cavalli."""

    #: nome breve identificativo della fonte (es. 'enduranceonline')
    name: str = "base"

    @abstractmethod
    def discover_ids(self) -> Iterable[tuple[str, str]]:
        """Restituisce coppie ``(horse_id, id_type)`` da cui partire (seed)."""
        raise NotImplementedError

    @abstractmethod
    def fetch_horse(self, horse_id: str, id_type: str) -> Horse:
        """Recupera l'anagrafica + i riferimenti ai genitori di un cavallo."""
        raise NotImplementedError

    @abstractmethod
    def fetch_results(self, horse_id: str, id_type: str) -> list[RaceResult]:
        """Recupera i risultati gara di un cavallo."""
        raise NotImplementedError

    # ciclo di vita opzionale (per fonti che aprono un browser)
    def open(self) -> None:  # noqa: D401
        """Inizializza risorse (default: no-op)."""

    def close(self) -> None:
        """Rilascia risorse (default: no-op)."""

    def __enter__(self) -> "HorseSource":
        self.open()
        return self

    def __exit__(self, *exc) -> None:
        self.close()
