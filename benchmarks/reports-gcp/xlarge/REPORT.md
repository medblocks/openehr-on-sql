# openEHR on SQL vs CDR Benchmark Report

## Environment & Dataset

- **Host:** `Linux-7.0.0-1021-gcp-x86_64-with-glibc2.39 (x86_64)`
- **Dataset:** scale=`xlarge`, `25000` patients × `10` visits = `250000` compositions (seed `42`)

## OLTP Writes (`POST /ehr/{id}/composition`)

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 480.7 | 98.84 | 183.43 | 201.10 | 100.00% |
| `ferroehr` | 815.4 | 69.68 | 84.13 | 100.12 | 100.00% |
| `api-rust` | 3101.7 | 7.94 | 58.12 | 63.06 | 100.00% |
| `api-go` | 3093.2 | 7.96 | 57.33 | 79.63 | 100.00% |
| `api-node` | 1715.7 | 27.75 | 34.75 | 66.89 | 100.00% |
| `api-python` | 2786.8 | 11.95 | 39.49 | 81.74 | 100.00% |

## OLTP Single-Patient Chart Reads

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 21.2 | 2394.09 | 3703.11 | 4364.17 | 100.00% |
| `ferroehr` | 192.3 | 281.13 | 388.59 | 405.95 | 100.00% |
| `api-rust` | 10471.2 | 4.50 | 6.16 | 8.57 | 100.00% |
| `api-go` | 11347.0 | 2.88 | 10.19 | 32.52 | 100.00% |
| `api-node` | 3752.5 | 13.06 | 18.12 | 25.15 | 100.00% |
| `api-python` | 5703.3 | 8.06 | 13.14 | 16.66 | 100.00% |

## OLTP Mixed (80% Read / 20% Write)

| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 26.5 | 1911.20 | 3387.44 | 4193.53 | 100.00% |
| `ferroehr` | 226.5 | 204.59 | 312.85 | 393.59 | 100.00% |
| `api-rust` | 6724.8 | 3.88 | 36.48 | 44.53 | 100.00% |
| `api-go` | 6683.6 | 3.21 | 41.72 | 52.13 | 100.00% |
| `api-node` | 2963.9 | 12.46 | 37.99 | 42.72 | 100.00% |
| `api-python` | 4723.5 | 8.70 | 19.92 | 24.63 | 100.00% |

## OLAP / Longitudinal Queries (p50 / p95 / p99 ms)

| Target | Q1 High BMI Cohort | Q2 Weight > 90kg | Q3 Multi-Entry Join | Q4 Population Agg | Q5 Longitudinal Timeline |
|---|---:|---:|---:|---:|---:|
| `ehrbase` | 2256.18 / 6041.65 / 6194.65 | 3159.48 / 6269.84 / 6395.13 | 4350.38 / 13763.10 / 13856.16 | TIMEOUT (1663.83 ms) | 2947.80 / 7561.46 / 9837.02 |
| `ferroehr` | 15991.77 / 17330.82 / 17561.58 | 17837.30 / 26195.23 / 27105.66 | TIMEOUT (120000.81 ms) | 46572.94 / 48289.28 / 48525.94 | 27090.90 / 28754.62 / 28757.44 |
| `api-rust` | 1.82 / 2.88 / 2.92 | 20.49 / 37.37 / 38.61 | 61.89 / 69.78 / 70.80 | 20.15 / 43.08 / 43.20 | 5.84 / 6.15 / 6.17 |
| `api-go` | 1.42 / 9.96 / 14.61 | 18.84 / 21.40 / 21.51 | 63.28 / 76.08 / 76.11 | 18.46 / 37.13 / 37.18 | 4.01 / 14.03 / 20.31 |
| `api-node` | 2.86 / 3.92 / 4.14 | 20.76 / 24.30 / 24.55 | 71.41 / 80.80 / 81.05 | 20.80 / 36.31 / 36.49 | 6.16 / 24.94 / 25.32 |
| `api-python` | 2.73 / 20.03 / 30.93 | 20.80 / 30.55 / 32.26 | 58.45 / 71.07 / 74.48 | 19.39 / 35.45 / 39.52 | 6.43 / 7.29 / 7.62 |

## Disk Footprint (PostgreSQL)

| Database | Total DB Size | User Tables | User Indexes |
|---|---:|---:|---:|
| sql-db (openEHR on SQL) | 488.80 MB | 216.98 MB | 264.12 MB |
| ehrbase-db (EHRbase) | 3899.75 MB | 2315.71 MB | 1575.70 MB |
| ferroehr-db (FerroEHR) | 3429.78 MB | 2542.94 MB | 876.47 MB |
