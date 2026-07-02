"""Importatore di genealogie ANICA (PDF pedigree del cavallo arabo).

I PDF ANICA sono la fonte autorevole per la genealogia. Ogni antenato e'
posizionato in una griglia: la *colonna* indica la generazione, la *posizione
verticale* determina il legame padre/madre (il piu' in alto = padre/sire, il
piu' in basso = madre/dam rispetto al centro del figlio).

Strategia robusta (indipendente dall'ordine del testo):
1. estrai le parole con coordinate (x, y) via ``pdfplumber``;
2. raggruppa in celle (blocchi NOME (PAESE) + righe reg./anno/mantello);
3. assegna la generazione dalla colonna x;
4. collega padre/madre per prossimita' verticale (metodo geometrico).

La funzione di collegamento :func:`link_cells` e' pura e testabile senza PDF.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from ..core.models import Horse
from ..core.normalize import parse_birth_year

log = logging.getLogger("endurance.source.anica")

# NOME (PAESE) — es. "VILLASALTO (IT)", "LATIF d.b. (AO)", "ASWAN (RAAFAT) (EG)"
_NAME_RE = re.compile(r"^(?P<name>.+?)\s*\((?P<country>[A-Z]{2,3})\)\s*$")
# riga anno + mantello, es. "1974 Baio", "2009 Sauro"
_YEAR_COAT_RE = re.compile(r"^(?P<year>(?:19|20)\d{2})\s+(?P<coat>[A-Za-z].*)$")
# codice registro ANICA/UELN, es. "ITSB 05586", "IT380005055861995 / ITSB 05586"
_REG_RE = re.compile(r"(IT\d{10,}|[A-Z]{2}SB\s*\d+|ITSB\s*\d+|FRSB\s*\d+|RUSB\s*\d+|UKSB\s*\d+|PL\d+)")


@dataclass(slots=True)
class AnicaCell:
    """Una cella (antenato) del pedigree, con generazione e banda verticale."""

    generation: int
    top: float
    name: str
    country: Optional[str] = None
    birth_year: Optional[int] = None
    coat: Optional[str] = None
    reg: Optional[str] = None
    # riempiti in fase di collegamento
    sire: Optional["AnicaCell"] = field(default=None, repr=False)
    dam: Optional["AnicaCell"] = field(default=None, repr=False)

    @property
    def center(self) -> float:
        return self.top

    def horse_id(self) -> str:
        """ID stabile: codice registro se presente, altrimenti NOME|PAESE."""
        if self.reg:
            return re.sub(r"\s+", "", self.reg)
        return f"{self.name.upper()}|{self.country or '?'}"


# --------------------------------------------------------------------------- #
# Collegamento (puro, testabile)
# --------------------------------------------------------------------------- #
def link_cells(cells: list[AnicaCell]) -> list[AnicaCell]:
    """Collega ogni cella al padre/madre in base a colonna e verticale.

    Metodo geometrico: per un figlio in generazione ``g``, i due candidati piu'
    vicini verticalmente in generazione ``g+1`` sono i genitori; quello con
    ``top`` minore (piu' in alto) e' il padre, l'altro la madre.
    """
    by_gen: dict[int, list[AnicaCell]] = {}
    for c in cells:
        by_gen.setdefault(c.generation, []).append(c)
    for g in by_gen:
        by_gen[g].sort(key=lambda c: c.top)

    for g in sorted(by_gen):
        parents = by_gen.get(g + 1, [])
        if not parents:
            continue
        for child in by_gen[g]:
            nearest = sorted(parents, key=lambda p: abs(p.center - child.center))[:2]
            if not nearest:
                continue
            nearest.sort(key=lambda p: p.top)
            child.sire = nearest[0]
            if len(nearest) > 1:
                child.dam = nearest[1]
    return cells


def cells_to_horses(cells: list[AnicaCell]) -> list[Horse]:
    """Converte le celle collegate in :class:`Horse` pronti per l'upsert."""
    horses: list[Horse] = []
    seen: set[str] = set()
    for c in cells:
        hid = c.horse_id()
        if hid in seen:
            continue
        seen.add(hid)
        horses.append(Horse(
            horse_id=hid,
            id_type="ANICA",
            name=c.name,
            birth_year=c.birth_year,
            breed="Arabo",
            country=c.country,
            sire_id=(c.sire.horse_id() if c.sire else None),
            sire_id_type=("ANICA" if c.sire else None),
            sire_name=(c.sire.name if c.sire else None),
            dam_id=(c.dam.horse_id() if c.dam else None),
            dam_id_type=("ANICA" if c.dam else None),
            dam_name=(c.dam.name if c.dam else None),
            source_url="anica://pedigree-pdf",
        ))
    return horses


# --------------------------------------------------------------------------- #
# Estrazione dal PDF (richiede pdfplumber)
# --------------------------------------------------------------------------- #
def _cluster_columns(x_values: list[float], gap: float = 25.0) -> list[float]:
    """Restituisce i centri delle colonne (generazioni) dai valori x0."""
    if not x_values:
        return []
    xs = sorted(set(round(x, 1) for x in x_values))
    cols = [[xs[0]]]
    for x in xs[1:]:
        if x - cols[-1][-1] <= gap:
            cols[-1].append(x)
        else:
            cols.append([x])
    return [sum(c) / len(c) for c in cols]


def extract_cells_from_pdf(pdf_path: str | Path) -> list[AnicaCell]:
    """Estrae le celle del pedigree dal PDF ANICA (prima pagina utile)."""
    try:
        import pdfplumber  # type: ignore
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            'pdfplumber non installato. Esegui: pip install -e ".[anica]"'
        ) from exc

    with pdfplumber.open(str(pdf_path)) as pdf:
        # sceglie la pagina con piu' testo (la scheda, non l'eventuale immagine)
        page = max(pdf.pages, key=lambda p: len(p.extract_words() or []))
        words = page.extract_words(use_text_flow=False, keep_blank_chars=False)

    if not words:
        return []

    # righe: raggruppa parole con top simile
    words.sort(key=lambda w: (round(w["top"], 0), w["x0"]))
    lines: list[dict] = []
    for w in words:
        if lines and abs(w["top"] - lines[-1]["top"]) <= 3:
            lines[-1]["parts"].append(w)
        else:
            lines.append({"top": w["top"], "parts": [w]})

    # colonne (generazioni) dal x0 iniziale di ogni riga
    col_centers = _cluster_columns([ln["parts"][0]["x0"] for ln in lines])

    def gen_of(x0: float) -> int:
        return min(range(len(col_centers)), key=lambda i: abs(col_centers[i] - x0))

    # costruisce celle: una nuova cella inizia a una riga NOME (PAESE)
    cells: list[AnicaCell] = []
    current: dict[int, AnicaCell] = {}  # per-generazione cella "aperta"
    for ln in lines:
        text = " ".join(p["text"] for p in ln["parts"]).strip()
        x0 = ln["parts"][0]["x0"]
        g = gen_of(x0)
        m = _NAME_RE.match(text)
        if m:
            cell = AnicaCell(
                generation=g, top=ln["top"],
                name=m.group("name").strip(), country=m.group("country"),
            )
            cells.append(cell)
            current[g] = cell
            continue
        # righe di dettaglio della cella aperta in quella colonna
        cell = current.get(g)
        if cell is None:
            continue
        yc = _YEAR_COAT_RE.match(text)
        if yc and cell.birth_year is None:
            cell.birth_year = parse_birth_year(yc.group("year"))
            cell.coat = yc.group("coat").strip()
        reg = _REG_RE.search(text)
        if reg and cell.reg is None:
            cell.reg = reg.group(1)

    return cells


def parse_pedigree_pdf(pdf_path: str | Path) -> list[Horse]:
    """Estrae e collega il pedigree, restituendo :class:`Horse` da salvare."""
    cells = extract_cells_from_pdf(pdf_path)
    link_cells(cells)
    return cells_to_horses(cells)
