# openEHR on SQL
openEHR on SQL compiles an openEHR template into ordinary tables, and checks your data against them where the data already is: in PostgreSQL, SQL Server, DuckDB, Snowflake, Databricks or any other SQL engine. When the data passes, it can be exported to any openEHR CDR as valid compositions.

### [Read the specification →](docs/specification.md)

### [Try it in your browser →](https://medblocks.com/openehr-on-sql/)

Pick an example template or upload your own `.opt`. The page shows the tables, the rules and a diagram of how the tables join, and gives the contract as ODCS, SQL, dbt, Great Expectations, DQX, Excel and other formats. Nothing is installed. Uploaded templates are kept, so the ones that fail can be added to the tests.

The rest of this page follows one template from start to finish: the openEHR **Blood Pressure** template, with one patient's visit and two readings. The files are in [`examples/quickstart`](examples/quickstart/).

## Install

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and git.

```sh
git clone https://github.com/medblocks/openehr-on-sql
cd openehr-on-sql
uv tool install . --with-executables-from datacontract-cli   # puts ehrsql and datacontract on your PATH
cd examples/quickstart
```

## 1. The template

[`blood_pressure.opt`](examples/quickstart/blood_pressure.opt) is an operational template, 2,527 lines of XML. This is the part that defines systolic pressure, trimmed:

```xml
<children xsi:type="C_COMPLEX_OBJECT">
  <rm_type_name>ELEMENT</rm_type_name>
  <node_id>at0004</node_id>                          <!-- "Systolic" -->
  <attributes xsi:type="C_SINGLE_ATTRIBUTE">
    <rm_attribute_name>value</rm_attribute_name>
    <children xsi:type="C_DV_QUANTITY">
      <list>
        <magnitude><lower>0.0</lower><upper>1000.0</upper></magnitude>
        <units>mm[Hg]</units>
      </list>
    </children>
  </attributes>
</children>
```

## 2. The contract

```sh
ehrsql compile blood_pressure.opt -o blood_pressure.yaml
```

The template becomes a data contract: a YAML file in the [Open Data Contract Standard](https://bitol-io.github.io/open-data-contract-standard/) (ODCS), an open standard that data catalogues and data quality tools already read. It lists the tables, their columns and types, and the rules the data must follow. The path above becomes the column `systolic` in the table `blood_pressure`. Position, which the template codes, gets the list of values it allows. Trimmed:

```yaml
- name: blood_pressure
  properties:
  - name: systolic
    logicalType: number
    description: 'Systolic, in mm[Hg]: Peak systemic arterial blood pressure - measured in systolic or contraction phase of the heart cycle.'
    required: false
  - name: position
    logicalType: string
    quality:
    - id: position_valid_values
      metric: invalidValues
      arguments:
        validValues: [Standing, Sitting, Reclining, Lying, Lying with tilt to left]
      mustBe: 0
  quality:
  - id: systolic_range
    type: sql
    query: SELECT COUNT(*) FROM {object} WHERE (systolic < 0.0 OR systolic >= 1000.0)
    mustBe: 0
```

Everything the clinical modeller decided is kept: the elements, their types and units, which ones are required, the allowed values and the terminology bindings. The generic structures that carry them in openEHR (`data[at0001]/events[at0006]/data[at0003]`) are left out.

## 3. The tables

The contract has three tables: `ehr` (one row per patient), `composition` (one row per visit) and `blood_pressure` (one row per reading). Because the contract is ODCS, the [Data Contract CLI](https://cli.datacontract.com/) can write the `CREATE TABLE` statements for them:

```sh
datacontract export sql --dialect postgres blood_pressure.yaml --output tables.sql
```

```sql
CREATE TABLE blood_pressure (
  id text not null primary key,
  composition_id text not null,
  time timestamptz not null,
  systolic numeric,
  diastolic numeric,
  position text,
  ...
);
```

Create the tables, then add one visit from [`data.sql`](examples/quickstart/data.sql):

```sh
uvx --from 'duckdb-cli~=1.5.0' duckdb quickstart.duckdb < tables.sql
uvx --from 'duckdb-cli~=1.5.0' duckdb quickstart.duckdb < data.sql
```

```sql
INSERT INTO blood_pressure (id, composition_id, time, systolic, diastolic, position, cuff_size, method, comment) VALUES
  ('bp-1', 'visit-1', '2026-03-01 09:05:00+01:00', 142, 91, 'Sitting', 'Adult', 'Auscultation', NULL),
  ('bp-2', 'visit-1', '2026-03-01 09:10:00+01:00', 138, 88, 'Sitting', 'Adult', 'Auscultation', 'After 5 minutes of rest');
```

In your own database you can create the tables any way you like, by hand, using an app, with AI, with migration scripts, as long as their names, columns and types match the data contract. The test in the next step checks that they do.

## 4. Test

[`servers.yaml`](examples/quickstart/servers.yaml) says where the tables are. The rules of the contract are SQL, so they run in the database, next to the data:

```sh
ehrsql test blood_pressure.yaml --servers servers.yaml
```

```text
passed: 88 of 88 checks passed
```

Record a position the template does not allow, and the test says which rule failed:

```sh
uvx --from 'duckdb-cli~=1.5.0' duckdb quickstart.duckdb -c "UPDATE blood_pressure SET position = 'Seated' WHERE id = 'bp-1'"
ehrsql test blood_pressure.yaml --servers servers.yaml
```

```text
failed  blood_pressure.position: Check that field position has invalid_count = 0  (Actual invalid_count(position) was 1, expected = 0)
failed: 87 of 88 checks passed
```

Set the position back to `Sitting` before going on.

Any tool that runs the rules of an ODCS contract can run the same test. The [Data Contract CLI](https://cli.datacontract.com/testing), which `ehrsql` tests with, runs them in these SQL engines: [Amazon Athena](https://cli.datacontract.com/testing/athena), [Amazon Redshift](https://cli.datacontract.com/testing/redshift), [Apache Hive](https://cli.datacontract.com/testing/hive), [Apache Impala](https://cli.datacontract.com/testing/impala), [ClickHouse](https://cli.datacontract.com/testing/clickhouse), [Databricks](https://cli.datacontract.com/testing/databricks), [Dremio](https://cli.datacontract.com/testing/dremio), [DuckDB](https://cli.datacontract.com/testing/duckdb), [Exasol](https://cli.datacontract.com/testing/exasol), [Google BigQuery](https://cli.datacontract.com/testing/bigquery), [Microsoft SQL Server](https://cli.datacontract.com/testing/sqlserver), [MySQL](https://cli.datacontract.com/testing/mysql), [Oracle](https://cli.datacontract.com/testing/oracle), [PostgreSQL](https://cli.datacontract.com/testing/postgres), [SAP HANA](https://cli.datacontract.com/testing/hana), [Snowflake](https://cli.datacontract.com/testing/snowflake) and [Trino](https://cli.datacontract.com/testing/trino). `ehrsql` comes with the drivers for DuckDB and PostgreSQL, the two it is tested on; [the command line](CLI.md#where-the-data-is) says how to add another.

### With the Data Contract CLI

The file `ehrsql compile` writes is a plain ODCS contract, so the Data Contract CLI reads it as it is, with no `ehrsql`. The one thing it leaves out is where the data is, so that the same contract serves every database. `datacontract test` reads that from the contract's `servers` section, so add [`servers.yaml`](examples/quickstart/servers.yaml) to a copy:

```sh
cat blood_pressure.yaml servers.yaml > blood_pressure.duckdb.yaml
datacontract test blood_pressure.duckdb.yaml --server local
```

```text
🟢 Data contract is valid. Ran 88 checks. Took 0.35 seconds.
```

These are the same 88 checks as `ehrsql test`. With the position `Seated` from above, the table it prints marks the same rule failed, and the command exits with 1:

```text
│ failed │ Check that field position has invalid_count = 0 │ blood_pressure.position │ Actual invalid_count(position) was 1, expected = 0 │
🔴 Data contract is invalid, found the following errors:
```

In a CI pipeline, `--output-format junit --output results.xml` writes the result as a JUnit report. The rest of the Data Contract CLI works on the compiled contract too: `datacontract lint blood_pressure.yaml` checks it against the ODCS schema, and `datacontract export` writes it in other formats, for example dbt models with `datacontract export dbt-models blood_pressure.yaml --output models.yml`. Templates bound to terminologies have rules that look codes up in value sets; load the codes first ([TERMINOLOGY.md](TERMINOLOGY.md)), or those rules fail.

## 5. Export

```sh
ehrsql export blood_pressure.yaml blood_pressure.opt --servers servers.yaml --dry-run out/
```

`out/visit-1.json` is the visit as a canonical openEHR COMPOSITION. Each row of `blood_pressure` is an event, and `systolic` is back at its path:

```json
{
  "_type": "ELEMENT",
  "name": { "_type": "DV_TEXT", "value": "Systolic" },
  "archetype_node_id": "at0004",
  "value": { "_type": "DV_QUANTITY", "magnitude": 142.0, "units": "mm[Hg]" }
}
```

With `--cdr <url>` in place of `--dry-run`, the export commits each composition to an openEHR CDR, which checks it against the same template again.

The [specification](docs/specification.md) defines the contract, how data is tested against it, and how it becomes openEHR compositions. Sections 2 and 3 explain the reasoning.

## Examples

Each example is a folder of its own, with its README, and runs on your machine with Docker.

| example | the situation |
|---|---|
| [A new application on PostgreSQL](examples/1-new-app-postgres/) | You are building a child growth app. The contract's tables are the app's own tables, so its data is openEHR from the start. |
| [An existing application on SQL Server](examples/2-existing-app-sqlserver/) | A clinic's application keeps its own tables and codes. Views map them to the contract, and nothing in the application changes. |
| [A lakehouse](examples/3-lakehouse-duckdb/) | Monitors, admissions and nursing notes land in bronze. Silver holds the contract's tables for NEWS2, tested on every build. |

## Learn more

- [The command line](CLI.md): the commands, where the data is read from, and what is not supported yet.
- [Codes and value sets](TERMINOLOGY.md): how codes are checked, and how to load the FHIR value sets that a template binds.
- [The specification](docs/specification.md): what a contract holds, and why.
- [Contributing](CONTRIBUTING.md): running the tests, and how the code and the specification change together.
- Feedback goes to the [issues](https://github.com/medblocks/openehr-on-sql/issues).

## Licence

The code in this repository is licensed under the [Apache License 2.0](LICENSE). The specification documents in [`docs/`](docs/) are licensed under [CC BY-ND 3.0](docs/LICENSE), the licence of the openEHR specification documents. The BMM files in [`sources/openehr-bmm/`](sources/openehr-bmm/) are copies of openEHR's files and keep openEHR's licence.
