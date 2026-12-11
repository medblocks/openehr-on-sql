# openEHR on SQL vs CDR Benchmark Report

## Environment & Dataset

- **Host:** `Linux-7.0.0-1021-gcp-x86_64-with-glibc2.39 (x86_64)`
- **Dataset:** scale=`medium`, `5000` patients × `10` visits = `50000` compositions (seed `42`)

## OLTP Writes (`POST /ehr/{id}/composition`)

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 488.3 | 97.54 | 184.75 | 205.83 | 100.00% |
| `ferroehr` | 951.5 | 50.56 | 75.99 | 161.85 | 100.00% |
| `api-rust` | 3533.1 | 7.59 | 54.01 | 57.73 | 100.00% |
| `api-go` | 3616.6 | 7.33 | 53.97 | 58.07 | 100.00% |
| `api-node` | 1775.3 | 27.53 | 33.54 | 37.31 | 100.00% |
| `api-python` | 3197.2 | 13.03 | 30.47 | 42.18 | 100.00% |

## OLTP Single-Patient Chart Reads

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 67.0 | 713.25 | 1119.97 | 1319.60 | 100.00% |
| `ferroehr` | 197.3 | 223.70 | 383.29 | 403.53 | 100.00% |
| `api-rust` | 10647.5 | 4.43 | 6.14 | 8.19 | 100.00% |
| `api-go` | 12966.9 | 2.62 | 8.25 | 28.31 | 100.00% |
| `api-node` | 3845.2 | 12.96 | 17.08 | 19.26 | 100.00% |
| `api-python` | 5440.6 | 8.90 | 12.15 | 14.01 | 100.00% |

## OLTP Mixed (80% Read / 20% Write)

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 80.3 | 600.74 | 1084.45 | 1213.40 | 100.00% |
| `ferroehr` | 252.0 | 197.43 | 299.72 | 382.51 | 100.00% |
| `api-rust` | 6775.5 | 4.14 | 32.26 | 42.01 | 100.00% |
| `api-go` | 7018.1 | 3.18 | 39.84 | 50.30 | 100.00% |
| `api-node` | 2964.5 | 12.50 | 37.72 | 41.70 | 100.00% |
| `api-python` | 4777.0 | 8.56 | 19.52 | 23.36 | 100.00% |

## OLAP / Longitudinal Queries (p50 / p95 / p99 ms)

| Target | Q1 High BMI Cohort | Q2 Weight > 90kg | Q3 Multi-Entry Join | Q4 Population Agg | Q5 Longitudinal Timeline |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 1277.62 / 1490.48 / 1504.83 | 1301.37 / 1552.29 / 1579.92 | 2064.66 / 2608.77 / 2680.49 | 19287.40 / 21134.85 / 21419.98 | 2561.14 / 3239.29 / 3280.41 |
| `ferroehr` | 2400.16 / 2714.47 / 2714.66 | 2716.44 / 2877.05 / 2897.52 | 4861.84 / 5113.86 / 5125.36 | TIMEOUT (120000.84 ms) | 3785.57 / 3852.52 / 3860.94 |
| `api-rust` | 1.97 / 2.30 / 2.33 | 8.49 / 8.84 / 8.91 | 30.71 / 31.59 / 31.63 | 6.78 / 7.04 / 7.14 | 5.25 / 5.52 / 5.58 |
| `api-go` | 1.31 / 2.22 / 2.49 | 8.11 / 9.32 / 9.65 | 30.31 / 31.32 / 31.34 | 6.91 / 7.24 / 7.26 | 3.62 / 4.11 / 4.19 |
| `api-node` | 2.56 / 3.15 / 3.24 | 8.68 / 9.55 / 9.56 | 33.19 / 34.62 / 34.76 | 7.26 / 7.85 / 7.85 | 5.28 / 5.94 / 5.99 |
| `api-python` | 3.06 / 35.61 / 35.64 | 10.46 / 12.24 / 12.25 | 37.30 / 38.34 / 38.35 | 8.62 / 8.84 / 8.85 | 7.03 / 8.92 / 8.95 |

## Disk Footprint (PostgreSQL)

| Database | Total DB Size | User Tables | User Indexes |
|---|---:|---:|---:|
| sql-db (openEHR on SQL) | 107.53 MB | 44.62 MB | 55.19 MB |
| ehrbase-db (EHRbase) | 788.13 MB | 463.99 MB | 315.84 MB |
| ferroehr-db (FerroEHR) | 698.69 MB | 511.12 MB | 177.19 MB |
