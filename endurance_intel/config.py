"""Configurazione centrale del progetto (percorsi, costanti, tuning rete)."""

from __future__ import annotations

import os
from pathlib import Path

# Radice del pacchetto e del repository.
PACKAGE_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_ROOT.parent

# Cartella dati (creata on-demand). Override con env ENDURANCE_DATA_DIR.
DATA_DIR = Path(os.environ.get("ENDURANCE_DATA_DIR", PROJECT_ROOT / "data"))

# Database SQLite condiviso da tutte le fasi/analisi.
DEFAULT_DB_PATH = Path(
    os.environ.get("ENDURANCE_DB", DATA_DIR / "endurance.db")
)

# --- Tuning del client HTTP "polite" -------------------------------------- #
DEFAULT_DELAY_RANGE: tuple[float, float] = (1.5, 3.5)  # secondi fra richieste
DEFAULT_MAX_RETRIES: int = 5
DEFAULT_BASE_BACKOFF: float = 2.0
DEFAULT_MAX_BACKOFF: float = 60.0
DEFAULT_TIMEOUT: float = 30.0

# Codici HTTP che indicano rate-limit / problemi temporanei -> retry.
RETRY_STATUS_CODES: frozenset[int] = frozenset({429, 500, 502, 503, 504})


def ensure_data_dir() -> Path:
    """Crea la cartella dati se non esiste e la restituisce."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR
