# openEHR on SQL vs CDR Benchmark Report

## Environment & Dataset

- **Host:** `macOS-15.8.2-arm64-arm-64bit (arm64)`
- **Dataset:** scale=`medium`, `5000` patients × `10` visits = `50000` compositions (seed `42`)

## OLTP Writes (`POST /ehr/{id}/composition`)

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 1605.5 | 25.50 | 62.08 | 78.69 | 100.00% |
| `ferroehr` | 1549.0 | 29.02 | 42.25 | 73.65 | 100.00% |
| `api-rust` | 6261.0 | 7.05 | 12.41 | 17.65 | 100.00% |
| `api-go` | 6121.0 | 6.50 | 12.61 | 18.95 | 100.00% |
| `api-node` | 4810.7 | 9.33 | 15.78 | 22.63 | 100.00% |
| `api-python` | 4116.1 | 7.53 | 20.51 | 43.79 | 100.00% |

## OLTP Single-Patient Chart Reads

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 238.1 | 200.26 | 376.07 | 471.63 | 100.00% |
| `ferroehr` | 795.7 | 74.34 | 89.67 | 93.37 | 100.00% |
| `api-rust` | 10993.3 | 4.47 | 6.41 | 7.99 | 100.00% |
| `api-go` | 18176.9 | 1.49 | 5.83 | 9.07 | 100.00% |
| `api-node` | 10409.1 | 4.16 | 6.63 | 24.99 | 100.00% |
| `api-python` | 14847.6 | 2.77 | 5.29 | 9.01 | 100.00% |

## OLTP Mixed (80% Read / 20% Write)

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 255.7 | 193.29 | 335.66 | 420.56 | 100.00% |
| `ferroehr` | 899.4 | 63.68 | 83.34 | 91.22 | 100.00% |
| `api-rust` | 10471.9 | 3.56 | 10.22 | 16.35 | 100.00% |
| `api-go` | 11532.8 | 2.20 | 11.01 | 18.01 | 100.00% |
| `api-node` | 7941.5 | 3.63 | 18.82 | 34.19 | 100.00% |
| `api-python` | 9610.5 | 3.51 | 12.54 | 19.02 | 100.00% |

## OLAP / Longitudinal Queries (p50 / p95 / p99 ms)

| Target | Q1 High BMI Cohort | Q2 Weight > 90kg | Q3 Multi-Entry Join | Q4 Population Agg | Q5 Longitudinal Timeline |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 663.14 / 700.74 / 701.20 | 692.78 / 736.41 / 736.47 | 1769.64 / 1863.22 / 1863.91 | 6090.37 / 6675.27 / 6696.45 | 37.38 / 82.44 / 83.07 |
| `ferroehr` | 1131.76 / 1146.36 / 1147.08 | 1232.64 / 1240.46 / 1240.50 | 10030.87 / 10057.99 / 10059.68 | TIMEOUT (30005.04 ms) | 1712.16 / 1739.93 / 1740.38 |
| `api-rust` | 1.38 / 10.49 / 10.55 | 5.96 / 10.52 / 10.60 | 14.53 / 20.62 / 20.96 | 4.57 / 5.44 / 5.50 | 2.59 / 4.00 / 4.36 |
| `api-go` | 0.90 / 1.66 / 1.89 | 4.34 / 7.21 / 7.84 | 12.83 / 13.56 / 13.60 | 3.91 / 4.42 / 4.62 | 2.03 / 2.31 / 2.33 |
| `api-node` | 0.98 / 9.14 / 9.39 | 5.58 / 10.14 / 10.40 | 13.59 / 18.88 / 18.91 | 4.34 / 5.80 / 5.81 | 2.39 / 3.35 / 3.48 |
| `api-python` | 1.42 / 7.09 / 7.11 | 5.64 / 12.06 / 12.06 | 13.56 / 23.44 / 23.46 | 4.40 / 5.70 / 5.76 | 3.11 / 3.89 / 3.90 |

## Disk Footprint (PostgreSQL)

| Database | Total DB Size | User Tables | User Indexes |
|---|---:|---:|---:|
| sql-db (openEHR on SQL) | 107.77 MB | 44.88 MB | 55.19 MB |
| ehrbase-db (EHRbase) | 788.18 MB | 463.77 MB | 316.16 MB |
| ferroehr-db (FerroEHR) | 699.91 MB | 509.42 MB | 180.53 MB |
