-- Standard relational indexes for transactional (OLTP) and analytical/longitudinal (OLAP) queries.
-- Applied separately after 02_constraints.sql.

-- Single-patient timeline and joins
CREATE INDEX IF NOT EXISTS idx_composition_ehr_start ON composition (ehr_id, start_time DESC);

-- Foreign key & time-series indexes on observations
CREATE INDEX IF NOT EXISTS idx_body_weight_comp ON body_weight (composition_id);
CREATE INDEX IF NOT EXISTS idx_body_weight_time ON body_weight (time);
CREATE INDEX IF NOT EXISTS idx_body_weight_cf_bw ON body_weight_confounding_factors (body_weight_id);

CREATE INDEX IF NOT EXISTS idx_height_length_comp ON height_length (composition_id);
CREATE INDEX IF NOT EXISTS idx_height_length_time ON height_length (time);

CREATE INDEX IF NOT EXISTS idx_bmi_comp ON body_mass_index (composition_id);
CREATE INDEX IF NOT EXISTS idx_bmi_time_mag ON body_mass_index (time, body_mass_index_magnitude);

CREATE INDEX IF NOT EXISTS idx_head_circ_comp ON head_circumference (composition_id);
CREATE INDEX IF NOT EXISTS idx_head_circ_cf_hc ON head_circumference_confounding_factors (head_circumference_id);
