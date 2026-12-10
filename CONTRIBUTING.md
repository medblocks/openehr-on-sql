# Contributing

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

The command line is the reference implementation of the specification, so the two change together. A change to what the code does comes with the change to the specification that describes it, and a change to a normative section comes with its implementation. A pull request that changes `src/` without changing the specification in `docs/modules/` fails its check, unless it has the label `no-spec-change` (for a refactoring or a test). The full rules are in [`CLAUDE.md`](CLAUDE.md).

## Building the specification

The specification in `docs/` is an Antora component, laid out like the [openEHR specifications](https://github.com/openEHR/antora-openehr): AsciiDoc pages in `docs/modules/openehr_on_sql/pages/`. To build it as a site with the openEHR look, with Node.js 18 or later:

```sh
npx -y -p @antora/cli@3.1 -p @antora/site-generator@3.1 -p asciidoctor-kroki@0.18 antora antora-playbook.yml
```

The site is written to `build/site`. The build fails on any warning, such as a broken cross-reference. The openEHR playbook can take the same component as a content source, with `start_path: docs`.

## Regenerating section 17

Section 17, the Reference Model mapping, is generated. Edit `docs/rm-decisions.yaml`, never the section itself. Then:

```sh
uv run scripts/rm_mapping.py
```

`uv` installs the dependencies from `pyproject.toml` on the first run.

The script fails if any attribute of a class in the decisions has no treatment.

## The descriptions of the Reference Model

The compiler describes the tables and columns that come from the Reference Model with openEHR's own documentation of each class and attribute (section 8.1 of the specification). It reads that text from [`src/openehr_on_sql/rm_docs.json`](src/openehr_on_sql/rm_docs.json), which is extracted from the BMM files. After a change to the BMM files, run:

```sh
uv run scripts/rm_docs.py
```
