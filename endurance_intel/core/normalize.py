"""Normalizzazione di campi grezzi: esiti gara, distanze, velocita', sesso, anno.

La classificazione dello stato (``status_norm``) e' cruciale per l'analisi
della salute per linea di sangue: distingue le eliminazioni *metaboliche* da
quelle per *zoppia (GAIT)*.
"""

from __future__ import annotations

import re
from typing import Optional


class Status:
    """Valori canonici per ``RaceResult.status_norm``."""

    FINISHER = "FINISHER"     # completato / qualificato
    GAIT = "GAIT"             # eliminazione per zoppia (Lameness / Gait)
    METABOLIC = "METABOLIC"   # eliminazione metabolica
    RETIRED = "RETIRED"       # ritiro volontario
    OTHER_ELIM = "OTHER_ELIM"  # altra eliminazione (FTQ, OVT, DSQ, ...)
    UNKNOWN = "UNKNOWN"

    ALL = (FINISHER, GAIT, METABOLIC, RETIRED, OTHER_ELIM, UNKNOWN)


# Ordine importante: pattern piu' specifici prima di quelli generici.
_STATUS_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(finish|completed|qualif|classif|arriv)", re.I), Status.FINISHER),
    (re.compile(r"\b(gait|lame|lameness|zopp|claudica|irregular)", re.I), Status.GAIT),
    (re.compile(r"\b(metab|metabolic|met\b|gate\s*metab|cardio|treat|invol)", re.I), Status.METABOLIC),
    (re.compile(r"\b(retir|withdraw|ritir|rider\s*option|rio\b|ro\b)", re.I), Status.RETIRED),
    (re.compile(r"\b(elim|ftq|ovt|dsq|disq|squalif|failed)", re.I), Status.OTHER_ELIM),
)

# Codici brevi comuni nelle tabelle risultati.
_SHORT_CODES = {
    "COMP": Status.FINISHER,
    "FIN": Status.FINISHER,
    "F": Status.FINISHER,
    "LA": Status.GAIT,
    "LAME": Status.GAIT,
    "GA": Status.GAIT,
    "ME": Status.METABOLIC,
    "MET": Status.METABOLIC,
    "RO": Status.RETIRED,
    "RID": Status.RETIRED,
    "FTQ": Status.OTHER_ELIM,
    "OVT": Status.OTHER_ELIM,
    "DSQ": Status.OTHER_ELIM,
    "ELIM": Status.OTHER_ELIM,
    "DISQ": Status.OTHER_ELIM,
}


def normalize_status(raw: Optional[str]) -> str:
    """Mappa uno stato grezzo su :class:`Status`."""
    if not raw:
        return Status.UNKNOWN
    text = raw.strip()
    if not text:
        return Status.UNKNOWN
    code = re.sub(r"[^A-Za-z]", "", text).upper()
    if code in _SHORT_CODES:
        return _SHORT_CODES[code]
    for pattern, status in _STATUS_RULES:
        if pattern.search(text):
            return status
    return Status.UNKNOWN


def parse_float(raw: Optional[str]) -> Optional[float]:
    """Estrae un numero float da testo, gestendo la virgola decimale IT."""
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    text = str(raw).strip().replace("\xa0", " ")
    m = re.search(r"-?\d{1,3}(?:[.\s]\d{3})*(?:,\d+)?|-?\d+(?:[.,]\d+)?", text)
    if not m:
        return None
    num = m.group(0).replace(" ", "").replace(".", "").replace(",", ".") \
        if "," in m.group(0) else m.group(0).replace(" ", "")
    try:
        return float(num)
    except ValueError:
        return None


def parse_distance_km(raw: Optional[str]) -> Optional[float]:
    """Distanza in km da testi tipo ``160 km``, ``160,0``, ``120``."""
    return parse_float(raw)


def parse_speed_kmh(raw: Optional[str]) -> Optional[float]:
    """Velocita' media in km/h."""
    return parse_float(raw)


def parse_birth_year(raw: Optional[str]) -> Optional[int]:
    """Estrae l'anno di nascita da una data o da un anno grezzo."""
    if raw is None:
        return None
    m = re.search(r"(19|20)\d{2}", str(raw))
    if not m:
        return None
    year = int(m.group(0))
    if 1950 <= year <= 2035:
        return year
    return None


def normalize_sex(raw: Optional[str]) -> Optional[str]:
    """Normalizza il sesso su 'M' / 'F' / 'G' (castrone)."""
    if not raw:
        return None
    text = raw.strip().lower()
    if re.search(r"castr|geld|^g\b", text):
        return "G"
    if re.search(r"stall|male|masch|^m\b|^s\b", text):
        return "M"
    if re.search(r"mare|femm|female|^f\b|^m\b(?=are)", text):
        return "F"
    if text in {"m", "s"}:
        return "M"
    if text in {"f", "j"}:
        return "F"
    return None
