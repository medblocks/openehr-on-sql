# openEHR on SQL vs CDR Benchmark Report

## Environment & Dataset

- **Host:** `macOS-15.8.2-arm64-arm-64bit (arm64)`
- **Dataset:** scale=`xlarge`, `25000` patients × `10` visits = `250000` compositions (seed `42`)

## OLTP Writes (`POST /ehr/{id}/composition`)

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 1377.6 | 29.34 | 75.35 | 146.53 | 100.00% |
| `ferroehr` | 1198.0 | 34.94 | 70.87 | 136.58 | 100.00% |
| `api-rust` | 5936.4 | 7.18 | 15.08 | 24.42 | 100.00% |
| `api-go` | 6152.2 | 6.93 | 13.11 | 19.60 | 100.00% |
| `api-node` | 3983.1 | 11.32 | 18.14 | 33.36 | 100.00% |
| `api-python` | 4228.8 | 11.07 | 18.20 | 26.20 | 100.00% |

## OLTP Single-Patient Chart Reads

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 53.8 | 904.02 | 1509.33 | 1792.13 | 100.00% |
| `ferroehr` | 735.9 | 80.39 | 90.19 | 99.68 | 100.00% |
| `api-rust` | 10924.6 | 4.48 | 6.39 | 7.94 | 100.00% |
| `api-go` | 17868.7 | 1.61 | 5.79 | 8.89 | 100.00% |
| `api-node` | 9820.0 | 4.39 | 7.05 | 29.13 | 100.00% |
| `api-python` | 13864.7 | 2.68 | 7.69 | 12.18 | 100.00% |

## OLTP Mixed (80% Read / 20% Write)

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 66.0 | 792.75 | 1499.06 | 1796.07 | 100.00% |
| `ferroehr` | 809.2 | 70.13 | 87.85 | 105.62 | 100.00% |
| `api-rust` | 9491.4 | 3.96 | 11.68 | 17.12 | 100.00% |
| `api-go` | 12248.1 | 2.36 | 11.32 | 18.25 | 100.00% |
| `api-node` | 6845.9 | 4.02 | 26.83 | 45.13 | 100.00% |
| `api-python` | 8894.8 | 3.70 | 14.20 | 22.35 | 100.00% |

## OLAP / Longitudinal Queries (p50 / p95 / p99 ms)

| Target | Q1 High BMI Cohort | Q2 Weight > 90kg | Q3 Multi-Entry Join | Q4 Population Agg | Q5 Longitudinal Timeline |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 5298.59 / 5541.08 / 5639.99 | 5305.66 / 5725.39 / 5783.78 | 11945.70 / 12428.95 / 12496.39 | TIMEOUT (120001.58 ms) | 24952.70 / 28975.88 / 29984.38 |
| `ferroehr` | 8497.88 / 9135.42 / 9135.81 | 8607.63 / 10133.63 / 10134.02 | 16212.81 / 16982.80 / 16982.81 | 25407.96 / 25844.49 / 25844.70 | TIMEOUT (30004.38 ms) |
| `api-rust` | 1.09 / 4.01 / 4.14 | 12.64 / 23.75 / 24.80 | 36.50 / 49.60 / 51.08 | 13.53 / 17.67 / 18.68 | 2.56 / 7.60 / 10.52 |
| `api-go` | 0.95 / 7.54 / 8.54 | 14.81 / 20.96 / 21.60 | 34.68 / 53.80 / 53.82 | 11.64 / 12.84 / 13.34 | 2.30 / 3.07 / 3.25 |
| `api-node` | 1.42 / 8.58 / 8.96 | 12.91 / 22.41 / 22.49 | 35.13 / 40.43 / 42.48 | 11.49 / 14.59 / 15.06 | 3.00 / 5.27 / 5.70 |
| `api-python` | 1.32 / 37.66 / 37.68 | 12.55 / 15.14 / 15.19 | 37.65 / 38.92 / 39.07 | 12.00 / 29.95 / 30.41 | 3.11 / 4.63 / 5.15 |

## Disk Footprint (PostgreSQL)

| Database | Total DB Size | User Tables | User Indexes |
|---|---:|---:|---:|
| sql-db (openEHR on SQL) | 488.80 MB | 216.98 MB | 264.12 MB |
| ehrbase-db (EHRbase) | 3900.68 MB | 2315.71 MB | 1576.67 MB |
| ferroehr-db (FerroEHR) | 3434.65 MB | 2541.09 MB | 883.48 MB |
