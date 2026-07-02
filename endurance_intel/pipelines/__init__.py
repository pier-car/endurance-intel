"""Orchestrazione delle 3 fasi di raccolta dati per una fonte generica."""

from __future__ import annotations

from .seed import run_seed
from .pedigree import run_pedigree
from .performance import run_performance
from .run_all import run_all
from .import_anica import import_anica_pdf

__all__ = [
    "run_seed", "run_pedigree", "run_performance", "run_all",
    "import_anica_pdf",
]
