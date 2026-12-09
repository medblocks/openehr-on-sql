-- The edge of the clinic application: views that present its data in the tables of the
-- Blood Pressure contract. The application and its tables do not change.
USE Clinic;
GO
CREATE SCHEMA openehr;
GO

-- One EHR per patient. The clinic has no UUID for a patient, so the view derives a stable one
-- from the MRN: the same MRN always gives the same ehr_id.
CREATE VIEW openehr.ehr AS
SELECT
  LOWER(CONVERT(varchar(36), CONVERT(uniqueidentifier, HASHBYTES('MD5', 'clinic_mrn:' + p.MRN)))) AS ehr_id,
  p.MRN        AS subject_id,
  'clinic_mrn' AS subject_namespace
FROM dbo.Patients AS p;
GO

-- One composition per visit that recorded a blood pressure. The clinic stores local time
-- without an offset; AT TIME ZONE says which zone that is.
CREATE VIEW openehr.composition AS
SELECT
  CONCAT('visit-', v.VisitID) AS id,
  LOWER(CONVERT(varchar(36), CONVERT(uniqueidentifier, HASHBYTES('MD5', 'clinic_mrn:' + p.MRN)))) AS ehr_id,
  v.VisitStart AT TIME ZONE 'W. Europe Standard Time' AS start_time,
  v.VisitEnd   AT TIME ZONE 'W. Europe Standard Time' AS end_time,
  v.ProviderName AS composer_name
FROM dbo.Visits AS v
JOIN dbo.Patients AS p ON p.PatientID = v.PatientID
WHERE EXISTS (SELECT 1 FROM dbo.Vitals AS x
              WHERE x.VisitID = v.VisitID AND (x.BPSys IS NOT NULL OR x.BPDia IS NOT NULL));
GO

-- One row per reading. Every column of the contract is present; the ones the clinic
-- does not record are NULL.
CREATE VIEW openehr.blood_pressure AS
SELECT
  CONCAT('vitals-', x.VitalID) AS id,
  CONCAT('visit-', x.VisitID)  AS composition_id,
  CAST(NULL AS nvarchar(50))   AS event_type,       -- empty: "Any event"
  x.TakenAt AT TIME ZONE 'W. Europe Standard Time' AS time,
  CAST(x.BPSys AS float)       AS systolic,
  CAST(x.BPDia AS float)       AS diastolic,
  CAST(NULL AS float)          AS mean_arterial_pressure,
  CAST(NULL AS float)          AS pulse_pressure,
  CAST(NULL AS nvarchar(max))  AS clinical_interpretation,
  x.Notes                      AS comment,
  CASE x.BPPosition            -- the app's codes, as the template's terms
    WHEN 'S' THEN 'Sitting'
    WHEN 'T' THEN 'Standing'
    WHEN 'L' THEN 'Lying'
  END                          AS position,          -- '?' and anything else: not recorded
  CAST(NULL AS nvarchar(max))  AS confounding_factors,
  CAST(NULL AS nvarchar(50))   AS sleep_status,
  CAST(NULL AS float)          AS tilt,
  CAST(NULL AS nvarchar(50))   AS cuff_size,
  CAST(NULL AS nvarchar(max))  AS location_of_measurement,
  CAST(NULL AS nvarchar(50))   AS method,
  CAST(NULL AS nvarchar(max))  AS mean_arterial_pressure_formula,
  CAST(NULL AS nvarchar(max))  AS systolic_pressure_formula,
  CAST(NULL AS nvarchar(max))  AS diastolic_pressure_formula,
  CAST(NULL AS nvarchar(50))   AS diastolic_endpoint
FROM dbo.Vitals AS x
WHERE x.BPSys IS NOT NULL OR x.BPDia IS NOT NULL;
GO

-- A login that can read the views and nothing else. Its default schema is openehr, so the
-- contract's tables are found by their plain names, as the contract's SQL rules write them.
IF NOT EXISTS (SELECT 1 FROM sys.server_principals WHERE name = 'openehr_reader')
  CREATE LOGIN openehr_reader WITH PASSWORD = 'Reader-Passw0rd';
GO
CREATE USER openehr_reader FOR LOGIN openehr_reader WITH DEFAULT_SCHEMA = openehr;
GRANT SELECT ON SCHEMA::openehr TO openehr_reader;
GO
