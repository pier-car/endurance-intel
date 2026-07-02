from endurance_intel.core.identity import (
    normalize_id, looks_like_fei, encode_id, parse_horse_link, alias_key,
)


def test_normalize_id_preserves_slash():
    assert normalize_id(" 10119f/an ") == "10119F/AN"


def test_looks_like_fei():
    assert looks_like_fei("103KW48")
    assert not looks_like_fei("10119F/AN")


def test_encode_id_encodes_slash():
    assert encode_id("10119F/AN") == "10119F%2FAN"


def test_parse_horse_link_fise():
    href = "db_horse_new.php?FISE_Cavallo=10119F/AN&info=1"
    assert parse_horse_link(href) == ("10119F/AN", "FISE")


def test_parse_horse_link_fei():
    href = "https://x/db/db_horse_new.php?FEI_Cavallo=103KW48"
    assert parse_horse_link(href) == ("103KW48", "FEI")


def test_parse_horse_link_non_horse():
    assert parse_horse_link("db_riders.php?x=1") == (None, None)


def test_alias_key():
    assert alias_key("10119f/an", "fise") == "FISE:10119F/AN"
