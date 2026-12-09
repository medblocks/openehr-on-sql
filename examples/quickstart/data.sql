-- One patient, one visit, two blood pressure readings, for the tables of the
-- Blood Pressure contract. Columns the template leaves optional are left empty.

INSERT INTO ehr VALUES
  ('7d44b88c-4199-4bad-97dc-d78268e01398', 'MRN-1001', 'hospital_mrn');

INSERT INTO composition VALUES
  ('visit-1', '7d44b88c-4199-4bad-97dc-d78268e01398', '2026-03-01 09:00:00+01:00', NULL, 'Dr. Asha Rao');

INSERT INTO blood_pressure (id, composition_id, time, systolic, diastolic, position, cuff_size, method, comment) VALUES
  ('bp-1', 'visit-1', '2026-03-01 09:05:00+01:00', 142, 91, 'Sitting', 'Adult', 'Auscultation', NULL),
  ('bp-2', 'visit-1', '2026-03-01 09:10:00+01:00', 138, 88, 'Sitting', 'Adult', 'Auscultation', 'After 5 minutes of rest');
