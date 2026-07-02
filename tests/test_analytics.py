import pytest

from endurance_intel.sample_data import load_sample, name_to_id
from endurance_intel.analytics.producers import producer_ranking
from endurance_intel.analytics.inbreeding import (
    coefficient_of_inbreeding, coi_for_mating,
)
from endurance_intel.analytics.eliminations import (
    elimination_patterns, bloodline_health,
)


@pytest.fixture()
def sample_db(tmp_path):
    path = tmp_path / "sample.db"
    load_sample(path)
    return path


def test_sample_loads(sample_db):
    patterns = elimination_patterns(db_path=sample_db)
    assert patterns["total"] > 0


def test_producer_ranking_orders_by_metric(sample_db):
    stats = producer_ranking(role="sire", min_offspring=2, db_path=sample_db,
                             order_by="finish_rate")
    assert stats, "attesi riproduttori con >=2 figli"
    rates = [s.finish_rate for s in stats]
    assert rates == sorted(rates, reverse=True)
    # GARDU PINTU (stallone di qualita') dovrebbe avere finish_rate elevato
    names = {s.parent_name for s in stats}
    assert any("GARDU" in (n or "") for n in names)


def test_coi_unrelated_is_zero(sample_db):
    # Due fondatori non imparentati -> COI prole = 0
    coi = coi_for_mating("F001", "FISE", "F004", "FISE", db_path=sample_db)
    assert coi == pytest.approx(0.0, abs=1e-9)


def test_coi_related_is_positive(sample_db):
    # MORROW (G203) discende da G101 e G104; G101 e G104 condividono il nonno F001.
    coi = coefficient_of_inbreeding("G203", "FISE", db_path=sample_db)
    assert coi > 0.0


def test_coi_fullsib_mating_high(sample_db):
    # FORRESTH (G201) e DUCHESSA (G206) sono full-sib (G101 x G103):
    # COI atteso della loro prole = 0.25.
    coi = coi_for_mating("G201", "FISE", "G206", "FISE", db_path=sample_db)
    assert coi == pytest.approx(0.25, abs=1e-6)


def test_bloodline_health_structure(sample_db):
    health = bloodline_health(role="sire", min_starts=1, db_path=sample_db)
    assert health
    for row in health:
        s = row["finish_rate"] + row["metabolic_rate"] + row["gait_rate"] + row["other_elim_rate"]
        # i quattro tassi sono arrotondati a 3 decimali: la somma puo' scostarsi
        # leggermente da 1.0 per arrotondamento (max ~0.002).
        assert s <= 1.0 + 5e-3


def test_name_to_id():
    assert name_to_id("gardu pintu") == "G101"
