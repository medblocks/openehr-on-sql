# An existing application on SQL Server

A clinic has run the same application for years. Its database has `Patients`, `Visits` and `Vitals`, with the column names, codes and local times the application has always used. The clinic wants its blood pressure readings in an openEHR CDR, but changing the application is not an option.

So the application stays as it is. A few views at its edge present its data in the tables of the openEHR **Blood Pressure** template, the one from the [quickstart](../quickstart/). The contract tests the views, and the export reads them.

## Get the files

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), git, Docker, and [Microsoft ODBC Driver 18 for SQL Server](https://learn.microsoft.com/sql/connect/odbc/microsoft-odbc-driver-for-sql-server), through which the test reads SQL Server.

```sh
uv tool install --force git+https://github.com/medblocks/openehr-on-sql --with 'datacontract-cli[sqlserver]'
git clone https://github.com/medblocks/openehr-on-sql
cd openehr-on-sql/examples/2-existing-app-sqlserver
```

`--with 'datacontract-cli[sqlserver]'` adds the SQL Server driver of the Data Contract CLI, which `ehrsql` reads the data through. `--force` reinstalls `ehrsql` with it if you installed it already. If you cloned the repository already, skip the `git clone`.

## 1. Start SQL Server and a CDR

```sh
docker compose up -d
```

SQL Server listens on port 1433. EHRbase takes a minute to start, at <http://localhost:8095/ehrbase/rest/openehr/v1>.

## 2. Create the clinic's database

[`clinic.sql`](clinic.sql) is the application's own schema with a few patients, visits and vital signs. Nothing in it knows about openEHR:

```sh
docker compose exec -T clinic-db \
  /opt/mssql-tools18/bin/sqlcmd -C -S localhost -U sa -P 'Clinic-Passw0rd' -i /dev/stdin < clinic.sql
```

```sql
CREATE TABLE dbo.Vitals (
  VitalID    int IDENTITY PRIMARY KEY,
  VisitID    int           NOT NULL REFERENCES dbo.Visits (VisitID),
  TakenAt    datetime2(0)  NOT NULL,
  BPSys      smallint      NULL,
  BPDia      smallint      NULL,
  BPPosition char(1)       NULL,   -- S = sitting, T = standing, L = lying, ? = not recorded
  ...
```

## 3. Map it with views

[`views.sql`](views.sql) creates the schema `openehr`, with one view for each table of the contract, and a login that can read those views and nothing else:

```sh
docker compose exec -T clinic-db \
  /opt/mssql-tools18/bin/sqlcmd -C -S localhost -U sa -P 'Clinic-Passw0rd' -i /dev/stdin < views.sql
```

The views are where the clinic's data meets the template:

- `openehr.ehr` has one row per patient. The clinic has no UUID for a patient, so the view derives a stable `ehr_id` from the MRN.
- `openehr.composition` has one row for each visit that recorded a blood pressure. A visit with only a pulse is left out.
- The application stores local time with no offset. `AT TIME ZONE 'W. Europe Standard Time'` says which zone that is, so the CDR receives the right instant.
- `BPPosition` is a one-letter code from the application's drop-down. `openehr.blood_pressure` turns `S`, `T` and `L` into the template's terms, `Sitting`, `Standing` and `Lying`, and `?` into an empty value.
- The columns the clinic does not record, such as the cuff size, are `NULL`. Every column of the contract must exist, empty or not.

## 4. Test

[`servers.yaml`](servers.yaml) points at the `openehr` schema. The test connects as the reader login:

```sh
export DATACONTRACT_SQLSERVER_USERNAME=openehr_reader DATACONTRACT_SQLSERVER_PASSWORD='Reader-Passw0rd'
export DATACONTRACT_SQLSERVER_DRIVER='ODBC Driver 18 for SQL Server' DATACONTRACT_SQLSERVER_TRUST_SERVER_CERTIFICATE=true
ehrsql compile blood_pressure.opt -o blood_pressure.yaml
ehrsql test blood_pressure.yaml --servers servers.yaml
```

```text
failed  ehr.subject_namespace: Check that field subject_namespace matches regex pattern ^[a-zA-Z][a-zA-Z0-9_:\/&?+-]*$  (Error evaluating check: SQL Server does not support general regular expressions for pattern checks. ...)
failed: 87 of 88 checks passed
```

Every rule on the data passes. The one check that fails is not about the data. The contract says that `subject_namespace` matches a regular expression, and SQL Server had none before SQL Server 2025. The Data Contract CLI turns a pattern into T-SQL only when one `LIKE` can express it, and a `LIKE` cannot say that every character after the first is one of a set. So the pattern cannot be checked on SQL Server. The namespace in the views is the constant `clinic_mrn`, which matches it.

The rules on the data are what catch a mistake in the mapping. Suppose the view passed unknown codes through, with `ELSE x.BPPosition` in its `CASE`. The `?` of the third visit would reach the contract, and the test says so:

```text
failed  blood_pressure.position: Check that field position has invalid_count = 0  (Actual invalid_count(position) was 1, expected = 0)
```

The vendor runs this test before it publishes the views, and the buyer runs it again on receipt.

## 5. Export to the CDR

Because of the check above, the export runs with `--skip-test`, after you have read the test's result:

```sh
ehrsql export blood_pressure.yaml blood_pressure.opt \
  --servers servers.yaml --skip-test --cdr http://localhost:8095/ehrbase/rest/openehr/v1 --ledger ledger.json
```

```text
committed visit-1  c9d05966-5132-49d1-b9f2-d5c0de070b11::local.ehrbase.org::1
committed visit-2  5ffe8403-9055-41cb-ad9c-532baadf8ef3::local.ehrbase.org::1
committed visit-3  348e7198-aca1-4bff-9478-46a4eba9b1dd::local.ehrbase.org::1
3 committed
```

Visit 1 started at 09:00 in the clinic, in March, and its composition starts at `2026-03-02T08:00:00+00:00`.

## Clean up

```sh
docker compose down
```
