"""Package analytics: il valore aggiunto (produttivita', COI, salute)."""

from __future__ import annotations

from .producers import producer_ranking, ProducerStats
from .inbreeding import coefficient_of_inbreeding, coi_for_mating
from .eliminations import elimination_patterns, bloodline_health

__all__ = [
    "producer_ranking", "ProducerStats",
    "coefficient_of_inbreeding", "coi_for_mating",
    "elimination_patterns", "bloodline_health",
]
