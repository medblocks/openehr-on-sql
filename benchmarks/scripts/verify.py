#!/usr/bin/env python3
"""Verify that SQL (openEHR on SQL) and AQL (EHRbase, FerroEHR) return matching results
for every benchmark query before running timing measurements.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path
from typing import Any

import httpx
import psycopg

HERE = Path(__file__).resolve().parent
BENCH_DIR = HERE.parent
QUERIES = json.loads((BENCH_DIR / "queries" / "queries.json").read_text(encoding="utf-8"))
RESULTS_DIR = Path(os.environ.get("BENCH_RESULTS_DIR", str(BENCH_DIR / "results")))

OLAP_IDS = [
    "q1_high_bmi_cohort",
    "q2_weight_threshold_cohort",
    "q3_multi_entry_join",
    "q4_population_agg",
    "q5_longitudinal_patient_summary",
]


def run_sql(dsn: str, sql: str, params: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()


def run_aql(base_url: str, aql: str) -> list[list[Any]]:
    r = httpx.post(
        f"{base_url.rstrip('/')}/query/aql",
        json={"q": aql},
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        timeout=120.0,
    )
    if r.status_code != 200:
        raise RuntimeError(f"AQL failed ({r.status_code}): {r.text[:400]}")
    return r.json().get("rows", [])


def approx_equal(a: float, b: float, tol: float = 1e-4) -> bool:
    return math.isclose(float(a), float(b), rel_tol=tol, abs_tol=tol)


def main() -> None:
    ap = argparse.ArgumentParser(description="Verify query result parity across Postgres, EHRbase, and FerroEHR.")
    ap.add_argument("--targets", default="postgres,ehrbase,ferroehr")
    ap.add_argument("--pg-dsn", default=os.environ.get("BENCH_PG_DSN", "postgresql://bench:bench@127.0.0.1:55432/bench"))
    ap.add_argument("--ehrbase-url", default=os.environ.get("EHRBASE_URL", "http://127.0.0.1:8081/ehrbase/rest/openehr/v1"))
    ap.add_argument("--ferroehr-url", default=os.environ.get("FERROEHR_URL", "http://ferroehr:ferroehr@127.0.0.1:8080/ferroehr/rest/openehr/v1"))
    args = ap.parse_args()

    targets = [t.strip() for t in args.targets.split(",") if t.strip()]
    ehr_ids = json.loads((RESULTS_DIR / "ehr_ids.json").read_text(encoding="utf-8"))
    sample_ehr = ehr_ids[0]

    cdr_urls = {"ehrbase": args.ehrbase_url, "ferroehr": args.ferroehr_url}
    failures = 0

    # 1. Verify chart_read on sample_ehr
    sql_chart = run_sql(args.pg_dsn, QUERIES["chart_read"]["sql"].replace("$1", "%s"), (sample_ehr,))
    print(f"[chart_read] postgres={len(sql_chart)} rows", end="")
    for cdr in ("ehrbase", "ferroehr"):
        if cdr not in targets:
            continue
        rows = run_aql(cdr_urls[cdr], QUERIES["chart_read"]["aql"].replace("$ehr_id", sample_ehr))
        print(f" | {cdr}={len(rows)} rows", end="")
        if len(rows) != len(sql_chart):
            print(f" [MISMATCH]", end="")
            failures += 1
    print()

    # 2. Verify Q1..Q5
    for qid in OLAP_IDS:
        sql_rows = run_sql(args.pg_dsn, QUERIES[qid]["sql"])
        print(f"[{qid}] postgres={len(sql_rows)} rows", end="")
        for cdr in ("ehrbase", "ferroehr"):
            if cdr not in targets:
                continue
            try:
                rows = run_aql(cdr_urls[cdr], QUERIES[qid]["aql"])
            except Exception as exc:
                print(f" | {cdr}=ERROR({exc})", end="")
                failures += 1
                continue
            print(f" | {cdr}={len(rows)} rows", end="")
            if len(rows) != len(sql_rows):
                print(f" [ROW COUNT MISMATCH]", end="")
                failures += 1
                continue
            if qid == "q4_population_agg" and sql_rows and rows:
                s_cnt, s_avg, s_min, s_max = sql_rows[0]
                c_cnt, c_avg, c_min, c_max = rows[0]
                if int(s_cnt) != int(c_cnt) or not (
                    approx_equal(s_avg, c_avg) and approx_equal(s_min, c_min) and approx_equal(s_max, c_max)
                ):
                    print(f" [AGG MISMATCH sql={sql_rows[0]} {cdr}={rows[0]}]", end="")
                    failures += 1
        print()

    if failures:
        print(f"\nFAILED: {failures} parity mismatch(es) detected.", file=sys.stderr)
        sys.exit(1)
    print("\nOK: all verified targets returned matching results.")


if __name__ == "__main__":
    main()
