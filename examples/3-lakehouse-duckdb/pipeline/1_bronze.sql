-- Bronze: each source as it arrived, as text, with where and when it was loaded.
-- No cleaning and no joins here.

CREATE SCHEMA IF NOT EXISTS bronze;

CREATE OR REPLACE TABLE bronze.admissions AS
  SELECT *, 'pas/admissions.csv' AS _source, now() AS _loaded_at
  FROM read_csv('sources/admissions.csv', all_varchar = true);

CREATE OR REPLACE TABLE bronze.obs_rounds AS
  SELECT *, 'flowsheet/obs_rounds.csv' AS _source, now() AS _loaded_at
  FROM read_csv('sources/obs_rounds.csv', all_varchar = true);

CREATE OR REPLACE TABLE bronze.monitor_feed AS
  SELECT *, 'monitors/monitor_feed.jsonl' AS _source, now() AS _loaded_at
  FROM read_json('sources/monitor_feed.jsonl',
                 columns = {device: 'VARCHAR', bed: 'VARCHAR', ts: 'VARCHAR', code: 'VARCHAR', value: 'VARCHAR', unit: 'VARCHAR'});
