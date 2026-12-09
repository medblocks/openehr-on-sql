-- One patient, one visit, two blood pressure readings, in the tables of the
-- Blood Pressure contract. Columns the template leaves optional may be empty,
-- but every column must exist.

CREATE TABLE ehr (
  ehr_id            VARCHAR NOT NULL PRIMARY KEY,
  subject_id        VARCHAR NOT NULL,
  subject_namespace VARCHAR NOT NULL
);

CREATE TABLE composition (
  id            VARCHAR NOT NULL PRIMARY KEY,
  ehr_id        VARCHAR NOT NULL REFERENCES ehr (ehr_id),
  start_time    TIMESTAMPTZ NOT NULL,
  end_time      TIMESTAMPTZ,
  composer_name VARCHAR NOT NULL
);

CREATE TABLE blood_pressure (
  id                             VARCHAR NOT NULL PRIMARY KEY,
  composition_id                 VARCHAR NOT NULL REFERENCES composition (id),
  event_type                     VARCHAR,
  time                           TIMESTAMPTZ NOT NULL,
  systolic                       DOUBLE,
  diastolic                      DOUBLE,
  mean_arterial_pressure         DOUBLE,
  pulse_pressure                 DOUBLE,
  clinical_interpretation        VARCHAR,
  comment                        VARCHAR,
  position                       VARCHAR,
  confounding_factors            VARCHAR,
  sleep_status                   VARCHAR,
  tilt                           DOUBLE,
  cuff_size                      VARCHAR,
  location_of_measurement        VARCHAR,
  method                         VARCHAR,
  mean_arterial_pressure_formula VARCHAR,
  systolic_pressure_formula      VARCHAR,
  diastolic_pressure_formula     VARCHAR,
  diastolic_endpoint             VARCHAR
);

INSERT INTO ehr VALUES
  ('7d44b88c-4199-4bad-97dc-d78268e01398', 'MRN-1001', 'hospital_mrn');

INSERT INTO composition VALUES
  ('visit-1', '7d44b88c-4199-4bad-97dc-d78268e01398', '2026-03-01 09:00:00+01:00', NULL, 'Dr. Asha Rao');

INSERT INTO blood_pressure (id, composition_id, time, systolic, diastolic, position, cuff_size, method, comment) VALUES
  ('bp-1', 'visit-1', '2026-03-01 09:05:00+01:00', 142, 91, 'Sitting', 'Adult', 'Auscultation', NULL),
  ('bp-2', 'visit-1', '2026-03-01 09:10:00+01:00', 138, 88, 'Sitting', 'Adult', 'Auscultation', 'After 5 minutes of rest');
