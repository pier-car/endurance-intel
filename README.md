# Endurance Intel

Intelligence genealogico-prestazionale per l'endurance equestre.

A differenza dei semplici database di risultati, questo progetto **incrocia
pedigree + prestazioni + salute** per rispondere alle domande che interessano
davvero ad allevatori, compratori e team:

- Quali **stalloni / fattrici** producono figli con alto tasso di *finisher*
  e buona attitudine alle lunghe distanze (160 km)?
- Qual è il **coefficiente di consanguineità (COI)** di un accoppiamento?
- Quali **linee di sangue** tendono a eliminazioni *metaboliche* vs *zoppie (GAIT)*?

## Architettura

```
sources/      un adapter per fonte (Endurance Online, FEI, ANICA, ...)
fetch/        client HTTP "polite" (requests) + renderer browser (Playwright)
core/         modelli dati, risoluzione identità FISE/FEI, normalizzazione
store/        SQLite (schema + accesso); predisposto a Postgres/DuckDB
pipelines/    orchestrazione: seed -> pedigree (ricorsivo) -> performance
analytics/    il cuore: produttivita riproduttori, COI, pattern eliminazioni
app/          dashboard Streamlit per appassionati e allevatori
```

### Perche' Playwright?

Il sito `enduranceonline.it` e' protetto da un **WAF anti-bot** (risponde
`HTTP 999` alle richieste non-browser) e le pagine di dettaglio caricano i dati
via **JavaScript**. Un semplice `requests` non basta: serve un browser reale.
L'adapter Endurance Online usa quindi Playwright. Le fonti che espongono HTML
statico o API possono invece usare il client `requests`.

> **Nota legale/etica.** Lo stesso EOL indica *"For official data refer to
> official Federations"*. Rispetta `robots.txt`, i ToS e il GDPR (i nomi di
> proprietari/cavalieri sono dati personali). La via migliore e' un accordo
> con le federazioni / EOL / ANICA. Lo scraping va usato solo "polite" e per
> dati non personali.

## Avvio rapido (demo offline, nessuna rete)

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows
pip install -e .

# Carica un dataset di esempio (4 generazioni, risultati gara) e vedi le analisi
endurance-intel demo
endurance-intel producers --min-offspring 2
endurance-intel coi --sire GARDU_PINTU --dam PRISCILLA
endurance-intel eliminations

# Dashboard interattiva
pip install -e ".[app]"
streamlit run app/dashboard.py
```

## Scraping reale (richiede browser)

```bash
pip install -e ".[browser]"
python -m playwright install chromium

endurance-intel seed          # FASE 1: raccoglie ID dalle classifiche elite
endurance-intel pedigree      # FASE 2: anagrafica + genealogia ricorsiva
endurance-intel performance   # FASE 3: risultati gara
```

Il database (`data/endurance.db`) e' l'unico output condiviso da tutte le fasi.

## Provare su un cavallo reale (es. Quabis II)

Quabis II e' su Endurance Online con FISE `04054N` (e FEI `105AG24`). Due strade:

### A) Genealogia da ANICA (consigliata per il COI)

ANICA e' la fonte autorevole del pedigree. Scarica il PDF del pedigree da
`anicahorse.org` (es. *Quabis Secondo*) e importalo:

```bash
pip install -e ".[anica]"
endurance-intel import-anica "C:\percorso\QUABIS_SECONDO.pdf"
endurance-intel coi --horse "QUABIS SECONDO"          # consanguineita' del cavallo
endurance-intel coi --sire "ZAIMES" --dam "ARBATAX"    # COI di un accoppiamento
endurance-intel info
```

L'importatore ricostruisce l'albero dal PDF (colonna = generazione, posizione
verticale = padre/madre) usando i codici registro ANICA/ITSB come ID stabili.

### B) Prestazioni da Endurance Online

```bash
pip install -e ".[browser]"
python -m playwright install chromium
# lo scraper apre un browser reale (necessario per il WAF anti-bot)
endurance-intel run-all --limit 50
```

> Se un parser non estrae qualcosa, il markup del sito e' cambiato: apri una
> issue con l'HTML della pagina e si aggiornano i selettori (coperti da test).

## Pubblicare su GitHub

```bash
# opzione 1 — GitHub CLI
gh repo create endurance-intel --public --source . --remote origin --push

# opzione 2 — repo creato dal sito, poi:
git remote add origin https://github.com/<utente>/endurance-intel.git
git branch -M main
git push -u origin main
```

## Test

```bash
pip install -e ".[dev]"
pytest -q
```
