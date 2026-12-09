# openEHR on SQL
openEHR on SQL compiles an openEHR template into ordinary tables, and checks your data against them where the data already is: in PostgreSQL, SQL Server, DuckDB, Snowflake, Databricks or any other SQL engine. When the data passes, it can be exported to any openEHR CDR as valid compositions.

Systolic blood pressure, which openEHR stores at

```
/content[openEHR-EHR-OBSERVATION.blood_pressure.v2]/data[at0001]/events[at0006]/data[at0003]/items[at0004]/value/magnitude
```

is the column `systolic` in the table `blood_pressure`. Everything the clinical modeller decided is kept: the elements, their types and units, which ones are required, the allowed values and the terminology bindings. The noisy generic structures that carry them in openEHR are omitted in the tables.

[Read the specification](docs/specification.md)

## Data contracts
openEHR on SQL uses [Open Data Contract Standard](https://bitol-io.github.io/open-data-contract-standard/) (ODCS), an open standard for data contracts. The contract that a template compiles to is a plain YAML file. Data catalogues and data quality tools read it as it is, and any tool that runs the rules of an ODCS contract can test your data against it. The rules are SQL, so they run in your engine, next to your data.

So conformance to openEHR becomes something you can test, one template at a time, in the database you already run. The template is the single source of truth throughout: it defines the contract, the contract checks the data, and the CDR checks each composition against the same template again.

The [specification](docs/specification.md) defines the contract, how data is tested against it, and how it becomes openEHR compositions. Sections 2 and 3 explain the reasoning.

## Get started

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and git. There is nothing to clone or install:

```sh
curl -sL https://github.com/medblocks/openehr-on-sql/archive/refs/heads/main.tar.gz \
  | tar xz --strip-components=2 openehr-on-sql-main/examples/quickstart
cd quickstart
alias ehrsql='uvx --from git+https://github.com/medblocks/openehr-on-sql ehrsql'

ehrsql compile blood_pressure.opt -o blood_pressure.yaml            # the template becomes a contract
uvx --from 'duckdb-cli~=1.5.0' duckdb quickstart.duckdb < data.sql   # one patient's visit, in DuckDB
ehrsql test blood_pressure.yaml --servers servers.yaml               # passed: 88 of 88 checks passed
ehrsql export blood_pressure.yaml blood_pressure.opt --servers servers.yaml --dry-run out/
```

`out/visit-1.json` is the visit as an openEHR composition. The [quickstart](examples/quickstart/) goes through the same steps one at a time, and shows what a failed test looks like.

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
