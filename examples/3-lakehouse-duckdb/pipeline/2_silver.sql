-- Silver: the tables of the NEWS2 contract (news2.yaml). This is where the sources meet:
-- patients are linked to beds, monitor readings to the obs round they belong to, and the
-- NEWS2 score is computed. The contract is tested on these tables.

CREATE SCHEMA IF NOT EXISTS silver;

-- The local times of the hospital's systems are Europe/London.
CREATE OR REPLACE TEMP MACRO local_time(t) AS timezone('Europe/London', CAST(t AS TIMESTAMP));
-- A stable ehr_id for each patient, derived from the MRN.
CREATE OR REPLACE TEMP MACRO ehr_uuid(mrn) AS
  regexp_replace(md5('hospital_mrn:' || mrn), '^(.{8})(.{4})(.{4})(.{4})(.{12})$', '\1-\2-\3-\4-\5');

-- Admissions, cleaned. Not a table of the contract: silver can hold other tables too.
CREATE OR REPLACE TABLE silver.admission AS
SELECT encounter_no, mrn, bed,
       local_time(admitted_at) AS admitted_at,
       local_time(NULLIF(discharged_at, '')) AS discharged_at
FROM bronze.admissions;

CREATE TEMP VIEW rounds AS
SELECT round_id, mrn, local_time(recorded_at) AS recorded_at, nurse, acvpu,
       CAST(spo2_scale AS INTEGER) AS spo2_scale, on_oxygen = 'Y' AS on_oxygen,
       NULLIF(o2_device, '') AS o2_device, CAST(NULLIF(o2_flow_lpm, '') AS DOUBLE) AS o2_flow_lpm
FROM bronze.obs_rounds;

-- Each monitor reading goes to the patient in that bed at that time, and to that patient's
-- obs round when it was taken in the 15 minutes around the round. A reading with no
-- patient (an empty bed) or no round is not part of any assessment.
CREATE TEMP VIEW readings AS
SELECT r.round_id, CAST(m.ts AS TIMESTAMPTZ) AS taken_at, m.code, CAST(m.value AS DOUBLE) AS value
FROM bronze.monitor_feed AS m
JOIN silver.admission AS a
  ON a.bed = m.bed
 AND CAST(m.ts AS TIMESTAMPTZ) >= a.admitted_at
 AND (a.discharged_at IS NULL OR CAST(m.ts AS TIMESTAMPTZ) < a.discharged_at)
JOIN rounds AS r
  ON r.mrn = a.mrn
 AND CAST(m.ts AS TIMESTAMPTZ) BETWEEN r.recorded_at - INTERVAL 15 MINUTE AND r.recorded_at + INTERVAL 15 MINUTE;

-- The latest value of each kind for each round, side by side.
CREATE TEMP VIEW round_vitals AS
SELECT round_id,
       arg_max(value, taken_at) FILTER (code = 'RR')    AS rr,
       arg_max(value, taken_at) FILTER (code = 'SPO2')  AS spo2,
       arg_max(value, taken_at) FILTER (code = 'HR')    AS hr,
       arg_max(value, taken_at) FILTER (code = 'NBP-S') AS sys,
       arg_max(value, taken_at) FILTER (code = 'NBP-D') AS dia,
       arg_max(value, taken_at) FILTER (code = 'TEMP')  AS temp,
       max(taken_at) FILTER (code = 'RR')    AS rr_at,
       max(taken_at) FILTER (code = 'SPO2')  AS spo2_at,
       max(taken_at) FILTER (code = 'HR')    AS hr_at,
       max(taken_at) FILTER (code = 'NBP-S') AS bp_at,
       max(taken_at) FILTER (code = 'TEMP')  AS temp_at
FROM readings
GROUP BY round_id;

-- The contract's tables ---------------------------------------------------------------

CREATE OR REPLACE TABLE silver.ehr AS
  SELECT DISTINCT ehr_uuid(mrn) AS ehr_id, mrn AS subject_id, 'hospital_mrn' AS subject_namespace
  FROM silver.admission
  WHERE mrn IN (SELECT mrn FROM rounds);

CREATE OR REPLACE TABLE silver.composition AS
  SELECT round_id AS id, ehr_uuid(mrn) AS ehr_id, recorded_at AS start_time,
         CAST(NULL AS TIMESTAMPTZ) AS end_time, nurse AS composer_name
  FROM rounds;

CREATE OR REPLACE TABLE silver.respiration AS
  SELECT round_id || '-rr' AS id, round_id AS composition_id, rr_at AS time, rr AS rate
  FROM round_vitals WHERE rr IS NOT NULL;

CREATE OR REPLACE TABLE silver.pulse_oximetry AS
  SELECT round_id || '-spo2' AS id, round_id AS composition_id, spo2_at AS time,
         spo2 AS spo2_numerator, 100.0 AS spo2_denominator
  FROM round_vitals WHERE spo2 IS NOT NULL;

CREATE OR REPLACE TABLE silver.pulse_oximetry_inspired_oxygen AS
  SELECT round_id || '-o2' AS id, round_id || '-spo2' AS pulse_oximetry_id,
         CASE WHEN on_oxygen THEN o2_flow_lpm END AS flow_rate_magnitude,
         CASE WHEN on_oxygen THEN 'l/min' END AS flow_rate_units,
         CAST(NULL AS DOUBLE) AS fio2_numerator, CAST(NULL AS DOUBLE) AS fio2_denominator,
         CAST(NULL AS DOUBLE) AS percent_o2_numerator, CAST(NULL AS DOUBLE) AS percent_o2_denominator,
         NOT on_oxygen AS on_air
  FROM rounds JOIN round_vitals USING (round_id)
  WHERE spo2 IS NOT NULL;

CREATE OR REPLACE TABLE silver.pulse_oximetry_inspired_oxygen_method_of_oxygen_delivery AS
  SELECT round_id || '-o2-method' AS id, round_id || '-o2' AS pulse_oximetry_inspired_oxygen_id,
         o2_device AS method_of_oxygen_delivery
  FROM rounds JOIN round_vitals USING (round_id)
  WHERE spo2 IS NOT NULL AND on_oxygen AND o2_device IS NOT NULL;

CREATE OR REPLACE TABLE silver.blood_pressure AS
  SELECT round_id || '-bp' AS id, round_id AS composition_id, CAST(NULL AS VARCHAR) AS event_type,
         bp_at AS time, sys AS systolic, dia AS diastolic,
         CAST(NULL AS VARCHAR) AS position, CAST(NULL AS VARCHAR) AS location_of_measurement
  FROM round_vitals WHERE sys IS NOT NULL;

CREATE OR REPLACE TABLE silver.pulse_heart_beat AS
  SELECT round_id || '-hr' AS id, round_id AS composition_id, CAST(NULL AS VARCHAR) AS event_type,
         hr_at AS time, CAST(NULL AS VARCHAR) AS width, hr AS rate
  FROM round_vitals WHERE hr IS NOT NULL;

CREATE OR REPLACE TABLE silver.body_temperature AS
  SELECT round_id || '-temp' AS id, round_id AS composition_id, temp_at AS time,
         temp AS temperature_magnitude, 'Cel' AS temperature_units
  FROM round_vitals WHERE temp IS NOT NULL;

CREATE OR REPLACE TABLE silver.acvpu_scale AS
  SELECT round_id || '-acvpu' AS id, round_id AS composition_id, recorded_at AS time,
         CASE acvpu WHEN 'A' THEN 'Alert' WHEN 'C' THEN 'Confusion' WHEN 'V' THEN 'Voice'
                    WHEN 'P' THEN 'Pain' WHEN 'U' THEN 'Unresponsive' END AS acvpu
  FROM rounds WHERE acvpu IS NOT NULL;

-- The NEWS2 score, from the Royal College of Physicians' chart. Each parameter is an
-- ordinal of the template: its points and the band it was scored in.
CREATE TEMP TABLE scored AS
SELECT
  round_id, recorded_at,
  CASE WHEN rr <= 8 THEN 3 WHEN rr <= 11 THEN 1 WHEN rr <= 20 THEN 0 WHEN rr <= 24 THEN 2 ELSE 3 END AS rr_points,
  CASE WHEN rr <= 8 THEN '≤8' WHEN rr <= 11 THEN '9-11' WHEN rr <= 20 THEN '12-20' WHEN rr <= 24 THEN '21-24' ELSE '≥25' END AS rr_band,
  CASE WHEN spo2_scale = 1 THEN
    CASE WHEN spo2 <= 91 THEN 3 WHEN spo2 <= 93 THEN 2 WHEN spo2 <= 95 THEN 1 ELSE 0 END END AS s1_points,
  CASE WHEN spo2_scale = 1 THEN
    CASE WHEN spo2 <= 91 THEN '≤91' WHEN spo2 <= 93 THEN '92-93' WHEN spo2 <= 95 THEN '94-95' ELSE '≥96' END END AS s1_band,
  CASE WHEN spo2_scale = 2 THEN
    CASE WHEN spo2 <= 83 THEN 3 WHEN spo2 <= 85 THEN 2 WHEN spo2 <= 87 THEN 1
         WHEN spo2 <= 92 OR NOT on_oxygen THEN 0
         WHEN spo2 <= 94 THEN 1 WHEN spo2 <= 96 THEN 2 ELSE 3 END END AS s2_points,
  CASE WHEN spo2_scale = 2 THEN
    CASE WHEN spo2 <= 83 THEN '≤83' WHEN spo2 <= 85 THEN '84-85' WHEN spo2 <= 87 THEN '86-87'
         WHEN spo2 <= 92 OR NOT on_oxygen THEN '88-92 or ≥93 on air'
         WHEN spo2 <= 94 THEN '93-94 on oxygen' WHEN spo2 <= 96 THEN '95-96 on oxygen' ELSE '≥97 on oxygen' END END AS s2_band,
  CASE WHEN on_oxygen THEN 2 ELSE 0 END AS o2_points,
  CASE WHEN on_oxygen THEN 'Oxygen' ELSE 'Air' END AS o2_band,
  CASE WHEN sys <= 90 THEN 3 WHEN sys <= 100 THEN 2 WHEN sys <= 110 THEN 1 WHEN sys <= 219 THEN 0 ELSE 3 END AS sys_points,
  CASE WHEN sys <= 90 THEN '≤90' WHEN sys <= 100 THEN '91-100' WHEN sys <= 110 THEN '101-110' WHEN sys <= 219 THEN '111-219' ELSE '≥220' END AS sys_band,
  CASE WHEN hr <= 40 THEN 3 WHEN hr <= 50 THEN 1 WHEN hr <= 90 THEN 0 WHEN hr <= 110 THEN 1 WHEN hr <= 130 THEN 2 ELSE 3 END AS hr_points,
  CASE WHEN hr <= 40 THEN '≤40' WHEN hr <= 50 THEN '41-50' WHEN hr <= 90 THEN '51-90' WHEN hr <= 110 THEN '91-110' WHEN hr <= 130 THEN '111-130' ELSE '≥131' END AS hr_band,
  CASE WHEN acvpu = 'A' THEN 0 ELSE 3 END AS acvpu_points,
  CASE WHEN acvpu = 'A' THEN 'Alert' ELSE 'C, V, P or U' END AS acvpu_band,
  CASE WHEN temp <= 35.0 THEN 3 WHEN temp <= 36.0 THEN 1 WHEN temp <= 38.0 THEN 0 WHEN temp <= 39.0 THEN 1 ELSE 2 END AS temp_points,
  CASE WHEN temp <= 35.0 THEN '≤35.0' WHEN temp <= 36.0 THEN '35.1-36.0' WHEN temp <= 38.0 THEN '36.1-38.0' WHEN temp <= 39.0 THEN '38.1-39.0' ELSE '≥39.1' END AS temp_band
FROM rounds JOIN round_vitals USING (round_id);

CREATE OR REPLACE TABLE silver.national_early_warning_score_2_news2 AS
  SELECT
    round_id || '-news2' AS id, round_id AS composition_id, recorded_at AS time,
    rr_points AS respiration_rate, rr_band AS respiration_rate_symbol,
    s1_points AS spo2_scale_1, s1_band AS spo2_scale_1_symbol,
    s2_points AS spo2_scale_2, s2_band AS spo2_scale_2_symbol,
    o2_points AS air_or_oxygen, o2_band AS air_or_oxygen_symbol,
    sys_points AS systolic_blood_pressure, sys_band AS systolic_blood_pressure_symbol,
    hr_points AS pulse, hr_band AS pulse_symbol,
    acvpu_points AS consciousness, acvpu_band AS consciousness_symbol,
    temp_points AS temperature, temp_band AS temperature_symbol,
    total AS total_score_magnitude,
    CASE WHEN total >= 7 THEN 'High'
         WHEN total >= 5 THEN 'Medium'
         WHEN greatest(rr_points, coalesce(s1_points, s2_points), sys_points, hr_points, acvpu_points, temp_points) = 3 THEN 'Low-medium'
         ELSE 'Low' END AS clinical_risk_category
  FROM (SELECT *, rr_points + coalesce(s1_points, s2_points) + o2_points + sys_points + hr_points + acvpu_points + temp_points AS total
        FROM scored);
