# A new application on PostgreSQL

You are building an app that tracks how children grow: weight, length and head circumference at birth and at each visit. You want its data to be openEHR from the start, so that it can join a shared record later. But you don't want to run a CDR as your app's database, or learn the Reference Model to write a form.

So the app stores its data in the tables of the openEHR **Growth chart** template, in its own PostgreSQL database. The app owns the tables, its transactions and its keys. The contract checks the data, and the export sends it to a CDR when you need it there.

## Get the files

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), git and Docker.

```sh
uv tool install git+https://github.com/medblocks/openehr-on-sql
git clone https://github.com/medblocks/openehr-on-sql
cd openehr-on-sql/examples/1-new-app-postgres
```

If `ehrsql` is installed and the repository cloned already, from the [quickstart](../../README.md#install), only the `cd` is needed.

## 1. Start PostgreSQL and a CDR

```sh
docker compose up -d
```

PostgreSQL listens on port 5433. EHRbase takes a minute to start, at <http://localhost:8095/ehrbase/rest/openehr/v1>.

## 2. Compile the template and create the tables

```sh
ehrsql compile growth_chart.opt -o growth_chart.yaml
uvx --from 'datacontract-cli~=1.2.12' datacontract export sql growth_chart.yaml --dialect postgres --output schema.sql
docker compose exec -T app-db psql -U growth growth < schema.sql
```

The second command is the [Data Contract CLI](https://github.com/datacontract/datacontract-cli), which writes the DDL for the contract's tables. One of them:

```sql
CREATE TABLE body_weight (
  id text not null primary key,
  composition_id text not null,
  event_type text,
  time timestamptz not null,
  weight_magnitude numeric not null,
  weight_units text not null,
  comment text,
  state_of_dress text
);
```

Each table is one thing the app records: `ehr` is a child, `composition` is a visit, and `body_weight`, `height_length`, `head_circumference` and `body_mass_index` hold the measurements of a visit. Confounding factors of a weight can repeat, so they have a table of their own, `body_weight_confounding_factors`.

The DDL has the primary keys and the required columns. It does not have the foreign keys or the allowed values, such as the units `kg`, `g` and `[lb_av]`. The contract tests those, and you can add them to the schema as constraints if you want the database to refuse a bad row as it is written.

## 3. Write data, as the app would

[`app.sql`](app.sql) registers a child and records two visits, one at birth and one at eight weeks. In the app these are the inserts of its own data layer:

```sh
docker compose exec -T app-db psql -U growth growth < app.sql
```

A measurement at birth has `event_type` set to `Birth`, a named event of the template. A measurement at any other time leaves it empty.

## 4. Test

[`servers.yaml`](servers.yaml) says where the app's database is. The credentials are given in the environment:

```sh
export DATACONTRACT_POSTGRES_USERNAME=growth DATACONTRACT_POSTGRES_PASSWORD=growth
ehrsql test growth_chart.yaml --servers servers.yaml
```

```text
passed: 168 of 168 checks passed
```

Run it in the app's CI against a test database, and on a schedule against production. A change to the app that writes a unit the template does not allow, or a length at birth twice in one visit, fails here before it reaches a CDR.

## 5. Export to the CDR

```sh
ehrsql export growth_chart.yaml growth_chart.opt --servers servers.yaml \
  --cdr http://localhost:8095/ehrbase/rest/openehr/v1 --ledger ledger.json
```

```text
committed visit-0042-1  0478bce3-df34-462a-9da1-6191d774a32a::local.ehrbase.org::1
committed visit-0042-2  b19c5756-eaa5-420a-bcc4-8a758fe9748c::local.ehrbase.org::1
2 committed
```

The export uploads the template to the CDR, creates the child's EHR, and commits one composition for each visit. `ledger.json` records what was committed, so running the export again skips those visits and sends only new ones.

## Clean up

```sh
docker compose down
```
