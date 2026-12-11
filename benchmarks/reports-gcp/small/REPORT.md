# openEHR on SQL vs CDR Benchmark Report

## Environment & Dataset

- **Host:** `Linux-7.0.0-1021-gcp-x86_64-with-glibc2.39 (x86_64)`
- **Dataset:** scale=`small`, `1000` patients × `10` visits = `10000` compositions (seed `42`)

## OLTP Writes (`POST /ehr/{id}/composition`)

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 499.7 | 96.82 | 180.78 | 202.49 | 100.00% |
| `ferroehr` | 991.8 | 44.56 | 78.36 | 101.66 | 100.00% |
| `api-rust` | 3642.3 | 7.15 | 53.95 | 58.49 | 100.00% |
| `api-go` | 3708.1 | 7.15 | 53.46 | 58.24 | 100.00% |
| `api-node` | 1771.8 | 27.65 | 33.80 | 37.91 | 100.00% |
| `api-python` | 3271.2 | 12.90 | 28.88 | 36.95 | 100.00% |

## OLTP Single-Patient Chart Reads

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 83.5 | 596.76 | 901.62 | 1073.30 | 100.00% |
| `ferroehr` | 197.9 | 222.46 | 381.64 | 401.48 | 100.00% |
| `api-rust` | 10762.8 | 4.41 | 5.99 | 7.63 | 100.00% |
| `api-go` | 14382.9 | 2.57 | 7.62 | 19.70 | 100.00% |
| `api-node` | 3852.5 | 12.91 | 17.24 | 19.41 | 100.00% |
| `api-python` | 5597.7 | 8.59 | 11.29 | 12.93 | 100.00% |

## OLTP Mixed (80% Read / 20% Write)

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 101.8 | 491.55 | 803.04 | 988.44 | 100.00% |
| `ferroehr` | 227.0 | 204.46 | 316.57 | 400.39 | 100.00% |
| `api-rust` | 7489.0 | 4.03 | 26.15 | 36.14 | 100.00% |
| `api-go` | 7702.1 | 2.96 | 34.73 | 47.10 | 100.00% |
| `api-node` | 2971.3 | 12.43 | 37.70 | 42.75 | 100.00% |
| `api-python` | 4794.3 | 8.53 | 19.39 | 23.34 | 100.00% |

## OLAP / Longitudinal Queries (p50 / p95 / p99 ms)

| Target | Q1 High BMI Cohort | Q2 Weight > 90kg | Q3 Multi-Entry Join | Q4 Population Agg | Q5 Longitudinal Timeline |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 138.49 / 146.39 / 147.09 | 153.40 / 169.70 / 169.70 | 305.11 / 324.31 / 324.81 | 2899.37 / 2936.56 / 2942.51 | 51.92 / 53.66 / 53.72 |
| `ferroehr` | 482.00 / 494.80 / 496.63 | 528.62 / 551.34 / 553.72 | 1081.34 / 1118.59 / 1120.51 | 8310.43 / 8426.75 / 8432.87 | 1001.12 / 1021.08 / 1028.75 |
| `api-rust` | 2.73 / 3.36 / 3.40 | 4.27 / 4.99 / 5.00 | 11.66 / 12.79 / 12.89 | 2.09 / 2.28 / 2.29 | 3.97 / 5.19 / 5.60 |
| `api-go` | 1.36 / 2.35 / 2.53 | 3.80 / 6.94 / 7.02 | 18.92 / 20.04 / 20.22 | 2.66 / 3.35 / 3.38 | 3.30 / 4.23 / 4.24 |
| `api-node` | 2.37 / 3.17 / 3.36 | 6.89 / 7.35 / 7.36 | 21.29 / 22.70 / 22.74 | 3.10 / 3.95 / 4.02 | 4.72 / 6.53 / 6.64 |
| `api-python` | 2.54 / 3.91 / 3.91 | 4.77 / 5.58 / 5.58 | 11.97 / 13.47 / 13.48 | 2.55 / 2.98 / 2.98 | 5.52 / 6.07 / 6.07 |

## Disk Footprint (PostgreSQL)

| Database | Total DB Size | User Tables | User Indexes |
|---|---:|---:|---:|
| sql-db (openEHR on SQL) | 27.64 MB | 9.01 MB | 10.93 MB |
| ehrbase-db (EHRbase) | 165.78 MB | 93.62 MB | 63.63 MB |
| ferroehr-db (FerroEHR) | 152.74 MB | 104.23 MB | 38.27 MB |
