# openEHR on SQL vs CDR Benchmark Report

## Environment & Dataset

- **Host:** `macOS-15.8.2-arm64-arm-64bit (arm64)`
- **Dataset:** scale=`large`, `10000` patients × `10` visits = `100000` compositions (seed `42`)

## OLTP Writes (`POST /ehr/{id}/composition`)

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 1512.1 | 26.66 | 64.38 | 102.39 | 100.00% |
| `ferroehr` | 1400.6 | 32.39 | 46.60 | 102.67 | 100.00% |
| `api-rust` | 5255.2 | 7.87 | 15.36 | 24.74 | 100.00% |
| `api-go` | 6334.1 | 6.77 | 12.42 | 18.04 | 100.00% |
| `api-node` | 4193.3 | 9.65 | 16.12 | 32.47 | 100.00% |
| `api-python` | 5398.1 | 8.14 | 15.00 | 20.42 | 100.00% |

## OLTP Single-Patient Chart Reads

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 222.8 | 206.45 | 393.65 | 487.85 | 100.00% |
| `ferroehr` | 780.8 | 75.61 | 90.33 | 93.97 | 100.00% |
| `api-rust` | 11240.0 | 4.33 | 6.30 | 7.91 | 100.00% |
| `api-go` | 18144.1 | 1.50 | 5.83 | 8.88 | 100.00% |
| `api-node` | 10324.2 | 4.20 | 6.48 | 26.16 | 100.00% |
| `api-python` | 13726.6 | 3.02 | 6.76 | 9.77 | 100.00% |

## OLTP Mixed (80% Read / 20% Write)

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 266.3 | 189.94 | 314.20 | 400.30 | 100.00% |
| `ferroehr` | 907.6 | 60.14 | 85.35 | 92.20 | 100.00% |
| `api-rust` | 10220.6 | 3.67 | 10.52 | 16.06 | 100.00% |
| `api-go` | 12402.6 | 2.22 | 11.00 | 16.92 | 100.00% |
| `api-node` | 7207.4 | 4.04 | 18.62 | 39.17 | 100.00% |
| `api-python` | 9757.4 | 3.61 | 12.18 | 17.98 | 100.00% |

## OLAP / Longitudinal Queries (p50 / p95 / p99 ms)

| Target | Q1 High BMI Cohort | Q2 Weight > 90kg | Q3 Multi-Entry Join | Q4 Population Agg | Q5 Longitudinal Timeline |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 1809.07 / 1954.57 / 1971.37 | 1831.58 / 1900.17 / 1900.36 | 4221.10 / 4318.34 / 4349.83 | 20223.65 / 20521.72 / 20596.19 | 3164.54 / 3482.48 / 3487.67 |
| `ferroehr` | 2029.51 / 2129.38 / 2129.51 | 2221.33 / 2360.94 / 2361.44 | TIMEOUT (30002.63 ms) | 7569.56 / 7676.36 / 7715.55 | 3847.96 / 3878.00 / 3883.16 |
| `api-rust` | 1.42 / 2.69 / 2.84 | 7.78 / 9.73 / 9.75 | 23.09 / 26.52 / 26.71 | 8.69 / 9.27 / 9.43 | 2.70 / 3.53 / 3.56 |
| `api-go` | 0.91 / 6.29 / 6.80 | 8.03 / 14.01 / 14.47 | 22.09 / 31.11 / 31.13 | 8.80 / 10.85 / 11.12 | 2.20 / 2.68 / 2.91 |
| `api-node` | 1.38 / 4.24 / 4.39 | 7.71 / 15.00 / 15.29 | 22.22 / 29.03 / 29.04 | 9.08 / 11.36 / 11.44 | 2.66 / 3.07 / 3.18 |
| `api-python` | 1.40 / 30.72 / 30.74 | 7.57 / 12.19 / 12.27 | 22.64 / 26.76 / 26.95 | 9.43 / 11.82 / 11.83 | 3.34 / 5.22 / 5.87 |

## Disk Footprint (PostgreSQL)

| Database | Total DB Size | User Tables | User Indexes |
|---|---:|---:|---:|
| sql-db (openEHR on SQL) | 205.47 MB | 88.00 MB | 109.77 MB |
| ehrbase-db (EHRbase) | 1567.79 MB | 927.06 MB | 632.44 MB |
| ferroehr-db (FerroEHR) | 1383.74 MB | 1017.26 MB | 356.55 MB |
