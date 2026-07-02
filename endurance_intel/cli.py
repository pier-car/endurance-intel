"""CLI di Endurance Intel.

Comandi:
  demo                     carica il dataset di esempio (offline)
  producers                classifica riproduttori per qualita' della prole
  coi --sire X --dam Y     COI di un accoppiamento (per nome o ID)
  eliminations             pattern eliminazioni + salute per linea
  seed / pedigree / performance / run-all   pipeline reale (richiede browser)
  info                     stato del database
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .config import DEFAULT_DB_PATH
from .store import database as db


def _fmt_table(rows: list[dict], columns: list[str], title: str = "") -> str:
    if not rows:
        return (f"{title}\n(nessun dato)" if title else "(nessun dato)")
    widths = {c: len(c) for c in columns}
    for r in rows:
        for c in columns:
            widths[c] = max(widths[c], len(str(r.get(c, ""))))
    header = "  ".join(c.ljust(widths[c]) for c in columns)
    sep = "  ".join("-" * widths[c] for c in columns)
    lines = ["  ".join(str(r.get(c, "")).ljust(widths[c]) for c in columns) for r in rows]
    body = "\n".join([header, sep, *lines])
    return f"{title}\n{body}" if title else body


# --------------------------------------------------------------------------- #
def cmd_demo(args) -> int:
    from .sample_data import load_sample
    summary = load_sample(args.db)
    print(f"Dataset di esempio caricato in {summary['db']}")
    print(f"  cavalli: {summary['horses']}   risultati gara: {summary['results']}")
    print("\nProva ora:")
    print("  endurance-intel producers --min-offspring 2")
    print("  endurance-intel coi --sire 'GARDU PINTU' --dam 'PRISCILLA DEI MORI'")
    print("  endurance-intel eliminations")
    return 0


def cmd_producers(args) -> int:
    from .analytics.producers import producer_ranking
    stats = producer_ranking(
        role=args.role, min_offspring=args.min_offspring,
        db_path=args.db, order_by=args.order_by,
    )
    rows = [s.as_dict() for s in stats][: args.top]
    cols = ["parent_name", "n_offspring", "total_starts", "finish_rate",
            "long_distance_finish_rate", "avg_speed_kmh",
            "metabolic_rate", "gait_rate"]
    title = f"Top riproduttori ({args.role}) per '{args.order_by}'"
    print(_fmt_table(rows, cols, title))
    return 0


def _resolve(name_or_id: str, db_path) -> tuple[str, str] | None:
    """Risolve un nome o ID cavallo in (horse_id, id_type)."""
    conn = db.connect(db_path)
    try:
        # prima come nome
        rows = db.find_horses_by_name(conn, name_or_id)
        if rows:
            return rows[0]["horse_id"], rows[0]["id_type"]
        # poi come ID (FISE default, poi FEI)
        for id_type in ("FISE", "FEI"):
            row = db.get_horse(conn, name_or_id.strip().upper(), id_type)
            if row:
                return row["horse_id"], row["id_type"]
    finally:
        conn.close()
    return None


def cmd_coi(args) -> int:
    from .analytics.inbreeding import coi_for_mating, coefficient_of_inbreeding
    if args.horse:
        res = _resolve(args.horse, args.db)
        if not res:
            print(f"Cavallo non trovato: {args.horse}", file=sys.stderr)
            return 1
        coi = coefficient_of_inbreeding(res[0], res[1], db_path=args.db)
        print(f"COI di {args.horse}: {coi:.4f}  ({coi * 100:.2f}%)")
        return 0
    if not (args.sire and args.dam):
        print("Specifica --horse X oppure --sire X --dam Y", file=sys.stderr)
        return 2
    s = _resolve(args.sire, args.db)
    d = _resolve(args.dam, args.db)
    if not s or not d:
        print("Sire o dam non trovati nel database.", file=sys.stderr)
        return 1
    coi = coi_for_mating(s[0], s[1], d[0], d[1], db_path=args.db)
    print(f"COI atteso della prole {args.sire} x {args.dam}: "
          f"{coi:.4f}  ({coi * 100:.2f}%)")
    if coi >= 0.0625:
        print("  ATTENZIONE: consanguineita' >= 6.25% (equivalente a cugini di 1o grado).")
    elif coi >= 0.03125:
        print("  Nota: consanguineita' moderata (>= 3.125%).")
    else:
        print("  Consanguineita' bassa.")
    return 0


def cmd_eliminations(args) -> int:
    from .analytics.eliminations import elimination_patterns, bloodline_health
    patterns = elimination_patterns(db_path=args.db)
    print("Distribuzione esiti gara (totale {} gare):".format(patterns["total"]))
    for status, n in patterns["counts"].items():
        if n:
            print(f"  {status:12s} {n:5d}  ({patterns['pct'][status] * 100:5.1f}%)")
    print()
    health = bloodline_health(role=args.role, min_starts=args.min_starts, db_path=args.db)
    cols = ["parent_name", "total_starts", "finish_rate",
            "metabolic_rate", "gait_rate", "other_elim_rate"]
    print(_fmt_table(health[: args.top], cols,
                     f"Salute per linea ({args.role}) — piu' sane in alto"))
    return 0


def cmd_import_anica(args) -> int:
    from .pipelines import import_anica_pdf
    from pathlib import Path as _P
    pdf = _P(args.pdf)
    if not pdf.exists():
        print(f"File non trovato: {pdf}", file=sys.stderr)
        return 1
    summary = import_anica_pdf(pdf, db_path=args.db)
    print(f"Importati {summary['imported']} antenati dal pedigree ANICA.")
    if summary["subject"]:
        print(f"Soggetto: {summary['subject']}")
        print("\nProva ora, es.:")
        print(f'  endurance-intel coi --horse "{summary["subject"]}"')
    return 0


def cmd_info(args) -> int:
    db.init_db(args.db)
    conn = db.connect(args.db)
    try:
        n_horses = conn.execute("SELECT COUNT(*) AS n FROM horses").fetchone()["n"]
        n_results = conn.execute("SELECT COUNT(*) AS n FROM race_results").fetchone()["n"]
        queue = db.queue_counts(conn)
    finally:
        conn.close()
    print(f"Database: {args.db}")
    print(f"  cavalli:        {n_horses}")
    print(f"  risultati gara: {n_results}")
    print(f"  coda:           {queue or '(vuota)'}")
    return 0


def _cmd_pipeline(which: str):
    def run(args) -> int:
        from . import pipelines
        if which == "seed":
            print(pipelines.run_seed(db_path=args.db))
        elif which == "pedigree":
            print(pipelines.run_pedigree(
                db_path=args.db, max_iterations=args.max_iterations,
                batch_size=args.batch_size))
        elif which == "performance":
            print(pipelines.run_performance(db_path=args.db, limit=args.limit))
        elif which == "run-all":
            print(pipelines.run_all(
                db_path=args.db, max_iterations=args.max_iterations,
                batch_size=args.batch_size, performance_limit=args.limit))
        return 0
    return run


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="endurance-intel",
                                description="Intelligence genealogico-prestazionale endurance")
    p.add_argument("--db", default=str(DEFAULT_DB_PATH), help="percorso DB SQLite")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("demo", help="carica il dataset di esempio (offline)")
    sp.set_defaults(func=cmd_demo)

    sp = sub.add_parser("producers", help="classifica riproduttori per qualita' prole")
    sp.add_argument("--role", choices=["sire", "dam"], default="sire")
    sp.add_argument("--min-offspring", type=int, default=2)
    sp.add_argument("--order-by", default="long_distance_finish_rate",
                    help="metrica di ordinamento (es. finish_rate, avg_speed_kmh)")
    sp.add_argument("--top", type=int, default=20)
    sp.set_defaults(func=cmd_producers)

    sp = sub.add_parser("coi", help="coefficiente di consanguineita'")
    sp.add_argument("--horse", help="COI di un cavallo esistente (nome o ID)")
    sp.add_argument("--sire", help="stallone (nome o ID) per accoppiamento")
    sp.add_argument("--dam", help="fattrice (nome o ID) per accoppiamento")
    sp.set_defaults(func=cmd_coi)

    sp = sub.add_parser("eliminations", help="pattern eliminazioni + salute per linea")
    sp.add_argument("--role", choices=["sire", "dam"], default="sire")
    sp.add_argument("--min-starts", type=int, default=3)
    sp.add_argument("--top", type=int, default=20)
    sp.set_defaults(func=cmd_eliminations)

    sp = sub.add_parser("info", help="stato del database")
    sp.set_defaults(func=cmd_info)

    sp = sub.add_parser("import-anica", help="importa una genealogia ANICA (PDF)")
    sp.add_argument("pdf", help="percorso del PDF pedigree ANICA")
    sp.set_defaults(func=cmd_import_anica)

    for name in ("seed", "pedigree", "performance", "run-all"):
        sp = sub.add_parser(name, help=f"pipeline reale: {name} (richiede browser)")
        sp.add_argument("--max-iterations", type=int, default=50)
        sp.add_argument("--batch-size", type=int, default=200)
        sp.add_argument("--limit", type=int, default=None)
        sp.set_defaults(func=_cmd_pipeline(name))

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s — %(message)s",
    )
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
