from endurance_intel.core.normalize import (
    Status, normalize_status, parse_distance_km, parse_speed_kmh,
    parse_birth_year, normalize_sex,
)


def test_status_finisher():
    assert normalize_status("Completed") == Status.FINISHER
    assert normalize_status("COMP") == Status.FINISHER
    assert normalize_status("Qualified") == Status.FINISHER


def test_status_metabolic_vs_gait():
    assert normalize_status("Eliminated - Metabolic") == Status.METABOLIC
    assert normalize_status("Eliminated - Lameness (Gait)") == Status.GAIT
    assert normalize_status("ME") == Status.METABOLIC
    assert normalize_status("LA") == Status.GAIT


def test_status_retired_and_other():
    assert normalize_status("Retired - Rider Option") == Status.RETIRED
    assert normalize_status("FTQ") == Status.OTHER_ELIM
    assert normalize_status("") == Status.UNKNOWN
    assert normalize_status(None) == Status.UNKNOWN


def test_parse_distance_and_speed():
    assert parse_distance_km("160 km") == 160.0
    assert parse_distance_km("120,0") == 120.0
    assert parse_speed_kmh("18,5 km/h") == 18.5


def test_parse_birth_year():
    assert parse_birth_year("12/03/2019") == 2019
    assert parse_birth_year("2016") == 2016
    assert parse_birth_year("n/a") is None


def test_normalize_sex():
    assert normalize_sex("Gelding") == "G"
    assert normalize_sex("castrone") == "G"
    assert normalize_sex("Stallion") == "M"
    assert normalize_sex("Mare") == "F"
