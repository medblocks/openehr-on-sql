-- Two patients with coded diagnoses validated against external FHIR value sets
-- (SNOMED CT condition-severity, HL7 condition-clinical, SNOMED CT body-site,
-- and German KBV Diagnosesicherheit / Seitenlokalisation).

INSERT INTO ehr VALUES
  ('11111111-1111-4111-8111-111111111111', 'PAT-1001', 'hospital_mrn'),
  ('22222222-2222-4222-8222-222222222222', 'PAT-1002', 'hospital_mrn');

INSERT INTO composition (id, ehr_id, start_time, end_time, composer_name, other_context_bericht_id, other_context_status) VALUES
  ('comp-1', '11111111-1111-4111-8111-111111111111', '2026-03-01 10:00:00+00:00', NULL, 'Dr. Hannah Weber', 'RPT-001', 'final'),
  ('comp-2', '22222222-2222-4222-8222-222222222222', '2026-03-02 14:30:00+00:00', NULL, 'Dr. Lukas Meyer', 'RPT-002', 'final');

INSERT INTO diagnose (
  id, composition_id,
  kodierte_diagnose, kodierte_diagnose_code, kodierte_diagnose_terminology,
  schweregrad, schweregrad_code, schweregrad_terminology,
  diagnosesicherheit, diagnosesicherheit_code, diagnosesicherheit_terminology
) VALUES
  (
    'diag-1', 'comp-1',
    'Pneumonie, nicht näher bezeichnet', 'J18.9', 'ICD-10-GM',
    'Moderate', '6736007', 'http://snomed.info/sct',
    'Gesicherte Diagnose', 'G', 'https://fhir.kbv.de/CodeSystem/KBV_CS_SFHIR_ICD_DIAGNOSESICHERHEIT'
  ),
  (
    'diag-2', 'comp-2',
    'Fraktur des Femurschaftes', 'S72.3', 'ICD-10-GM',
    'Severe', '24484000', 'http://snomed.info/sct',
    'Gesicherte Diagnose', 'G', 'https://fhir.kbv.de/CodeSystem/KBV_CS_SFHIR_ICD_DIAGNOSESICHERHEIT'
  );

INSERT INTO diagnose_anatomische_lokalisation (
  id, diagnose_id,
  name_der_korperstelle, name_der_korperstelle_code, name_der_korperstelle_terminology,
  lateralitat, lateralitat_code, lateralitat_terminology
) VALUES
  (
    'loc-1', 'diag-1',
    'Lung structure', '39607008', 'http://snomed.info/sct',
    'Rechts', 'R', 'https://fhir.kbv.de/CodeSystem/KBV_CS_SFHIR_ICD_SEITENLOKALISATION'
  ),
  (
    'loc-2', 'diag-2',
    'Bone structure of femur', '71341001', 'http://snomed.info/sct',
    'Links', 'L', 'https://fhir.kbv.de/CodeSystem/KBV_CS_SFHIR_ICD_SEITENLOKALISATION'
  );

INSERT INTO diagnose_klinischer_status (
  id, diagnose_id,
  klinischer_status, klinischer_status_code, klinischer_status_terminology
) VALUES
  (
    'stat-1', 'diag-1',
    'Active', 'active', 'http://terminology.hl7.org/CodeSystem/condition-clinical'
  ),
  (
    'stat-2', 'diag-2',
    'Active', 'active', 'http://terminology.hl7.org/CodeSystem/condition-clinical'
  );
