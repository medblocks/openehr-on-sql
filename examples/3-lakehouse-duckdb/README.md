# A lakehouse

A hospital brings data from many systems into its lakehouse. For one ward it wants the National Early Warning Score (NEWS2) of each patient, from three sources that know nothing about each other:

- the bedside monitors, which send a stream of readings for a bed: [`sources/monitor_feed.jsonl`](sources/monitor_feed.jsonl);
- the patient administration system, which knows which patient is in which bed: [`sources/admissions.csv`](sources/admissions.csv);
- the nursing flowsheet, where a nurse records each round of observations, with the patient's level of consciousness and oxygen: [`sources/obs_rounds.csv`](sources/obs_rounds.csv).

The lakehouse is layered in the usual way. Bronze holds each source as it arrived. Silver links the sources, computes the score, and holds the tables of the openEHR **NEWS2** template. Gold holds what the ward dashboard reads. The contract is tested on silver on every build, and the same silver tables can be exported to a CDR.

This example uses DuckDB, with one schema for each layer in `lake.duckdb`. The SQL is plain enough to run on Databricks, Snowflake or BigQuery with small changes, and the contract does not change at all: only the server in [`servers.yaml`](servers.yaml) does.

## Get the files

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), git and, for the export only, Docker.

```sh
uv tool install git+https://github.com/medblocks/openehr-on-sql
git clone https://github.com/medblocks/openehr-on-sql
cd openehr-on-sql/examples/3-lakehouse-duckdb
```

If `ehrsql` is installed and the repository cloned already, from the [quickstart](../../README.md#install), only the `cd` is needed.

## 1. Build the lake

```sh
cat pipeline/*.sql | uvx --from 'duckdb-cli~=1.5.0' duckdb lake.duckdb
```

This runs the three SQL files of [`pipeline/`](pipeline/) in order, in DuckDB 1.5, the version `ehrsql` reads with:

- [`1_bronze.sql`](pipeline/1_bronze.sql) copies each source into `bronze`, as text, with where and when it was loaded.
- [`2_silver.sql`](pipeline/2_silver.sql) builds `silver`. It links each monitor reading to the patient in that bed at that time, and to that patient's round when it was taken within 15 minutes of it. A reading from an empty bed, or from before the patient was admitted, is not part of any assessment. Then it scores each round against the NEWS2 chart, and writes the contract's tables: `ehr`, `composition` (one round), `respiration`, `pulse_oximetry`, `blood_pressure`, `pulse_heart_beat`, `body_temperature`, `acvpu_scale` and `national_early_warning_score_2_news2`. Silver can hold other tables too, such as `silver.admission`. The contract tests only its own.
- [`3_gold.sql`](pipeline/3_gold.sql) builds `gold.ward_news2` from silver: the latest score of each patient on the ward, with the response it calls for.

```sh
uvx --from 'duckdb-cli~=1.5.0' duckdb lake.duckdb -c "SET TimeZone = 'UTC'; FROM gold.ward_news2"
```

```text
mrn   bed    scored_at               news2  risk        response
2001  W4-01  2026-03-05 06:00:00+00      0  Low         Routine monitoring
2002  W4-02  2026-03-05 10:00:00+00      9  High        Emergency assessment by a critical care team
2003  W4-03  2026-03-05 06:10:00+00      3  Low-medium  Urgent ward-based response
```

## 2. Test silver

```sh
ehrsql compile news2.opt -o news2.yaml
ehrsql test news2.yaml --servers servers.yaml
```

```text
passed: 264 of 264 checks passed
```

Run the test after every build, before gold is built or the dashboard reads it.

The contract knows NEWS2. Each parameter of the score is an ordinal of the template, with its points and the band it was scored in, such as `2` and `21-24` for a respiration rate of 22. The contract checks that the two go together. Suppose a change to the pipeline gives a temperature of 38.4 two points instead of one:

```text
failed  national_early_warning_score_2_news2: Temperature: each value goes with its own symbol.  (Actual custom_sql(national_early_warning_score_2_news2) was 1, expected = 0)
failed: 263 of 264 checks passed
```

## 3. Export to a CDR, if you need to

The dashboard reads gold, and the lakehouse is not the patient's record. When the scores should also be in the shared record, the silver tables export as they are:

```sh
docker compose up -d
ehrsql export news2.yaml news2.opt --servers servers.yaml \
  --cdr http://localhost:8095/ehrbase/rest/openehr/v1 --ledger ledger.json
```

```text
committed R-501  eebfe7d5-cc84-4cc3-9cc9-3c80c252535c::local.ehrbase.org::1
committed R-502  2e56cd40-f7c2-4354-a1cc-fe342ca536c8::local.ehrbase.org::1
committed R-503  1946c618-6b5a-44df-bcda-a7ced69ede05::local.ehrbase.org::1
committed R-511  de69116b-9ab1-45a3-b7ab-5d01f8876d67::local.ehrbase.org::1
4 committed
```

Each round becomes one composition, with the vital signs and the score as its observations. The ledger keeps the next build's export from sending them again. EHRbase takes a minute to start the first time.

## Clean up

```sh
docker compose down
rm lake.duckdb
```
