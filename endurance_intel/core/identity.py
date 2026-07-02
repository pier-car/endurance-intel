"""Risoluzione e parsing degli identificativi cavallo (FISE / FEI).

Gli ID FISE di Endurance Online contengono slash e suffissi
(``10119F/AN``, ``05150F/ST``, ``04606GEQ``, ``13349BXX``): vanno
URL-encodati quando ricostruiti in un URL e normalizzati quando usati come
chiave. Lo stesso cavallo puo' avere una doppia identita' FISE + FEI: la
tabella ``horse_identity`` nello store collega gli alias a un UUID interno.
"""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse, quote

ID_TYPES = ("FISE", "FEI")
_ID_PARAMS = (("FISE_Cavallo", "FISE"), ("FEI_Cavallo", "FEI"))

# Un ID FEI ha forma tipo ``103KW48`` (3 cifre + 2 lettere + 2 cifre) oppure
# ``106RN66``; un ID FISE e' piu' libero (cifre + lettere + eventuale /suffisso).
_FEI_RE = re.compile(r"^\d{3}[A-Z]{2}\d{2}$")


def normalize_id(horse_id: str) -> str:
    """Normalizza un ID grezzo: strip e uppercase, preservando ``/``."""
    return horse_id.strip().upper()


def looks_like_fei(horse_id: str) -> bool:
    """True se l'ID ha il pattern tipico FEI (``103KW48``)."""
    return bool(_FEI_RE.match(normalize_id(horse_id)))


def encode_id(horse_id: str) -> str:
    """URL-encoda un ID per l'inserimento in una query string.

    Gli slash negli ID FISE (``10119F/AN``) DEVONO essere codificati.
    """
    return quote(normalize_id(horse_id), safe="")


def parse_horse_link(href: str) -> tuple[str | None, str | None]:
    """Da un href ``...db_horse_new.php?FISE_Cavallo=X`` estrae (id, id_type).

    Restituisce ``(None, None)`` se il link non e' un dettaglio cavallo o se
    l'ID e' vuoto.
    """
    if "db_horse_new.php" not in href:
        return None, None
    try:
        qs = parse_qs(urlparse(href).query)
    except ValueError:
        return None, None
    for param, id_type in _ID_PARAMS:
        values = qs.get(param)
        if values and values[0].strip():
            return normalize_id(values[0]), id_type
    return None, None


def alias_key(horse_id: str, id_type: str) -> str:
    """Chiave testuale canonica per un alias (es. ``FISE:10119F/AN``)."""
    return f"{id_type.upper()}:{normalize_id(horse_id)}"
