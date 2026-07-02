"""Adapter per enduranceonline.it.

Il sito e' un'app PHP legacy dietro un WAF anti-bot (HTTP 999 per richieste
non-browser) con pagine di dettaglio renderizzate in JavaScript. L'adapter usa
quindi :class:`BrowserClient` (Playwright) per:

1. ``discover_ids``  — leggere le classifiche d'elite ed estrarre i link
   ``db_horse_new.php?FISE_Cavallo=...`` / ``?FEI_Cavallo=...``.
2. ``fetch_horse``   — aprire il dettaglio, cliccare il tab INFO, leggere
   nome/nascita/razza/sesso e i link a padre (sire) e madre (dam).
3. ``fetch_results`` — cliccare il tab RESULTS e leggere la tabella gare.

I selettori di parsing sono volutamente difensivi: il markup del sito puo'
cambiare. Le etichette sono cercate sia in italiano che in inglese.
"""

from __future__ import annotations

import logging
import re
from typing import Iterable, Optional

from bs4 import BeautifulSoup

from ..core.identity import normalize_id, parse_horse_link, encode_id
from ..core.models import Horse, RaceResult
from ..core.normalize import (
    normalize_status,
    parse_birth_year,
    parse_distance_km,
    parse_speed_kmh,
    normalize_sex,
)
from .base import HorseSource

log = logging.getLogger("endurance.source.eol")

BASE = "https://www.enduranceonline.it"

# Classifiche d'elite che contengono davvero link ai cavalli (verificate).
SEED_URLS: tuple[str, ...] = (
    f"{BASE}/db/db_horses_top.php",
    f"{BASE}/db/db_horses_km.php?v_f=160",
    f"{BASE}/db/db_horses_win.php",
)

_DETAIL_INFO = f"{BASE}/db/db_horse_new.php?{{param}}={{id}}&info=1"
_DETAIL_RESULTS = f"{BASE}/db/db_horse_new.php?{{param}}={{id}}&results=1"

_LABELS = {
    "name": re.compile(r"^\s*(nome|name)\s*[:：]?\s*$", re.I),
    "birth": re.compile(r"^\s*(data\s*(di\s*)?nascita|date\s*of\s*birth|born|anno)\s*[:：]?\s*$", re.I),
    "breed": re.compile(r"^\s*(razza|breed)\s*[:：]?\s*$", re.I),
    "sex": re.compile(r"^\s*(sesso|sex|gender)\s*[:：]?\s*$", re.I),
    "sire": re.compile(r"^\s*(padre|sire|father)\s*[:：]?\s*$", re.I),
    "dam": re.compile(r"^\s*(madre|dam|mother)\s*[:：]?\s*$", re.I),
    "country": re.compile(r"^\s*(nazione|paese|country|nat)\s*[:：]?\s*$", re.I),
}


def _param_for(id_type: str) -> str:
    return "FEI_Cavallo" if id_type == "FEI" else "FISE_Cavallo"


class EnduranceOnlineSource(HorseSource):
    name = "enduranceonline"

    def __init__(self, browser_client=None, headless: bool = True) -> None:
        self._bc = browser_client
        self._owns_bc = browser_client is None
        self._headless = headless

    # -- lifecycle -- #
    def open(self) -> None:
        if self._bc is None:
            from ..fetch.browser_client import BrowserClient
            self._bc = BrowserClient(headless=self._headless)
            self._bc.start()

    def close(self) -> None:
        if self._owns_bc and self._bc is not None:
            self._bc.close()
            self._bc = None

    def _render(self, url: str, **kw) -> str:
        if self._bc is None:
            raise RuntimeError("Source non aperta: usa 'with EnduranceOnlineSource()'.")
        return self._bc.get_rendered(url, **kw)

    # -- FASE 1 -- #
    def discover_ids(self) -> Iterable[tuple[str, str]]:
        seen: set[tuple[str, str]] = set()
        for url in SEED_URLS:
            log.info("Seed da %s", url)
            try:
                html = self._render(url, wait_selector="a[href*='db_horse_new.php']")
            except Exception as exc:
                log.error("Seed fallito %s: %s", url, exc)
                continue
            for hid, htype in extract_ids_from_listing(html):
                if (hid, htype) not in seen:
                    seen.add((hid, htype))
                    yield hid, htype

    # -- FASE 2 -- #
    def fetch_horse(self, horse_id: str, id_type: str) -> Horse:
        url = _DETAIL_INFO.format(param=_param_for(id_type), id=encode_id(horse_id))
        html = self._render(
            url,
            wait_selector="text=INFO",
            click_selectors=["text=INFO", "text=INFO."],
        )
        horse = parse_horse_detail(html, horse_id, id_type)
        horse.source_url = url
        return horse

    # -- FASE 3 -- #
    def fetch_results(self, horse_id: str, id_type: str) -> list[RaceResult]:
        url = _DETAIL_RESULTS.format(param=_param_for(id_type), id=encode_id(horse_id))
        html = self._render(
            url,
            wait_selector="text=RESULTS",
            click_selectors=["text=RESULTS"],
        )
        # prima prova col parser a tabella, poi col parser "a flusso" (formato reale)
        results = parse_results_table(html, horse_id, id_type)
        if not results:
            results = parse_results_flow(html, horse_id, id_type)
        for r in results:
            r.source_url = url
        return results


# --------------------------------------------------------------------------- #
# Parser puri (testabili senza rete)
# --------------------------------------------------------------------------- #
def extract_ids_from_listing(html: str) -> list[tuple[str, str]]:
    """Estrae ``(horse_id, id_type)`` da tutti i link ``db_horse_new.php``."""
    soup = BeautifulSoup(html, "lxml")
    out: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for a in soup.find_all("a", href=True):
        hid, htype = parse_horse_link(a["href"])
        if hid and htype and (hid, htype) not in seen:
            seen.add((hid, htype))
            out.append((hid, htype))
    return out


def parse_horse_detail(html: str, horse_id: str, id_type: str) -> Horse:
    """Estrae anagrafica + genitori dal dettaglio renderizzato."""
    soup = BeautifulSoup(html, "lxml")
    fields: dict[str, Optional[str]] = {
        k: None for k in ("name", "birth", "breed", "sex", "country")
    }
    sire_id = sire_type = sire_name = None
    dam_id = dam_type = dam_name = None

    for cell in soup.find_all(["td", "th", "li", "div"]):
        text = cell.get_text(" ", strip=True)
        if not text:
            continue
        for field, pattern in _LABELS.items():
            if not pattern.match(text):
                continue
            value_cell = cell.find_next_sibling(["td", "th", "div", "span"])
            if value_cell is None:
                continue
            if field in ("sire", "dam"):
                link = value_cell.find("a", href=True)
                pid = ptype = None
                pname = value_cell.get_text(" ", strip=True) or None
                if link is not None:
                    pid, ptype = parse_horse_link(link["href"])
                    pname = link.get_text(strip=True) or pname
                if field == "sire":
                    sire_id, sire_type, sire_name = pid, ptype, pname
                else:
                    dam_id, dam_type, dam_name = pid, ptype, pname
            elif fields[field] is None:
                fields[field] = value_cell.get_text(" ", strip=True) or None
            break

    # Fallback nome: il titolo/heading contiene spesso il nome del cavallo.
    if not fields["name"]:
        heading = soup.find(["h1", "h2", "title"])
        if heading:
            fields["name"] = heading.get_text(strip=True) or None

    return Horse(
        horse_id=normalize_id(horse_id),
        id_type=id_type,
        name=(fields["name"] or None),
        birth_year=parse_birth_year(fields["birth"]),
        sex=normalize_sex(fields["sex"]),
        breed=fields["breed"],
        country=fields["country"],
        sire_id=sire_id, sire_id_type=sire_type, sire_name=sire_name,
        dam_id=dam_id, dam_id_type=dam_type, dam_name=dam_name,
    )


def parse_results_table(html: str, horse_id: str, id_type: str) -> list[RaceResult]:
    """Estrae i risultati gara dalla tabella renderizzata.

    Heuristica: cerca righe con almeno una cella "distanza" (numero + km) e
    interpreta le colonne per data, nome gara, distanza, velocita', posizione
    e stato. Robusta a variazioni di ordine colonne.
    """
    soup = BeautifulSoup(html, "lxml")
    results: list[RaceResult] = []
    seen: set[tuple[str, str]] = set()

    for row in soup.find_all("tr"):
        cells = [c.get_text(" ", strip=True) for c in row.find_all(["td", "th"])]
        if len(cells) < 3:
            continue
        joined = " | ".join(cells)
        if not re.search(r"\bkm\b|\d{2,3}[,.]?\d?\s*km|\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4}", joined, re.I):
            continue

        race_date = _find_date(cells)
        distance = _find_distance(cells)
        speed = _find_speed(cells)
        if distance is None and race_date is None:
            continue
        race_name = _find_race_name(cells)
        position = _find_position(cells)
        status_raw = _find_status(cells)

        key = (race_date or "", race_name or "")
        if key in seen:
            continue
        seen.add(key)
        results.append(RaceResult(
            horse_id=normalize_id(horse_id),
            id_type=id_type,
            race_date=race_date,
            race_name=race_name,
            distance_km=distance,
            speed_kmh=speed,
            position=position,
            status_raw=status_raw,
            status_norm=normalize_status(status_raw or position),
        ))
    return results


# -- piccoli helper di colonna -- #
_DATE_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})|(\d{2})/(\d{2})/(\d{4})")


def _find_date(cells: list[str]) -> Optional[str]:
    for c in cells:
        m = _DATE_RE.search(c)
        if not m:
            continue
        if m.group(1):
            return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
        return f"{m.group(6)}-{m.group(5)}-{m.group(4)}"
    return None


def _find_distance(cells: list[str]) -> Optional[float]:
    for c in cells:
        if re.search(r"km", c, re.I) or re.fullmatch(r"\s*\d{2,3}([,.]\d)?\s*", c):
            val = parse_distance_km(c)
            if val is not None and 10 <= val <= 320:
                return val
    return None


def _find_speed(cells: list[str]) -> Optional[float]:
    for c in cells:
        if re.search(r"km/?h", c, re.I):
            return parse_speed_kmh(c)
    # fallback: numero decimale plausibile per una velocita' (8-35 km/h)
    for c in cells:
        val = parse_speed_kmh(c)
        if val is not None and 5 <= val <= 35 and "," in c:
            return val
    return None


def _find_position(cells: list[str]) -> Optional[str]:
    for c in cells:
        if re.fullmatch(r"\s*\d{1,3}\s*[°ºªo]?\s*", c):
            return c.strip()
    return None


def _find_status(cells: list[str]) -> Optional[str]:
    for c in cells:
        if re.search(r"finish|elim|metab|gait|lame|retir|ftq|ovt|dsq|comp|qualif", c, re.I):
            return c.strip()
    return None


def _find_race_name(cells: list[str]) -> Optional[str]:
    # la cella piu' "testuale" (poche cifre, molte lettere) e' il nome gara
    best = None
    best_score = -1
    for c in cells:
        letters = sum(ch.isalpha() for ch in c)
        digits = sum(ch.isdigit() for ch in c)
        if re.search(r"km|finish|elim|metab|gait", c, re.I):
            continue
        score = letters - digits
        if letters >= 3 and score > best_score:
            best_score = score
            best = c.strip()
    return best


# Formato reale EOL: flusso "Rank <X> Km<n> Date<dd/mm/yyyy> Luogo Cat Rider Stato".
_RECORD_RE = re.compile(
    r"Rank\s*(?P<rank>OUT|\d+)"
    r".*?Km\s*(?P<km>[\d.,]+)"
    r".*?Date\s*(?P<date>\d{2}/\d{2}/\d{4})"
    r"(?P<tail>.*?)(?=Rank\s*(?:OUT|\d+)|$)",
    re.I | re.S,
)
_STATUS_TAIL_RE = re.compile(
    r"(Fin\.?|Irr\.?\s*Gait|Irr\.?\s*Metab\w*|Gait|Metab\w*|Lame\w*|"
    r"Retir\w*|Elim\w*|FTQ|OVT|DSQ|Comp\w*|Qualif\w*)",
    re.I,
)


def parse_results_flow(html: str, horse_id: str, id_type: str) -> list[RaceResult]:
    """Parser per il formato "a flusso" reale di enduranceonline.it.

    Ogni gara appare come sequenza di campi etichettati (Rank/Km/Date/.../Stato)
    invece che come riga di tabella pulita.
    """
    soup = BeautifulSoup(html, "lxml")
    text = soup.get_text(" ", strip=True)
    results: list[RaceResult] = []
    seen: set[tuple[str, str]] = set()

    for m in _RECORD_RE.finditer(text):
        rank = m.group("rank").strip().upper()
        km = parse_distance_km(m.group("km"))
        d, mo, y = m.group("date").split("/")
        race_date = f"{y}-{mo}-{d}"
        tail = m.group("tail")

        sm = _STATUS_TAIL_RE.search(tail)
        status_raw = sm.group(1).strip() if sm else ("Rank " + rank)
        if not sm and rank != "OUT":
            status_raw = "Finished"  # rank numerico senza note = classificato

        # nome gara: primo pezzo "testuale" del tail (luogo), prima della categoria
        race_name = None
        name_m = re.match(r"\s*([A-Za-zÀ-ÿ'()\-. ]{3,40})", tail)
        if name_m:
            race_name = re.sub(r"\s+", " ", name_m.group(1)).strip(" -")

        key = (race_date, race_name or "")
        if key in seen:
            continue
        seen.add(key)
        results.append(RaceResult(
            horse_id=normalize_id(horse_id),
            id_type=id_type,
            race_date=race_date,
            race_name=race_name,
            distance_km=km,
            speed_kmh=None,
            position=(None if rank == "OUT" else rank),
            status_raw=status_raw,
            status_norm=normalize_status(status_raw),
        ))
    return results
