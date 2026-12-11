# openEHR on SQL vs CDR Benchmark Report

## Environment & Dataset

- **Host:** `macOS-15.8.2-arm64-arm-64bit (arm64)`
- **Dataset:** scale=`medium`, `5000` patients × `10` visits = `50000` compositions (seed `42`)

## OLTP Writes (`POST /ehr/{id}/composition`)

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 1409.6 | 26.56 | 67.63 | 107.02 | 100.00% |
| `ferroehr` | 1843.7 | 21.11 | 47.55 | 79.83 | 100.00% |
| `api-rust` | 6013.9 | 7.06 | 13.39 | 23.04 | 100.00% |
| `api-go` | 5711.3 | 6.25 | 12.58 | 22.43 | 100.00% |
| `api-node` | 3719.4 | 9.85 | 19.32 | 55.99 | 100.00% |
| `api-python` | 5336.3 | 7.98 | 16.04 | 23.85 | 100.00% |

## OLTP Single-Patient Chart Reads

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 221.2 | 209.75 | 364.90 | 415.05 | 100.00% |
| `ferroehr` | 575.1 | 92.44 | 122.45 | 181.20 | 100.00% |
| `api-rust` | 13068.2 | 3.61 | 5.50 | 7.05 | 100.00% |
| `api-go` | 18026.6 | 1.52 | 5.89 | 9.21 | 100.00% |
| `api-node` | 10249.9 | 4.23 | 6.79 | 24.74 | 100.00% |
| `api-python` | 14777.8 | 2.93 | 5.31 | 8.35 | 100.00% |

## OLTP Mixed (80% Read / 20% Write)

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 269.9 | 189.40 | 298.24 | 373.09 | 100.00% |
| `ferroehr` | 798.2 | 75.90 | 99.39 | 110.27 | 100.00% |
| `api-rust` | 9420.3 | 3.45 | 12.40 | 27.82 | 100.00% |
| `api-go` | 12581.8 | 2.34 | 10.80 | 16.63 | 100.00% |
| `api-node` | 7036.8 | 3.91 | 17.66 | 34.39 | 100.00% |
| `api-python` | 9560.4 | 3.44 | 12.60 | 19.70 | 100.00% |

## OLAP / Longitudinal Queries (p50 / p95 / p99 ms)

| Target | Q1 High BMI Cohort | Q2 Weight > 90kg | Q3 Multi-Entry Join | Q4 Population Agg | Q5 Longitudinal Timeline |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 717.76 / 737.92 / 743.85 | 696.13 / 711.37 / 711.39 | 1798.18 / 1823.21 / 1824.28 | 6186.61 / 6694.81 / 6694.82 | 28.72 / 88.56 / 94.50 |
| `ferroehr` | 1141.21 / 1161.18 / 1161.26 | 1256.17 / 1288.02 / 1292.87 | 2624.98 / 2668.38 / 2668.77 | 80934.48 / 81547.04 / 81620.83 | 1772.29 / 1830.31 / 1830.92 |
| `api-rust` | 1.49 / 3.49 / 3.56 | 5.74 / 6.30 / 6.34 | 13.99 / 17.61 / 17.62 | 4.08 / 4.30 / 4.34 | 2.90 / 3.39 / 3.42 |
| `api-go` | 0.94 / 4.57 / 4.79 | 5.05 / 9.54 / 9.70 | 13.71 / 20.43 / 20.44 | 3.87 / 7.63 / 7.76 | 1.98 / 2.47 / 2.49 |
| `api-node` | 1.47 / 10.03 / 10.31 | 5.02 / 10.62 / 11.15 | 14.89 / 24.21 / 24.31 | 4.06 / 5.67 / 5.94 | 2.91 / 4.02 / 4.26 |
| `api-python` | 1.33 / 30.82 / 30.98 | 5.36 / 7.63 / 7.68 | 14.03 / 17.53 / 17.67 | 4.01 / 5.06 / 5.11 | 2.82 / 3.92 / 3.92 |

## Disk Footprint (PostgreSQL)

| Database | Total DB Size | User Tables | User Indexes |
|---|---:|---:|---:|
| sql-db (openEHR on SQL) | 107.77 MB | 44.88 MB | 55.19 MB |
| ehrbase-db (EHRbase) | 788.95 MB | 463.92 MB | 316.55 MB |
| ferroehr-db (FerroEHR) | 705.98 MB | 511.29 MB | 184.31 MB |
