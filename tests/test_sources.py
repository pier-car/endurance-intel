from endurance_intel.sources.enduranceonline import (
    extract_ids_from_listing, parse_horse_detail, parse_results_table,
)
from endurance_intel.core.normalize import Status


LISTING_HTML = """
<html><body>
<table>
  <tr><td>1</td><td><a href="db_horse_new.php?FISE_Cavallo=08335F">FORRESTH</a></td></tr>
  <tr><td>2</td><td><a href="db_horse_new.php?FISE_Cavallo=10119F/AN">MORROW</a></td></tr>
  <tr><td>3</td><td><a href="db_horse_new.php?FEI_Cavallo=103KW48">FORRESTH FEI</a></td></tr>
  <tr><td><a href="db_riders.php?x=1">non-cavallo</a></td></tr>
</table>
</body></html>
"""

DETAIL_HTML = """
<html><head><title>FORRESTH</title></head><body>
<table>
  <tr><td>Nome</td><td>FORRESTH</td></tr>
  <tr><td>Data di nascita</td><td>12/03/2015</td></tr>
  <tr><td>Razza</td><td>Arabo</td></tr>
  <tr><td>Sesso</td><td>Castrone</td></tr>
  <tr><td>Padre</td><td><a href="db_horse_new.php?FISE_Cavallo=G101">GARDU PINTU</a></td></tr>
  <tr><td>Madre</td><td><a href="db_horse_new.php?FISE_Cavallo=G103">PRISCILLA</a></td></tr>
</table>
</body></html>
"""

RESULTS_HTML = """
<html><body>
<table>
  <tr><th>Data</th><th>Gara</th><th>Distanza</th><th>Media</th><th>Pos</th><th>Stato</th></tr>
  <tr><td>2020-05-10</td><td>CEI Firenze</td><td>160 km</td><td>18,5 km/h</td><td>3</td><td>Completed</td></tr>
  <tr><td>2021-06-12</td><td>CEI Roma</td><td>120 km</td><td></td><td></td><td>Eliminated - Metabolic</td></tr>
</table>
</body></html>
"""


def test_extract_ids_from_listing():
    ids = extract_ids_from_listing(LISTING_HTML)
    assert ("08335F", "FISE") in ids
    assert ("10119F/AN", "FISE") in ids
    assert ("103KW48", "FEI") in ids
    assert all("db_riders" not in i[0] for i in ids)


def test_parse_horse_detail():
    horse = parse_horse_detail(DETAIL_HTML, "08335F", "FISE")
    assert horse.name == "FORRESTH"
    assert horse.birth_year == 2015
    assert horse.sex == "G"
    assert horse.sire_id == "G101"
    assert horse.dam_id == "G103"
    assert horse.sire_name == "GARDU PINTU"


def test_parse_results_table():
    results = parse_results_table(RESULTS_HTML, "08335F", "FISE")
    assert len(results) == 2
    first = results[0]
    assert first.distance_km == 160.0
    assert first.speed_kmh == 18.5
    assert first.status_norm == Status.FINISHER
    second = results[1]
    assert second.status_norm == Status.METABOLIC
