#!/usr/bin/env python3
"""Measure PostgreSQL database & relation disk footprints across openEHR on SQL, EHRbase, and FerroEHR."""

from __future__ import annotations

import json
import os
from pathlib import Path

import psycopg

HERE = Path(__file__).resolve().parent
RESULTS_DIR = Path(os.environ.get("BENCH_RESULTS_DIR", str(HERE.parent / "results")))

DBS = {
    "sql-db (openEHR on SQL)": os.environ.get("BENCH_PG_DSN", "postgresql://bench:bench@127.0.0.1:55432/bench"),
    "ehrbase-db (EHRbase)": os.environ.get("EHRBASE_PG_DSN", "postgresql://postgres:postgres@127.0.0.1:55433/ehrbase"),
    "ferroehr-db (FerroEHR)": os.environ.get("FERROEHR_PG_DSN", "postgresql://ferroehr:ferroehr@127.0.0.1:55434/ferroehr"),
}


def inspect_db(dsn: str) -> dict:
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_database_size(current_database());")
            db_bytes = cur.fetchone()[0]
            cur.execute(
                """
                SELECT nspname || '.' || relname AS rel,
                       pg_table_size(c.oid) AS table_bytes,
                       pg_indexes_size(c.oid) AS index_bytes,
                       pg_total_relation_size(c.oid) AS total_bytes
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE c.relkind = 'r'
                  AND n.nspname NOT IN ('pg_catalog', 'information_schema')
                ORDER BY pg_total_relation_size(c.oid) DESC
                LIMIT 10;
                """
            )
            top = [
                {"relation": r[0], "table_bytes": r[1], "index_bytes": r[2], "total_bytes": r[3]}
                for r in cur.fetchall()
            ]
            cur.execute(
                """
                SELECT COALESCE(SUM(pg_table_size(c.oid)), 0),
                       COALESCE(SUM(pg_indexes_size(c.oid)), 0),
                       COALESCE(SUM(pg_total_relation_size(c.oid)), 0)
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE c.relkind = 'r'
                  AND n.nspname NOT IN ('pg_catalog', 'information_schema');
                """
            )
            tbl_sum, idx_sum, tot_sum = cur.fetchone()
    return {
        "database_bytes": int(db_bytes),
        "user_tables_bytes": int(tbl_sum),
        "user_indexes_bytes": int(idx_sum),
        "user_total_bytes": int(tot_sum),
        "top_relations": top,
    }


def fmt_mb(n: int) -> str:
    return f"{n / (1024 * 1024):.2f} MB"


def main() -> None:
    report = {}
    for label, dsn in DBS.items():
        try:
            info = inspect_db(dsn)
            report[label] = info
            print(
                f"{label:28s} | db={fmt_mb(info['database_bytes']):>10s} | "
                f"tables={fmt_mb(info['user_tables_bytes']):>10s} | "
                f"indexes={fmt_mb(info['user_indexes_bytes']):>10s}"
            )
        except Exception as exc:
            print(f"{label:28s} | skipped ({exc})")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "storage.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
