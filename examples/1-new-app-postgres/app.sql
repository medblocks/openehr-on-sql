-- What the growth app writes, as plain SQL. In the app these are the INSERTs of its
-- own data layer, each visit in one transaction.

-- A child is registered: the app gives it an EHR.
INSERT INTO ehr (ehr_id, subject_id, subject_namespace)
VALUES ('2b8f1c3e-5a4d-4e8b-9f61-0c7d2a9e4b10', 'CHILD-0042', 'growth_app');

-- Visit 1, at birth. Each visit is one composition.
BEGIN;
INSERT INTO composition (id, ehr_id, start_time, composer_name)
VALUES ('visit-0042-1', '2b8f1c3e-5a4d-4e8b-9f61-0c7d2a9e4b10', '2026-03-01 08:15:00+01', 'Midwife Rita Okafor');

-- "Birth" is a named event of the template; an empty event_type means "Any event".
INSERT INTO body_weight (id, composition_id, event_type, time, weight_magnitude, weight_units, state_of_dress)
VALUES ('w-1', 'visit-0042-1', 'Birth', '2026-03-01 08:15:00+01', 3.4, 'kg', 'Naked');
INSERT INTO height_length (id, composition_id, event_type, time, height_length_magnitude, height_length_units, position)
VALUES ('h-1', 'visit-0042-1', 'Birth', '2026-03-01 08:15:00+01', 50.5, 'cm', 'Lying');
INSERT INTO head_circumference (id, composition_id, event_type, time, head_circumference_magnitude, head_circumference_units)
VALUES ('hc-1', 'visit-0042-1', 'Birth', '2026-03-01 08:15:00+01', 34.5, 'cm');
COMMIT;

-- Visit 2, at eight weeks.
BEGIN;
INSERT INTO composition (id, ehr_id, start_time, composer_name)
VALUES ('visit-0042-2', '2b8f1c3e-5a4d-4e8b-9f61-0c7d2a9e4b10', '2026-04-26 10:00:00+02', 'Dr. Lena Hoffmann');

INSERT INTO body_weight (id, composition_id, time, weight_magnitude, weight_units, state_of_dress)
VALUES ('w-2', 'visit-0042-2', '2026-04-26 10:05:00+02', 5.1, 'kg', 'Nappy/diaper');
-- Confounding factors may repeat, so they have a table of their own, in order.
INSERT INTO body_weight_confounding_factors (id, body_weight_id, position, confounding_factors)
VALUES ('wcf-1', 'w-2', 1, 'Fed 10 minutes before weighing');
INSERT INTO height_length (id, composition_id, time, height_length_magnitude, height_length_units, position)
VALUES ('h-2', 'visit-0042-2', '2026-04-26 10:05:00+02', 57.0, 'cm', 'Lying');
INSERT INTO head_circumference (id, composition_id, time, head_circumference_magnitude, head_circumference_units)
VALUES ('hc-2', 'visit-0042-2', '2026-04-26 10:05:00+02', 38.2, 'cm');
INSERT INTO body_mass_index (id, composition_id, time, body_mass_index_magnitude, body_mass_index_units, method)
VALUES ('bmi-2', 'visit-0042-2', '2026-04-26 10:05:00+02', 15.7, 'kg/m2', 'Automatic entry');
COMMIT;
