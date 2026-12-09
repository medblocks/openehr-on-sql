# Quickstart

One patient, one visit, two blood pressure readings: compiled from the openEHR **Blood Pressure** template, tested, and turned into an openEHR composition. No database server and no CDR needed.

You need [uv](https://docs.astral.sh/uv/getting-started/installation/) and git. Everything else is fetched as it runs.

## Get the files

```sh
curl -sL https://github.com/medblocks/openehr-on-sql/archive/refs/heads/main.tar.gz \
  | tar xz --strip-components=2 openehr-on-sql-main/examples/quickstart
cd quickstart
alias ehrsql='uvx --from git+https://github.com/medblocks/openehr-on-sql ehrsql'
```

The folder has the template, [`blood_pressure.opt`](blood_pressure.opt), the data, [`data.sql`](data.sql), and [`servers.yaml`](servers.yaml), which says where the data is.

## 1. Compile the template into a contract

```sh
ehrsql compile blood_pressure.opt -o blood_pressure.yaml
```

The contract has three tables: `ehr` (one row per patient), `composition` (one row per visit) and `blood_pressure` (one row per reading). Open `blood_pressure.yaml` to see each column with its type, its description from the archetype, and its rules: `position` must be one of `Standing`, `Sitting`, `Reclining`, `Lying` and `Lying with tilt to left`, and `systolic` must be in the range of its unit.

## 2. Load the data

`data.sql` creates the three tables in a DuckDB file and inserts the rows:

```sh
uvx --from 'duckdb-cli~=1.5.0' duckdb quickstart.duckdb < data.sql
```

The DuckDB command line is pinned to 1.5, the version `ehrsql` reads with, because a file written by a newer DuckDB cannot be read by an older one.

## 3. Test

```sh
ehrsql test blood_pressure.yaml --servers servers.yaml
```

```text
passed: 88 of 88 checks passed
```

Now break a rule. Record the position as `Seated`, which the template does not allow, and test again:

```sh
uvx --from 'duckdb-cli~=1.5.0' duckdb quickstart.duckdb -c "UPDATE blood_pressure SET position = 'Seated' WHERE id = 'bp-1'"
ehrsql test blood_pressure.yaml --servers servers.yaml
```

```text
failed  blood_pressure.position: Check that field position has invalid_count = 0  (Actual invalid_count(position) was 1, expected = 0)
failed: 87 of 88 checks passed
```

Set it back:

```sh
uvx --from 'duckdb-cli~=1.5.0' duckdb quickstart.duckdb -c "UPDATE blood_pressure SET position = 'Sitting' WHERE id = 'bp-1'"
```

## 4. Export

```sh
ehrsql export blood_pressure.yaml blood_pressure.opt --servers servers.yaml --dry-run out/
```

`out/visit-1.json` is a canonical openEHR COMPOSITION with one OBSERVATION and two events. With `--cdr <url>` in place of `--dry-run`, the export commits it to an openEHR CDR. The [examples](../) do that.
