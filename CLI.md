# The command line

`ehrsql` implements the four operations of section 8 of the [specification](docs/modules/openehr_on_sql/pages/interface_and_tables.adoc#_8_interface): compile, value sets, test and export. With [uv](https://docs.astral.sh/uv/getting-started/installation/) and git, run it without installing anything:

```sh
uvx --from git+https://github.com/medblocks/openehr-on-sql ehrsql --help
```

or install it once, so that `ehrsql` is on your path:

```sh
uv tool install git+https://github.com/medblocks/openehr-on-sql
```

The commands below are written as `ehrsql`.

## Compile

```sh
ehrsql compile growth_chart.opt -o growth_chart.yaml
```

The compiler refuses a template that a contract cannot hold, and names every node it refuses with its path (section 8.1 of the specification): an element that allows any data type, an interval whose template does not say the type of its bounds, DV_PARAGRAPH, and a value set binding that is not a FHIR value set. Fix the template, then compile again.

## Where the data is

The test and the export read the data through the [Data Contract CLI](https://github.com/datacontract/datacontract-cli). Where the data is follows that tool too: a server of an ODCS `servers` section, either in the contract or in a separate file, so that the compiled contract stays the same for every producer. For example, `servers.yaml`:

```yaml
servers:
  - server: lake
    type: postgres
    host: localhost
    port: 5432
    database: lake
    schema: clinic
  - server: local
    type: duckdb
    database: lake.duckdb
    schema: main
```

`--server` names the server when there is more than one.

Credentials are never in the file. They are read from the Data Contract CLI's environment variables, such as `DATACONTRACT_POSTGRES_USERNAME` and `DATACONTRACT_POSTGRES_PASSWORD`. Any server type that the Data Contract CLI supports works, such as Snowflake, Databricks or BigQuery; only DuckDB and PostgreSQL are tested here. Some server types need an extra of the Data Contract CLI, for example SQL Server:

```sh
uvx --from git+https://github.com/medblocks/openehr-on-sql --with 'datacontract-cli[sqlserver]' ehrsql test ...
uv tool install git+https://github.com/medblocks/openehr-on-sql --with 'datacontract-cli[sqlserver]'
```

SQL Server also needs [Microsoft ODBC Driver 18 for SQL Server](https://learn.microsoft.com/sql/connect/odbc/microsoft-odbc-driver-for-sql-server), named in `DATACONTRACT_SQLSERVER_DRIVER`.

Two limits of the Data Contract CLI are worth knowing:

- It reads a timestamp in a CSV file without its offset: `08:00+05:30` becomes `08:00`. Keep files with times in Parquet, or load them into a database first.
- It does not check the types of the columns of Parquet files, and reports each of those checks as not passed. Load Parquet files into a database (DuckDB reads them directly) before testing.

## Value sets

`ehrsql value-sets expand` and `ehrsql value-sets load` fetch the codes of the FHIR value sets that a template binds, and load them next to the data. [TERMINOLOGY.md](TERMINOLOGY.md) explains when you need them and how they work.

## Test

```sh
export DATACONTRACT_POSTGRES_USERNAME=... DATACONTRACT_POSTGRES_PASSWORD=...
ehrsql test growth_chart.yaml --servers servers.yaml --server lake
```

The rules run in the Data Contract CLI. With the servers added to a copy of the contract, `datacontract test` runs the same rules and gives the same result. The command prints each rule that fails, and exits with 1 when any rule fails. When the codes of the value sets are not loaded, the rules that read `value_set_member` fail, and the command says to load them ([TERMINOLOGY.md](TERMINOLOGY.md)).

## Export

The export tests the data first, and records each committed composition in a ledger, so a second run skips them. It reads the rows through [Ibis](https://ibis-project.org), with the same connection that the Data Contract CLI builds for the test:

```sh
ehrsql export growth_chart.yaml growth_chart.opt --servers servers.yaml --server local \
  --cdr http://localhost:8080/ehrbase/rest/openehr/v1 --ledger ledger.json
ehrsql export growth_chart.yaml growth_chart.opt --servers servers.yaml --server local --dry-run out/
```

`--dry-run` writes the compositions as JSON and commits nothing. `--skip-test` exports without testing first. The CDR's user and password can be given in `OPENEHR_CDR_USER` and `OPENEHR_CDR_PASSWORD`. `--language` and `--territory` set those of the compositions; they default to `en` and `US`.

## What is not supported yet

- A name that the template codes in an external terminology is written as plain text (section 9.7).
- The unit of a quantity that the template constrains only by its property, such as Concentration, is not checked against the property, because that needs UCUM's dimensions; a CDR checks it.
- The tests run on DuckDB and PostgreSQL only. Other server types connect through the Data Contract CLI but are not tested here.
- Only FHIR value sets are supported, bound in the form of section 12.4, `terminology://fhir.hl7.org/ValueSet/$expand?url=<canonical url>`, where a version is part of the canonical URL, and with no further parameter. A value set that ECL defines is bound by its FHIR implicit value set URL, with spaces written as `%20` (the value of `url` is percent-decoded once). Subsumption and concept maps are not covered (section 7).
