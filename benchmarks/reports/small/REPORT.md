# openEHR on SQL vs CDR Benchmark Report

## Environment & Dataset

- **Host:** `macOS-15.8.2-arm64-arm-64bit (arm64)`
- **Dataset:** scale=`small`, `1000` patients × `10` visits = `10000` compositions (seed `42`)

## OLTP Writes (`POST /ehr/{id}/composition`)

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 1383.4 | 30.57 | 69.97 | 89.96 | 100.00% |
| `ferroehr` | 1355.6 | 21.81 | 84.51 | 366.72 | 100.00% |
| `api-rust` | 5702.2 | 6.87 | 12.98 | 35.79 | 100.00% |
| `api-go` | 6230.0 | 6.75 | 11.71 | 17.58 | 100.00% |
| `api-node` | 4755.3 | 9.49 | 14.62 | 21.61 | 100.00% |
| `api-python` | 4715.0 | 9.47 | 17.94 | 28.31 | 100.00% |

## OLTP Single-Patient Chart Reads

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 233.6 | 203.67 | 325.24 | 400.19 | 100.00% |
| `ferroehr` | 573.6 | 92.93 | 118.59 | 178.39 | 100.00% |
| `api-rust` | 14184.6 | 3.25 | 5.23 | 7.01 | 100.00% |
| `api-go` | 16596.8 | 1.61 | 5.53 | 9.55 | 100.00% |
| `api-node` | 9185.9 | 4.80 | 8.16 | 19.11 | 100.00% |
| `api-python` | 10582.0 | 3.12 | 11.96 | 19.10 | 100.00% |

## OLTP Mixed (80% Read / 20% Write)

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 256.7 | 193.80 | 310.68 | 400.51 | 100.00% |
| `ferroehr` | 612.3 | 88.37 | 118.50 | 178.21 | 100.00% |
| `api-rust` | 6705.8 | 4.40 | 30.13 | 41.05 | 100.00% |
| `api-go` | 12156.4 | 2.38 | 10.95 | 17.31 | 100.00% |
| `api-node` | 7213.5 | 3.83 | 23.24 | 40.46 | 100.00% |
| `api-python` | 7885.6 | 4.03 | 14.89 | 22.67 | 100.00% |

## OLAP / Longitudinal Queries (p50 / p95 / p99 ms)

| Target | Q1 High BMI Cohort | Q2 Weight > 90kg | Q3 Multi-Entry Join | Q4 Population Agg | Q5 Longitudinal Timeline |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 77.12 / 86.81 / 86.82 | 74.89 / 76.44 / 76.47 | 156.44 / 164.60 / 164.70 | 853.55 / 860.59 / 862.82 | 27.45 / 31.09 / 32.63 |
| `ferroehr` | 245.97 / 259.77 / 263.43 | 273.03 / 334.79 / 336.47 | 955.81 / 975.56 / 976.94 | 2792.32 / 3168.96 / 3176.56 | 614.33 / 660.33 / 662.92 |
| `api-rust` | 0.96 / 2.24 / 2.29 | 2.33 / 4.67 / 5.32 | 5.63 / 6.93 / 7.14 | 1.34 / 1.58 / 1.62 | 1.85 / 2.85 / 3.10 |
| `api-go` | 0.77 / 3.51 / 3.84 | 2.82 / 5.59 / 5.69 | 5.75 / 9.69 / 9.86 | 1.23 / 2.60 / 3.24 | 1.60 / 3.64 / 4.50 |
| `api-node` | 1.11 / 4.95 / 5.15 | 2.62 / 4.51 / 4.60 | 6.54 / 8.42 / 8.44 | 1.45 / 2.54 / 2.63 | 2.05 / 2.58 / 2.61 |
| `api-python` | 1.61 / 3.94 / 3.95 | 2.34 / 2.81 / 2.87 | 5.33 / 6.82 / 7.45 | 1.36 / 1.95 / 2.05 | 2.67 / 3.88 / 4.12 |

## Disk Footprint (PostgreSQL)

| Database | Total DB Size | User Tables | User Indexes |
|---|---:|---:|---:|
| sql-db (openEHR on SQL) | 27.64 MB | 9.01 MB | 10.93 MB |
| ehrbase-db (EHRbase) | 165.94 MB | 93.60 MB | 63.87 MB |
| ferroehr-db (FerroEHR) | 153.43 MB | 104.35 MB | 38.66 MB |
