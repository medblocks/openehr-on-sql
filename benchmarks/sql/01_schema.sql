-- Basic tables compiled from tests/templates/growth_chart.opt (ODCS contract: tests/contracts/growth_chart.yaml).
-- Constraints (PKs, FKs, UNIQUE, CHECK) are applied separately in 02_constraints.sql.
-- Performance indexes are applied separately in 03_indexes.sql.

CREATE TABLE IF NOT EXISTS ehr (
    ehr_id             TEXT NOT NULL,
    subject_id         TEXT NOT NULL,
    subject_namespace  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS composition (
    id                 TEXT NOT NULL,
    ehr_id             TEXT NOT NULL,
    start_time         TIMESTAMPTZ NOT NULL,
    end_time           TIMESTAMPTZ,
    composer_name      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS body_weight (
    id                 TEXT NOT NULL,
    composition_id     TEXT NOT NULL,
    event_type         TEXT,
    time               TIMESTAMPTZ NOT NULL,
    weight_magnitude   DOUBLE PRECISION NOT NULL,
    weight_units       TEXT NOT NULL,
    comment            TEXT,
    state_of_dress     TEXT
);

CREATE TABLE IF NOT EXISTS body_weight_confounding_factors (
    id                  TEXT NOT NULL,
    body_weight_id      TEXT NOT NULL,
    position            INTEGER NOT NULL,
    confounding_factors TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS height_length (
    id                      TEXT NOT NULL,
    composition_id          TEXT NOT NULL,
    event_type              TEXT,
    time                    TIMESTAMPTZ NOT NULL,
    height_length_magnitude DOUBLE PRECISION NOT NULL,
    height_length_units     TEXT NOT NULL,
    comment                 TEXT,
    position                TEXT,
    confounding_factors     TEXT
);

CREATE TABLE IF NOT EXISTS body_mass_index (
    id                        TEXT NOT NULL,
    composition_id            TEXT NOT NULL,
    time                      TIMESTAMPTZ NOT NULL,
    body_mass_index_magnitude DOUBLE PRECISION NOT NULL,
    body_mass_index_units     TEXT NOT NULL,
    clinical_interpretation   TEXT,
    comment                   TEXT,
    confounding_factors       TEXT,
    method                    TEXT,
    formula                   TEXT
);

CREATE TABLE IF NOT EXISTS head_circumference (
    id                           TEXT NOT NULL,
    composition_id               TEXT NOT NULL,
    event_type                   TEXT,
    time                         TIMESTAMPTZ NOT NULL,
    head_circumference_magnitude DOUBLE PRECISION,
    head_circumference_units     TEXT,
    comment                      TEXT
);

CREATE TABLE IF NOT EXISTS head_circumference_confounding_factors (
    id                    TEXT NOT NULL,
    head_circumference_id TEXT NOT NULL,
    confounding_factors   TEXT NOT NULL
);
