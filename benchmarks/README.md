# openEHR on SQL vs CDR Benchmarks

An apples-to-apples, reproducible **k6** benchmark comparing:

- **EHRbase** (Java openEHR CDR + PostgreSQL 16.2)
- **FerroEHR** (Rust openEHR CDR + PostgreSQL)
- **openEHR on SQL** directly on **PostgreSQL 16.2** (with full contract constraints & indexes), fronted by thin, minimal API wrappers across six languages/frameworks:
  - **Rust** (`axum` + `sqlx`) — direct Rust-to-Rust comparison against FerroEHR
  - **Java** (`Spring Boot` + `JdbcTemplate` + `HikariCP`, Java 21) — direct Java/Spring Boot comparison against EHRbase
  - **C# / .NET 8** (`ASP.NET Core` Minimal APIs + `Npgsql` + `Dapper`)
  - **Go** (`net/http` + `pgxpool`)
  - **Node.js** (`fastify` + `pg`)
  - **Python** (`fastapi` + `uvicorn` + `asyncpg`)

Both **transactional (OLTP)** clinical application workloads and **analytical / longitudinal (OLAP)** queries are tested against the exact same clinical template (`tests/templates/growth_chart.opt`, 8 relational tables) and deterministic synthetic dataset.

---

## Fairness & Reproducibility Guarantees

1. **Identical hardware budgets:** Every application container (`ehrbase`, `ferroehr`, `api-rust`, `api-java`, `api-dotnet`, `api-go`, `api-node`, `api-python`) and every PostgreSQL container (`sql-db`, `ehrbase-db`, `ferroehr-postgres`) is pinned to the same CPU and memory limits (`APP_CPUS=4.0`, `APP_MEM=16g`, `DB_CPUS=4.0`, `DB_MEM=16g`). Both `ehrbase` and `api-java` share the same JVM heap budget (`JAVA_TOOL_OPTIONS="-Xms1g -Xmx8g"`).
2. **Validation parity on writes:** PostgreSQL is *not* tested as unconstrained flat tables. DDL is applied in three explicit layers:
   - `sql/01_schema.sql` — basic `CREATE TABLE` DDL compiled from `growth_chart.opt`
   - `sql/02_constraints.sql` — primary keys, foreign keys, `UNIQUE` rules (including `(subject_namespace, subject_id)`, `(body_weight_id, position)`, and partial unique indexes capping `Birth` events at `0..1`), and `CHECK` constraints for every ODCS value set, per-unit magnitude range, `set_together`, and regex rule
   - `sql/03_indexes.sql` — standard B-tree indexes for patient timelines, foreign keys, and time-series filters
3. **Identical connection pool sizing:** All thin API wrappers share the same `DB_MAX_CONNS=32` ceiling.
4. **Identical dataset & verified query parity:** `scripts/seed.py` seeds the exact same patients, timestamps, and measurements (RNG `seed=42`) into PostgreSQL, EHRbase, and FerroEHR. `scripts/verify.py` runs all benchmark queries across all targets and fails if row counts or aggregate values disagree before any timing starts.
5. **Warm-up before measurement:** Every k6 script runs a dedicated warm-up scenario (`BENCH_WARMUP=10s`) before recording latency metrics (`bench_*_ms`), preventing JVM cold-start bias against EHRbase.
6. **Sequential execution:** Targets are benchmarked one at a time so no two systems compete for host CPU or disk I/O.
7. **Transparent trade-offs:** CDRs validate arbitrary templates dynamically without DDL migrations and maintain full RM versioning/audit (`VERSIONED_OBJECT`, `CONTRIBUTION`, `AUDIT_DETAILS`). Thin SQL wrappers trade that generality for relational simplicity and speed.

---

## Workloads

### Transactional (OLTP)
- **`oltp_write.js`** — Concurrent multi-table composition commits (`POST /ehr/{ehr_id}/composition`) inside a single DB transaction vs CDR REST commit (`Prefer: return=minimal`).
- **`oltp_read.js`** — Concurrent single-patient chart loads (latest 10 growth-chart visits with weight, height, BMI) via `GET /ehr/{ehr_id}/chart` vs AQL `POST /query/aql`.
- **`oltp_mixed.js`** — Deterministic 80% single-patient chart reads / 20% composition writes.

### Analytical / Longitudinal (OLAP)
All five queries are defined side-by-side (SQL and AQL) in `queries/queries.json`:
- **Q1 (`q1_high_bmi_cohort`)** — Cohort filter: BMI ≥ 30 kg/m² since 2025-01-01 (top 100).
- **Q2 (`q2_weight_threshold_cohort`)** — Time-windowed cohort: weight > 90 kg during 2025 (top 100).
- **Q3 (`q3_multi_entry_join`)** — Cross-archetype join: visits with weight ≥ 85 kg, BMI ≥ 28 kg/m², and height ≥ 160 cm.
- **Q4 (`q4_population_agg`)** — Full-population aggregation (`COUNT`, `AVG`, `MIN`, `MAX` weight in kg).
- **Q5 (`q5_longitudinal_patient_summary`)** — Per-patient longitudinal summary (`GROUP BY ehr_id`, visit count, min/max/avg weight, top 50).

---

## Quick Start

Prerequisites: **Docker**, **k6**, and **uv** (`uv sync` at repo root).

```sh
# 1. Smoke run (100 patients x 5 visits = 500 compositions, ~5 minutes total)
./benchmarks/scripts/run_all.sh

# 2. Larger reproducible run (e.g., 1,000 patients x 10 visits = 10,000 compositions, 50 VUs)
BENCH_SCALE=small BENCH_VUS=50 BENCH_DURATION=60s ./benchmarks/scripts/run_all.sh

# 3. Run only specific targets or workloads
BENCH_TARGETS="ehrbase ferroehr api-rust api-go" \
BENCH_WORKLOADS="oltp_write oltp_read olap_queries" \
./benchmarks/scripts/run_all.sh
```

Results, `REPORT.md`, the interactive comparison dashboard (`report.html`), and per-run official k6 web-dashboard exports (`k6_<workload>_<target>.html`) are written to `benchmarks/results/<scale>/`.

To tear everything down and wipe volumes:

```sh
docker compose -f benchmarks/docker-compose.yml down -v
./benchmarks/ferroehr.sh down
```

---

## Adding Another Language / Framework Wrapper

Add a directory under `benchmarks/apis/<name>/` implementing the five endpoints (`GET /health`, `PUT /ehr/{ehr_id}`, `POST /ehr/{ehr_id}/composition`, `GET /ehr/{ehr_id}/chart`, `POST /query/{query_id}`) reading `DATABASE_URL`, `DB_MAX_CONNS`, and `QUERIES_FILE`, add it to `benchmarks/docker-compose.yml` with `<<: *app-limits`, and register its port in `benchmarks/k6/lib/payloads.js`.
