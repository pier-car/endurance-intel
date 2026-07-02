-- Schema SQLite di Endurance Intel.
-- Creato automaticamente da store.database.init_db().

PRAGMA foreign_keys = ON;

-- Coda di lavoro per lo scraping ricorsivo (FASE 1/2).
CREATE TABLE IF NOT EXISTS work_queue (
    horse_id    TEXT NOT NULL,
    id_type     TEXT NOT NULL CHECK (id_type IN ('FISE', 'FEI')),
    status      TEXT NOT NULL DEFAULT 'PENDING'
                CHECK (status IN ('PENDING', 'IN_PROGRESS', 'COMPLETED', 'FAILED')),
    source      TEXT,
    error       TEXT,
    attempts    INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (horse_id, id_type)
);
CREATE INDEX IF NOT EXISTS idx_queue_status ON work_queue(status);

-- Anagrafica + riferimenti genealogici (FASE 2).
CREATE TABLE IF NOT EXISTS horses (
    horse_id      TEXT NOT NULL,
    id_type       TEXT NOT NULL CHECK (id_type IN ('FISE', 'FEI', 'ANICA', 'INTERNAL')),
    name          TEXT,
    birth_year    INTEGER,
    sex           TEXT,
    breed         TEXT,
    country       TEXT,
    sire_id       TEXT,
    sire_id_type  TEXT,
    sire_name     TEXT,
    dam_id        TEXT,
    dam_id_type   TEXT,
    dam_name      TEXT,
    source_url    TEXT,
    fetched_at    TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (horse_id, id_type)
);
CREATE INDEX IF NOT EXISTS idx_horses_sire ON horses(sire_id, sire_id_type);
CREATE INDEX IF NOT EXISTS idx_horses_dam ON horses(dam_id, dam_id_type);
CREATE INDEX IF NOT EXISTS idx_horses_name ON horses(name);

-- Risultati gara (FASE 3).
CREATE TABLE IF NOT EXISTS race_results (
    horse_id      TEXT NOT NULL,
    id_type       TEXT NOT NULL CHECK (id_type IN ('FISE', 'FEI', 'ANICA', 'INTERNAL')),
    race_date     TEXT,
    race_name     TEXT,
    distance_km   REAL,
    speed_kmh     REAL,
    position      TEXT,
    status_raw    TEXT,
    status_norm   TEXT,
    source_url    TEXT,
    fetched_at    TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (horse_id, id_type, race_date, race_name)
);
CREATE INDEX IF NOT EXISTS idx_results_horse ON race_results(horse_id, id_type);
CREATE INDEX IF NOT EXISTS idx_results_status ON race_results(status_norm);

-- Risoluzione identita': collega alias (FISE/FEI) a un UUID interno.
CREATE TABLE IF NOT EXISTS horse_identity (
    alias_key    TEXT PRIMARY KEY,   -- es. 'FISE:10119F/AN'
    internal_id  TEXT NOT NULL,      -- UUID condiviso dagli alias dello stesso cavallo
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_identity_internal ON horse_identity(internal_id);
