# openEHR on SQL vs CDR Benchmark Report

## Environment & Dataset

- **Host:** `macOS-15.8.2-arm64-arm-64bit (arm64)`
- **Dataset:** scale=`small`, `1000` patients × `10` visits = `10000` compositions (seed `42`)

## OLTP Writes (`POST /ehr/{id}/composition`)

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 1666.7 | 24.38 | 61.26 | 78.46 | 100.00% |
| `ferroehr` | 1598.7 | 26.91 | 55.80 | 87.78 | 100.00% |
| `api-rust` | 5539.3 | 7.32 | 14.63 | 23.40 | 100.00% |
| `api-go` | 5646.1 | 6.47 | 13.53 | 26.34 | 100.00% |
| `api-node` | 4455.6 | 9.28 | 15.87 | 21.77 | 100.00% |
| `api-python` | 4451.4 | 7.76 | 16.32 | 105.27 | 100.00% |

## OLTP Single-Patient Chart Reads

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 89.2 | 400.46 | 1385.23 | 1685.25 | 100.00% |
| `ferroehr` | 733.1 | 80.00 | 89.18 | 96.91 | 100.00% |
| `api-rust` | 11639.6 | 4.14 | 6.41 | 8.41 | 100.00% |
| `api-go` | 16687.6 | 1.62 | 5.63 | 9.69 | 100.00% |
| `api-node` | 8804.9 | 5.09 | 8.27 | 19.36 | 100.00% |
| `api-python` | 11462.5 | 3.48 | 6.45 | 10.93 | 100.00% |

## OLTP Mixed (80% Read / 20% Write)

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 278.5 | 182.89 | 310.87 | 402.13 | 100.00% |
| `ferroehr` | 850.1 | 66.67 | 84.06 | 91.38 | 100.00% |
| `api-rust` | 6935.4 | 4.69 | 22.45 | 37.68 | 100.00% |
| `api-go` | 12737.9 | 2.19 | 10.70 | 17.17 | 100.00% |
| `api-node` | 7178.4 | 3.77 | 17.81 | 36.37 | 100.00% |
| `api-python` | 9650.6 | 3.44 | 12.20 | 20.98 | 100.00% |

## OLAP / Longitudinal Queries (p50 / p95 / p99 ms)

| Target | Q1 High BMI Cohort | Q2 Weight > 90kg | Q3 Multi-Entry Join | Q4 Population Agg | Q5 Longitudinal Timeline |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 78.13 / 86.42 / 86.75 | 75.16 / 77.32 / 77.44 | 158.09 / 164.01 / 164.20 | 838.38 / 881.72 / 883.72 | 26.24 / 30.67 / 31.66 |
| `ferroehr` | 589.31 / 603.11 / 603.83 | 610.90 / 632.52 / 638.21 | 666.10 / 695.61 / 695.94 | 3249.28 / 3612.25 / 3618.04 | 818.26 / 837.85 / 840.56 |
| `api-rust` | 1.22 / 6.31 / 6.37 | 2.45 / 5.48 / 5.49 | 5.34 / 6.04 / 6.15 | 1.38 / 2.24 / 2.37 | 1.85 / 3.11 / 3.23 |
| `api-go` | 0.73 / 5.75 / 6.94 | 2.23 / 5.77 / 6.19 | 4.75 / 5.61 / 5.78 | 1.09 / 2.99 / 3.35 | 1.65 / 4.74 / 5.26 |
| `api-node` | 1.16 / 5.49 / 5.79 | 2.24 / 4.93 / 4.94 | 5.33 / 6.13 / 6.23 | 1.11 / 2.78 / 2.96 | 1.82 / 3.21 / 3.26 |
| `api-python` | 1.05 / 6.61 / 7.48 | 2.91 / 6.37 / 6.57 | 5.78 / 7.37 / 7.65 | 1.31 / 1.96 / 2.01 | 2.29 / 4.43 / 5.55 |

## Disk Footprint (PostgreSQL)

| Database | Total DB Size | User Tables | User Indexes |
|---|---:|---:|---:|
| sql-db (openEHR on SQL) | 27.64 MB | 9.01 MB | 10.93 MB |
| ehrbase-db (EHRbase) | 165.25 MB | 93.41 MB | 63.62 MB |
| ferroehr-db (FerroEHR) | 151.26 MB | 103.23 MB | 38.13 MB |
