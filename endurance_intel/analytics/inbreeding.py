"""Coefficiente di consanguineita' (COI) — metodo tabellare di Wright.

Il COI di un individuo X con genitori S e D e' la parentela (kinship) fra S e
D: ``COI(X) = 0.5 * A[S, D]`` dove A e' la matrice dei rapporti numerici
(numerator relationship matrix). Utile all'allevatore per valutare un
accoppiamento *prima* di farlo (:func:`coi_for_mating`).

Implementazione: si costruisce il sottografo degli antenati coinvolti, lo si
ordina topologicamente (genitori prima dei figli) e si applica il metodo
tabellare. Antenati sconosciuti = fondatori non imparentati.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from ..config import DEFAULT_DB_PATH
from ..core.identity import alias_key, normalize_id
from ..store import database as db


class _Pedigree:
    """Carica il grafo genealogico dal DB e fornisce i genitori per nodo."""

    def __init__(self, conn) -> None:
        self.conn = conn
        self._cache: dict[str, Optional[tuple[Optional[str], Optional[str]]]] = {}

    def parents(self, key: str) -> tuple[Optional[str], Optional[str]]:
        """Ritorna (sire_key, dam_key) per un nodo, o (None, None) se fondatore."""
        if key in self._cache:
            return self._cache[key] or (None, None)
        id_type, _, horse_id = key.partition(":")
        row = db.get_horse(self.conn, horse_id, id_type)
        if row is None:
            self._cache[key] = None
            return (None, None)
        sire = (alias_key(row["sire_id"], row["sire_id_type"])
                if row["sire_id"] and row["sire_id_type"] else None)
        dam = (alias_key(row["dam_id"], row["dam_id_type"])
               if row["dam_id"] and row["dam_id_type"] else None)
        self._cache[key] = (sire, dam)
        return (sire, dam)


def _collect_ancestors(ped: _Pedigree, roots: list[str]) -> list[str]:
    """Insieme di nodi (roots + tutti gli antenati), con guardia sui cicli."""
    seen: set[str] = set()
    stack = list(roots)
    while stack:
        node = stack.pop()
        if node in seen:
            continue
        seen.add(node)
        s, d = ped.parents(node)
        for p in (s, d):
            if p and p not in seen:
                stack.append(p)
    return list(seen)


def _topological_order(ped: _Pedigree, nodes: list[str]) -> list[str]:
    """Ordina i nodi con i genitori prima dei figli (DFS post-order)."""
    order: list[str] = []
    visited: set[str] = set()
    on_stack: set[str] = set()
    nodeset = set(nodes)

    def visit(n: str) -> None:
        if n in visited or n not in nodeset:
            return
        if n in on_stack:  # ciclo: tratta come fondatore
            return
        on_stack.add(n)
        s, d = ped.parents(n)
        for p in (s, d):
            if p in nodeset:
                visit(p)
        on_stack.discard(n)
        visited.add(n)
        order.append(n)

    for n in nodes:
        visit(n)
    return order  # genitori precedono i figli


def _relationship_matrix(ped: _Pedigree, order: list[str]) -> dict:
    """Matrice A (numerator relationship) sui nodi in ordine topologico."""
    idx = {key: i for i, key in enumerate(order)}
    n = len(order)
    A = [[0.0] * n for _ in range(n)]
    for i, key in enumerate(order):
        s, d = ped.parents(key)
        si = idx.get(s) if s else None
        di = idx.get(d) if d else None
        # diagonale: 1 + F_i, con F_i = 0.5*A[sire,dam]
        if si is not None and di is not None:
            A[i][i] = 1.0 + 0.5 * A[si][di]
        else:
            A[i][i] = 1.0
        # fuori diagonale con gli antenati gia' processati (j < i)
        for j in range(i):
            a = 0.0
            if si is not None:
                a += A[j][si]
            if di is not None:
                a += A[j][di]
            a *= 0.5
            A[i][j] = a
            A[j][i] = a
    return {"A": A, "idx": idx}


def _kinship(conn, key_a: str, key_b: str) -> float:
    """Kinship f(A,B) = 0.5 * A[A,B] via metodo tabellare sul sottografo."""
    ped = _Pedigree(conn)
    nodes = _collect_ancestors(ped, [key_a, key_b])
    order = _topological_order(ped, nodes)
    rm = _relationship_matrix(ped, order)
    A, idx = rm["A"], rm["idx"]
    ia, ib = idx.get(key_a), idx.get(key_b)
    if ia is None or ib is None:
        return 0.0
    return 0.5 * A[ia][ib]


def coefficient_of_inbreeding(
    horse_id: str, id_type: str, db_path: str | Path = DEFAULT_DB_PATH
) -> float:
    """COI di un cavallo esistente = kinship fra i suoi genitori."""
    conn = db.connect(db_path)
    try:
        row = db.get_horse(conn, normalize_id(horse_id), id_type)
        if row is None or not row["sire_id"] or not row["dam_id"]:
            return 0.0
        s = alias_key(row["sire_id"], row["sire_id_type"])
        d = alias_key(row["dam_id"], row["dam_id_type"])
        return _kinship(conn, s, d)
    finally:
        conn.close()


def coi_for_mating(
    sire_id: str, sire_type: str, dam_id: str, dam_type: str,
    db_path: str | Path = DEFAULT_DB_PATH,
) -> float:
    """COI atteso della prole di un accoppiamento ipotetico (sire x dam)."""
    conn = db.connect(db_path)
    try:
        s = alias_key(normalize_id(sire_id), sire_type)
        d = alias_key(normalize_id(dam_id), dam_type)
        return _kinship(conn, s, d)
    finally:
        conn.close()
