-- Contract-level integrity constraints (PKs, FKs, UNIQUEs, CHECKs) matching tests/contracts/growth_chart.yaml.
-- Applied separately after 01_schema.sql so PostgreSQL enforces the same clinical/RM rules on every write
-- that a CDR enforces on composition commit.

-- Primary keys
ALTER TABLE ehr ADD CONSTRAINT ehr_pkey PRIMARY KEY (ehr_id);
ALTER TABLE composition ADD CONSTRAINT composition_pkey PRIMARY KEY (id);
ALTER TABLE body_weight ADD CONSTRAINT body_weight_pkey PRIMARY KEY (id);
ALTER TABLE body_weight_confounding_factors ADD CONSTRAINT body_weight_confounding_factors_pkey PRIMARY KEY (id);
ALTER TABLE height_length ADD CONSTRAINT height_length_pkey PRIMARY KEY (id);
ALTER TABLE body_mass_index ADD CONSTRAINT body_mass_index_pkey PRIMARY KEY (id);
ALTER TABLE head_circumference ADD CONSTRAINT head_circumference_pkey PRIMARY KEY (id);
ALTER TABLE head_circumference_confounding_factors ADD CONSTRAINT head_circumference_confounding_factors_pkey PRIMARY KEY (id);

-- Foreign keys
ALTER TABLE composition
    ADD CONSTRAINT composition_ehr_id_fkey FOREIGN KEY (ehr_id) REFERENCES ehr (ehr_id);
ALTER TABLE body_weight
    ADD CONSTRAINT body_weight_composition_id_fkey FOREIGN KEY (composition_id) REFERENCES composition (id);
ALTER TABLE body_weight_confounding_factors
    ADD CONSTRAINT body_weight_confounding_factors_body_weight_id_fkey FOREIGN KEY (body_weight_id) REFERENCES body_weight (id);
ALTER TABLE height_length
    ADD CONSTRAINT height_length_composition_id_fkey FOREIGN KEY (composition_id) REFERENCES composition (id);
ALTER TABLE body_mass_index
    ADD CONSTRAINT body_mass_index_composition_id_fkey FOREIGN KEY (composition_id) REFERENCES composition (id);
ALTER TABLE head_circumference
    ADD CONSTRAINT head_circumference_composition_id_fkey FOREIGN KEY (composition_id) REFERENCES composition (id);
ALTER TABLE head_circumference_confounding_factors
    ADD CONSTRAINT head_circumference_confounding_factors_hc_id_fkey FOREIGN KEY (head_circumference_id) REFERENCES head_circumference (id);

-- Uniqueness constraints from ODCS quality rules
ALTER TABLE ehr
    ADD CONSTRAINT ehr_one_per_subject UNIQUE (subject_namespace, subject_id);
ALTER TABLE body_weight_confounding_factors
    ADD CONSTRAINT body_weight_confounding_factors_position_unique UNIQUE (body_weight_id, position);

-- At most one Birth event per composition per observation (partial unique indexes)
CREATE UNIQUE INDEX IF NOT EXISTS body_weight_birth_occurrences
    ON body_weight (composition_id) WHERE event_type = 'Birth';
CREATE UNIQUE INDEX IF NOT EXISTS height_length_birth_occurrences
    ON height_length (composition_id) WHERE event_type = 'Birth';
CREATE UNIQUE INDEX IF NOT EXISTS head_circumference_birth_occurrences
    ON head_circumference (composition_id) WHERE event_type = 'Birth';

-- Domain / value-set / range CHECK constraints from ODCS contract
ALTER TABLE ehr
    ADD CONSTRAINT ehr_subject_namespace_pattern
    CHECK (subject_namespace ~ '^[a-zA-Z][a-zA-Z0-9_:\/&?+-]*$');

ALTER TABLE body_weight
    ADD CONSTRAINT body_weight_event_type_valid
        CHECK (event_type IS NULL OR event_type IN ('Any event', 'Birth')),
    ADD CONSTRAINT body_weight_units_valid
        CHECK (weight_units IN ('kg', '[lb_av]', 'g')),
    ADD CONSTRAINT body_weight_state_of_dress_valid
        CHECK (state_of_dress IS NULL OR state_of_dress IN (
            'Naked',
            'Nappy/diaper',
            'Lightly clothed/underwear',
            'Fully clothed, without shoes',
            'Fully clothed, including shoes'
        )),
    ADD CONSTRAINT body_weight_magnitude_range
        CHECK (
            (weight_units = 'kg'      AND weight_magnitude >= 0.0 AND weight_magnitude <= 1000.0) OR
            (weight_units = '[lb_av]' AND weight_magnitude >= 0.0 AND weight_magnitude <= 2000.0) OR
            (weight_units = 'g'       AND weight_magnitude >= 0.0 AND weight_magnitude <= 1000000.0)
        );

ALTER TABLE body_weight_confounding_factors
    ADD CONSTRAINT body_weight_confounding_factors_position_min CHECK (position >= 0);

ALTER TABLE height_length
    ADD CONSTRAINT height_length_event_type_valid
        CHECK (event_type IS NULL OR event_type IN ('Any event', 'Birth')),
    ADD CONSTRAINT height_length_units_valid
        CHECK (height_length_units IN ('cm', '[in_i]')),
    ADD CONSTRAINT height_length_position_valid
        CHECK (position IS NULL OR position IN ('Standing', 'Lying')),
    ADD CONSTRAINT height_length_magnitude_range
        CHECK (
            (height_length_units = 'cm'     AND height_length_magnitude >= 0.0 AND height_length_magnitude <= 1000.0) OR
            (height_length_units = '[in_i]' AND height_length_magnitude >= 0.0 AND height_length_magnitude <= 250.0)
        );

ALTER TABLE body_mass_index
    ADD CONSTRAINT body_mass_index_units_valid
        CHECK (body_mass_index_units IN ('kg/m2', '[lb_av]/[in_i]2')),
    ADD CONSTRAINT body_mass_index_method_valid
        CHECK (method IS NULL OR method IN ('Automatic entry', 'Direct entry')),
    ADD CONSTRAINT body_mass_index_magnitude_range
        CHECK (
            (body_mass_index_units = 'kg/m2'            AND body_mass_index_magnitude >= 0.0 AND body_mass_index_magnitude < 1000.0) OR
            (body_mass_index_units = '[lb_av]/[in_i]2'  AND body_mass_index_magnitude >= 0.0 AND body_mass_index_magnitude < 1000.0)
        );

ALTER TABLE head_circumference
    ADD CONSTRAINT head_circumference_event_type_valid
        CHECK (event_type IS NULL OR event_type IN ('Any event', 'Birth')),
    ADD CONSTRAINT head_circumference_units_valid
        CHECK (head_circumference_units IS NULL OR head_circumference_units IN ('cm', '[in_i]')),
    ADD CONSTRAINT head_circumference_set_together
        CHECK (
            (head_circumference_magnitude IS NULL AND head_circumference_units IS NULL) OR
            (head_circumference_magnitude IS NOT NULL AND head_circumference_units IS NOT NULL)
        ),
    ADD CONSTRAINT head_circumference_magnitude_range
        CHECK (
            head_circumference_units IS NULL OR
            (head_circumference_units = 'cm'     AND head_circumference_magnitude >= 0.0 AND head_circumference_magnitude <= 100.0) OR
            (head_circumference_units = '[in_i]' AND head_circumference_magnitude >= 0.0 AND head_circumference_magnitude <= 40.0)
        );
