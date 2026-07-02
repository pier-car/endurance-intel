"""Esegue l'intera pipeline (seed -> pedigree -> performance) con una fonte."""

from __future__ import annotations

import logging
from pathlib import Path

from ..config import DEFAULT_DB_PATH
from ..sources import get_source
from .seed import run_seed
from .pedigree import run_pedigree
from .performance import run_performance

log = logging.getLogger("endurance.pipeline.all")


def run_all(
    source_name: str = "enduranceonline",
    db_path: str | Path = DEFAULT_DB_PATH,
    max_iterations: int = 50,
    batch_size: int = 200,
    performance_limit: int | None = None,
) -> dict[str, dict]:
    """Apre la fonte una volta e riusa la stessa sessione browser per tutte le fasi."""
    source = get_source(source_name)
    source.open()
    try:
        seed_stats = run_seed(source=source, db_path=db_path)
        ped_stats = run_pedigree(
            source=source, db_path=db_path,
            max_iterations=max_iterations, batch_size=batch_size,
        )
        perf_stats = run_performance(
            source=source, db_path=db_path, limit=performance_limit,
        )
    finally:
        source.close()
    return {"seed": seed_stats, "pedigree": ped_stats, "performance": perf_stats}
