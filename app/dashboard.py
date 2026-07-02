"""Dashboard Streamlit per Endurance Intel.

Avvio:
    pip install -e ".[app]"
    streamlit run app/dashboard.py

Se il database e' vuoto, usa il pulsante per caricare il dataset di esempio.
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

# Rende importabile il pacchetto quando si lancia "streamlit run app/dashboard.py"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from endurance_intel.config import DEFAULT_DB_PATH  # noqa: E402
from endurance_intel.store import database as db  # noqa: E402
from endurance_intel.analytics.producers import producer_ranking  # noqa: E402
from endurance_intel.analytics.inbreeding import coi_for_mating  # noqa: E402
from endurance_intel.analytics.eliminations import (  # noqa: E402
    elimination_patterns, bloodline_health,
)

st.set_page_config(page_title="Endurance Intel", page_icon="🐎", layout="wide")


def _db_stats(db_path):
    db.init_db(db_path)
    conn = db.connect(db_path)
    try:
        h = conn.execute("SELECT COUNT(*) AS n FROM horses").fetchone()["n"]
        r = conn.execute("SELECT COUNT(*) AS n FROM race_results").fetchone()["n"]
    finally:
        conn.close()
    return h, r


def _horse_names(db_path):
    conn = db.connect(db_path)
    try:
        rows = conn.execute(
            "SELECT name, horse_id, id_type FROM horses "
            "WHERE name IS NOT NULL ORDER BY name"
        ).fetchall()
    finally:
        conn.close()
    return [(r["name"], r["horse_id"], r["id_type"]) for r in rows]


st.title("🐎 Endurance Intel")
st.caption("Intelligence genealogico-prestazionale per allevatori e team endurance")

db_path = st.sidebar.text_input("Database", str(DEFAULT_DB_PATH))
n_horses, n_results = _db_stats(db_path)
st.sidebar.metric("Cavalli", n_horses)
st.sidebar.metric("Risultati gara", n_results)

if n_horses == 0:
    st.warning("Database vuoto.")
    if st.button("Carica dataset di esempio"):
        from endurance_intel.sample_data import load_sample
        summary = load_sample(db_path)
        st.success(f"Caricati {summary['horses']} cavalli e {summary['results']} risultati.")
        st.rerun()
    st.stop()

tab1, tab2, tab3 = st.tabs(["📈 Riproduttori", "🧬 Accoppiamento (COI)", "🩺 Salute"])

with tab1:
    st.subheader("Produttivita' dei riproduttori")
    c1, c2, c3 = st.columns(3)
    role = c1.selectbox("Ruolo", ["sire", "dam"], format_func=lambda x: "Stalloni" if x == "sire" else "Fattrici")
    min_off = c2.slider("Min. figli", 1, 10, 2)
    order_by = c3.selectbox("Ordina per", [
        "long_distance_finish_rate", "finish_rate", "avg_speed_kmh",
        "total_starts", "n_offspring",
    ])
    stats = producer_ranking(role=role, min_offspring=min_off,
                             order_by=order_by, db_path=db_path)
    data = [s.as_dict() for s in stats]
    if data:
        try:
            import pandas as pd
            df = pd.DataFrame(data)
            st.dataframe(df, use_container_width=True, hide_index=True)
            st.bar_chart(df.set_index("parent_name")[order_by])
        except ImportError:
            st.table(data)
    else:
        st.info("Nessun riproduttore con abbastanza figli.")

with tab2:
    st.subheader("COI atteso di un accoppiamento")
    names = _horse_names(db_path)
    if names:
        labels = [n[0] for n in names]
        c1, c2 = st.columns(2)
        sire = c1.selectbox("Stallone", labels, key="sire")
        dam = c2.selectbox("Fattrice", labels, key="dam", index=min(1, len(labels) - 1))
        sire_ref = next(n for n in names if n[0] == sire)
        dam_ref = next(n for n in names if n[0] == dam)
        coi = coi_for_mating(sire_ref[1], sire_ref[2], dam_ref[1], dam_ref[2], db_path=db_path)
        st.metric("COI atteso della prole", f"{coi * 100:.2f}%")
        if coi >= 0.0625:
            st.error("Consanguineita' alta (>= 6.25%). Sconsigliato.")
        elif coi >= 0.03125:
            st.warning("Consanguineita' moderata (>= 3.125%).")
        else:
            st.success("Consanguineita' bassa.")

with tab3:
    st.subheader("Pattern di eliminazioni")
    patterns = elimination_patterns(db_path=db_path)
    cols = st.columns(len(patterns["counts"]))
    for col, (status, n) in zip(cols, patterns["counts"].items()):
        col.metric(status, n, f"{patterns['pct'][status] * 100:.0f}%")
    st.divider()
    st.subheader("Salute della prole per linea (piu' sane in alto)")
    role2 = st.selectbox("Ruolo", ["sire", "dam"], key="health_role")
    health = bloodline_health(role=role2, min_starts=3, db_path=db_path)
    if health:
        try:
            import pandas as pd
            st.dataframe(pd.DataFrame(health), use_container_width=True, hide_index=True)
        except ImportError:
            st.table(health)
    else:
        st.info("Dati insufficienti.")
