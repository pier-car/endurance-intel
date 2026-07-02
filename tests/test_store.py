import pytest

from endurance_intel.store import database as db
from endurance_intel.core.models import Horse, RaceResult
from endurance_intel.core.normalize import Status


@pytest.fixture()
def memdb(tmp_path):
    path = tmp_path / "test.db"
    db.init_db(path)
    return path


def test_init_and_upsert_horse(memdb):
    conn = db.connect(memdb)
    try:
        h = Horse(horse_id="A1", id_type="FISE", name="TEST", birth_year=2015)
        db.upsert_horse(conn, h)
        row = db.get_horse(conn, "A1", "FISE")
        assert row["name"] == "TEST"
        assert row["birth_year"] == 2015
    finally:
        conn.close()


def test_queue_flow(memdb):
    conn = db.connect(memdb)
    try:
        with db.transaction(conn):
            assert db.enqueue(conn, "A1", "FISE") is True
            assert db.enqueue(conn, "A1", "FISE") is False  # duplicato
        pending = db.fetch_pending(conn)
        assert len(pending) == 1
        with db.transaction(conn):
            db.mark_status(conn, "A1", "FISE", "COMPLETED")
        assert db.fetch_pending(conn) == []
        assert db.queue_counts(conn)["COMPLETED"] == 1
    finally:
        conn.close()


def test_results_roundtrip(memdb):
    conn = db.connect(memdb)
    try:
        r = RaceResult(horse_id="A1", id_type="FISE", race_date="2020-01-01",
                       race_name="CEI 160", distance_km=160.0, speed_kmh=18.0,
                       status_raw="Completed", status_norm=Status.FINISHER)
        with db.transaction(conn):
            db.upsert_result(conn, r)
        rows = db.results_for(conn, "A1", "FISE")
        assert len(rows) == 1
        assert rows[0]["distance_km"] == 160.0
        assert rows[0]["status_norm"] == Status.FINISHER
    finally:
        conn.close()


def test_link_identities(memdb):
    conn = db.connect(memdb)
    try:
        internal = db.link_identities(conn, [("08335F", "FISE"), ("103KW48", "FEI")])
        row = conn.execute(
            "SELECT internal_id FROM horse_identity WHERE alias_key = ?",
            ("FEI:103KW48",),
        ).fetchone()
        assert row["internal_id"] == internal
    finally:
        conn.close()
