-- Gold: what the ward dashboard reads. The latest NEWS2 of each patient on the ward, with
-- the bed and the response the score calls for. Built from silver only.

CREATE SCHEMA IF NOT EXISTS gold;

CREATE OR REPLACE TABLE gold.ward_news2 AS
  SELECT DISTINCT ON (e.subject_id)
    e.subject_id AS mrn,
    a.bed,
    n.time AS scored_at,
    n.total_score_magnitude AS news2,
    n.clinical_risk_category AS risk,
    CASE n.clinical_risk_category
      WHEN 'High' THEN 'Emergency assessment by a critical care team'
      WHEN 'Medium' THEN 'Urgent review by a clinician'
      WHEN 'Low-medium' THEN 'Urgent ward-based response'
      ELSE 'Routine monitoring' END AS response
  FROM silver.national_early_warning_score_2_news2 AS n
  JOIN silver.composition AS c ON c.id = n.composition_id
  JOIN silver.ehr AS e ON e.ehr_id = c.ehr_id
  JOIN silver.admission AS a ON a.mrn = e.subject_id AND a.discharged_at IS NULL
  ORDER BY e.subject_id, n.time DESC;
