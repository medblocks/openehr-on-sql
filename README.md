# openEHR on SQL

openEHR on SQL turns an openEHR operational template into a data contract: tables with typed columns, keys and rules, written in the Open Data Contract Standard (ODCS). Data that meets the contract can be checked with ordinary data tools and exported to any openEHR CDR as valid compositions.

Status: working draft 0.1.

## Contents

| path | what it is |
| --- | --- |
| [`src/openehr_on_sql/`](src/openehr_on_sql/) | The reference implementation: a command line with `compile`, `test` and `export`. |
| [`tests/`](tests/) | Tests, example templates, and the contracts they compile to ([`tests/contracts/`](tests/contracts/)). |
| [`docs/specification.md`](docs/specification.md) | The specification. Sections 1 to 7 are informative; sections 8 to 16 and Appendix A are normative. |
| [`docs/rm-decisions.yaml`](docs/rm-decisions.yaml) | The treatment of every Reference Model attribute, with its reason. Appendix A is generated from it. |
| [`scripts/rm_appendix.py`](scripts/rm_appendix.py) | Writes Appendix A from the decisions and the BMM files. |
| [`sources/openehr-bmm/`](sources/openehr-bmm/) | The computable definitions of RM 1.1.0 and BASE 1.2.0, from [openEHR/specifications-ITS-BMM](https://github.com/openEHR/specifications-ITS-BMM). |

## The command line

The command line, `ehrsql`, implements the four operations of section 8. It needs Python 3.12 or later. With [uv](https://docs.astral.sh/uv/):

```sh
uv sync
uv run ehrsql --help
```

**Compile** a template into an ODCS contract:

```sh
uv run ehrsql compile tests/templates/growth_chart.opt -o growth_chart.yaml
```

**Value sets.** When the template binds FHIR value sets (section 12.4), the contract checks those codes against the table `value_set_member`, which must be in the data before the test. `ehrsql value-sets expand` expands the value sets of one or more contracts from a FHIR terminology server and writes them to one CSV file:

```sh
uv run ehrsql value-sets expand kds_diagnose.yaml other.yaml --tx https://tx.fhir.org/r4 -o value_set_member.csv
```

The file has one row for each code of each value set:

```csv
value_set,system,code,display
http://hl7.org/fhir/ValueSet/condition-severity,http://snomed.info/sct,255604002,Mild
http://hl7.org/fhir/ValueSet/condition-severity,http://snomed.info/sct,6736007,Moderate
```

It also pins the number of codes of each value set in the contracts, in the rule `value_set_member_loaded` (section 12.4 of the specification). Publish the contracts and the file together. The rule fails when a value set is not loaded, is loaded only in part, or has other codes added to it, so any tool that runs the contract catches a value set that was not loaded. Run it again after each compile, which removes the pins. `tests/contracts/kds_diagnose.pinned.yaml` shows a contract after `expand`; compare it with `kds_diagnose.yaml`, which is the same contract as compiled.

When a value set cannot be expanded, the command names it, writes no file, and exits with 1. A terminology server holds the value sets it was given: tx.fhir.org holds the HL7 ones, but not, for example, those of the KBV.

`ehrsql value-sets load` loads the file, with the same servers file as the test:

```sh
uv run ehrsql value-sets load value_set_member.csv --servers servers.yaml --server lake
```

It creates the table when it is missing. Each value set in the file replaces that value set's rows, and the other value sets stay, so one table serves every contract. It writes through [Ibis](https://ibis-project.org) on the connection that the Data Contract CLI builds, so any SQL server type that tool supports works; only DuckDB and PostgreSQL are tested here. The credentials must be allowed to create the table and to delete and insert rows. The delete and the insert are two steps: if the insert fails, those value sets are empty, and `test` stops and says so. The load does not create indexes, since Ibis has no portable way to, and indexes are the choice of whoever runs the database. It prints the statement to run once for the engine it loaded into:

```text
value_set_member: 18 codes of 6 value sets loaded
To make the checks fast, run once on postgres:
  CREATE INDEX IF NOT EXISTS value_set_member_lookup ON value_set_member (value_set, system, code);
```

On Snowflake and Databricks it suggests clustering on `value_set`, and on BigQuery a clustered copy of the table. On DuckDB it suggests nothing, as DuckDB needs no index for these checks.

The file can also be loaded with any other tool. For example, in DuckDB:

```sql
CREATE TABLE value_set_member (value_set VARCHAR NOT NULL, system VARCHAR NOT NULL,
  code VARCHAR NOT NULL, display VARCHAR);
COPY value_set_member FROM 'value_set_member.csv' (HEADER);
```

**Test** the data against the contract. The rules run in the [Data Contract CLI](https://github.com/datacontract/datacontract-cli). Where the data is follows that tool too: a server of an ODCS `servers` section, either in the contract or in a separate file, so that the compiled contract stays the same for every producer. For example, `servers.yaml`:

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

Credentials are never in the file. They are read from the Data Contract CLI's environment variables, such as `DATACONTRACT_POSTGRES_USERNAME` and `DATACONTRACT_POSTGRES_PASSWORD`. Any server type that the Data Contract CLI supports works, such as Snowflake, Databricks or BigQuery.

```sh
export DATACONTRACT_POSTGRES_USERNAME=... DATACONTRACT_POSTGRES_PASSWORD=...
uv run ehrsql test growth_chart.yaml --servers servers.yaml --server lake
```

`--server` names the server when there is more than one.

The command prints each rule that fails, and exits with 1 when any rule fails. When the codes of the value sets are not loaded, the rules that read `value_set_member` fail, and the command says to load them.

**Export** conforming data to an openEHR CDR. The export tests the data first, and records each committed composition in a ledger, so a second run skips them. It reads the rows through [Ibis](https://ibis-project.org), with the same connection that the Data Contract CLI builds for the test:

```sh
uv run ehrsql export growth_chart.yaml tests/templates/growth_chart.opt --servers servers.yaml --server local \
  --cdr http://localhost:8080/ehrbase/rest/openehr/v1 --ledger ledger.json
uv run ehrsql export growth_chart.yaml tests/templates/growth_chart.opt --servers servers.yaml --server local --dry-run out/
```

`--dry-run` writes the compositions as JSON and commits nothing. The CDR's user and password can be given in `OPENEHR_CDR_USER` and `OPENEHR_CDR_PASSWORD`.

What is not supported yet: an interval whose template does not say the type of its bounds, unless the element's one other type says it (section 10.4), and elements that allow any data type. A name that the template codes in an external terminology is written as plain text (section 9.7). The unit of a quantity that the template constrains only by its property, such as Concentration, is not checked against the property, because that needs UCUM's dimensions; a CDR checks it. A date or time whose template forbids a complete value (`XX` in its pattern) has no columns (section 10.3). The rule that an optional cluster has its mandatory items does not see a cluster that has a value only in a table two levels below it. The tests run on DuckDB and PostgreSQL only; other server types connect through the Data Contract CLI but are not tested here. Value sets are checked only when the template binds them in the form of section 12.4, `terminology://fhir.hl7.org/ValueSet/$expand?url=<canonical url>`, where a version is part of the canonical URL, and with no further parameter; any other binding, such as an ECL expression, is not checked, and the compiler warns. Subsumption and concept maps are not covered (section 7).

## Running the tests

```sh
uv run pytest
```

Without any services, the tests compile the templates in [`tests/templates/`](tests/templates/), compare them with the contracts in [`tests/contracts/`](tests/contracts/), test valid and broken data in DuckDB, and build compositions.

The full run uses two data sources and two openEHR CDRs: DuckDB and PostgreSQL, and [EHRbase](https://github.com/ehrbase/ehrbase) and [FerroEHR](https://github.com/FerroHEALTH/FerroEHR). Every template is tested in both data sources, and its compositions are committed from both sources to both CDRs and read back.

```sh
./tests/cdr/up.sh        # PostgreSQL on 55432, EHRbase on 8081, FerroEHR on 8080; prints the variables below
export OPENEHR_ON_SQL_TEST_POSTGRES=postgresql://lake:lake@localhost:55432/lake
export EHRBASE_URL=http://localhost:8081/ehrbase/rest/openehr/v1
export FERROEHR_URL=http://ferroehr:ferroehr@localhost:8080/ferroehr/rest/openehr/v1
REQUIRE_SERVICES=1 uv run pytest
```

A test whose service is not configured is skipped; with `REQUIRE_SERVICES=1` it fails instead. FerroEHR runs from the `docker-compose.yml` of its release, which [`tests/cdr/ferroehr.sh`](tests/cdr/ferroehr.sh) downloads and checks; it is licensed BUSL-1.1 and is not copied into this repository. `./tests/cdr/ferroehr.sh down` and `docker compose -f tests/cdr/docker-compose.yml down` stop the services.

After a change to the compiler, `UPDATE_CONTRACTS=1 uv run pytest` rewrites the contracts in `tests/contracts/`.

## Changing the code or the specification

The command line is the reference implementation of the specification, so the two change together. A change to what the code does comes with the change to the specification that describes it, and a change to a normative section comes with its implementation. A pull request that changes `src/` without changing `docs/specification.md` fails its check, unless it has the label `no-spec-change` (for a refactoring or a test). The full rules are in [`CLAUDE.md`](CLAUDE.md).

## Regenerating Appendix A

Edit `docs/rm-decisions.yaml`, never the appendix itself. Then:

```sh
uv run scripts/rm_appendix.py
```

`uv` installs the dependencies from `pyproject.toml` on the first run.

The script fails if any attribute of a class in the decisions has no treatment.

## The descriptions of the Reference Model

The compiler describes the tables and columns that come from the Reference Model with openEHR's own documentation of each class and attribute (section 8.1 of the specification). It reads that text from [`src/openehr_on_sql/rm_docs.json`](src/openehr_on_sql/rm_docs.json), which is extracted from the BMM files. After a change to the BMM files, run:

```sh
uv run scripts/rm_docs.py
```

## Licence

The code in this repository is licensed under the [Apache License 2.0](LICENSE). The specification documents in [`docs/`](docs/) are licensed under [CC BY-ND 3.0](docs/LICENSE), the licence of the openEHR specification documents. The BMM files in [`sources/openehr-bmm/`](sources/openehr-bmm/) are copies of openEHR's files and keep openEHR's licence.
