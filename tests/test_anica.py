from endurance_intel.sources.anica_pdf import (
    AnicaCell, link_cells, cells_to_horses,
)


def _tree_cells():
    """Costruisce una griglia pedigree completa a 3 generazioni (7 celle).

    Layout verticale (top): G0 al centro, G1 sopra/sotto, G2 ai bordi.
        gen0: SUBJECT (top 40)
        gen1: SIRE (20), DAM (60)
        gen2: SIRE-SIRE (10), SIRE-DAM (30), DAM-SIRE (50), DAM-DAM (70)
    """
    return [
        AnicaCell(0, 40.0, "SUBJECT", "IT", reg="ITSB 001"),
        AnicaCell(1, 20.0, "SIRE", "IT", reg="ITSB 010"),
        AnicaCell(1, 60.0, "DAM", "IT", reg="ITSB 011"),
        AnicaCell(2, 10.0, "SIRE-SIRE", "FR", reg="FRSB 100"),
        AnicaCell(2, 30.0, "SIRE-DAM", "IT", reg="ITSB 101"),
        AnicaCell(2, 50.0, "DAM-SIRE", "PL", reg="PL102"),
        AnicaCell(2, 70.0, "DAM-DAM", "IT", reg="ITSB 103"),
    ]


def test_link_cells_geometry():
    cells = link_cells(_tree_cells())
    by_name = {c.name: c for c in cells}
    subj = by_name["SUBJECT"]
    assert subj.sire.name == "SIRE"     # piu' in alto
    assert subj.dam.name == "DAM"       # piu' in basso
    assert by_name["SIRE"].sire.name == "SIRE-SIRE"
    assert by_name["SIRE"].dam.name == "SIRE-DAM"
    assert by_name["DAM"].sire.name == "DAM-SIRE"
    assert by_name["DAM"].dam.name == "DAM-DAM"


def test_cells_to_horses_links_ids():
    cells = link_cells(_tree_cells())
    horses = cells_to_horses(cells)
    subj = next(h for h in horses if h.name == "SUBJECT")
    assert subj.id_type == "ANICA"
    assert subj.sire_id == "ITSB010"
    assert subj.dam_id == "ITSB011"
    assert subj.sire_name == "SIRE"
    # ID stabile dal codice registro (senza spazi)
    ss = next(h for h in horses if h.name == "SIRE-SIRE")
    assert ss.horse_id == "FRSB100"


def test_horse_id_fallback_to_name_country():
    c = AnicaCell(0, 0.0, "NONAME", "AO")  # nessun reg
    assert c.horse_id() == "NONAME|AO"
