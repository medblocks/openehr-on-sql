#!/usr/bin/env python3
"""Aggregate k6 JSON summaries + storage report into benchmarks/results/REPORT.md."""

from __future__ import annotations

import json
import platform
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
RESULTS_DIR = HERE.parent / "results"

TARGETS = ["ehrbase", "ferroehr", "api-rust", "api-go", "api-node", "api-python"]
OLAP_QUERIES = [
    ("q1_high_bmi_cohort_ms", "Q1 High BMI Cohort"),
    ("q2_weight_threshold_cohort_ms", "Q2 Weight > 90kg (2025)"),
    ("q3_multi_entry_join_ms", "Q3 Multi-Entry Join"),
    ("q4_population_agg_ms", "Q4 Population Agg"),
    ("q5_longitudinal_patient_summary_ms", "Q5 Longitudinal Summary"),
]


def load_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def metric_vals(summary: dict[str, Any], name: str) -> dict[str, Any]:
    m = summary.get("metrics", {}).get(name, {})
    return m.get("values", m) if isinstance(m, dict) else {}


def fmt_ms(v: Any) -> str:
    return f"{float(v):.2f}" if v is not None else "—"


def fmt_rate(v: Any) -> str:
    return f"{float(v):.1f}" if v is not None else "—"


def fmt_pct(v: Any) -> str:
    return f"{float(v) * 100:.2f}%" if v is not None else "—"


def main() -> None:
    lines: list[str] = ["# openEHR on SQL vs CDR Benchmark Report", ""]

    meta = load_json(RESULTS_DIR / "dataset_meta.json")
    lines.append("## Environment & Dataset")
    lines.append("")
    lines.append(f"- **Host:** `{platform.platform()}` (`{platform.machine()}`)")
    if meta:
        lines.append(
            f"- **Dataset:** scale=`{meta['scale']}`, `{meta['patients']}` patients × "
            f"`{meta['visits_per_patient']}` visits = `{meta['compositions']}` compositions (seed `{meta['seed']}`)"
        )
    lines.append("")

    # OLTP tables
    oltp_specs = [
        ("oltp_write", "OLTP Writes (`POST /ehr/{id}/composition`)", "bench_write_ms", "bench_write_total", "bench_write_ok"),
        ("oltp_read", "OLTP Single-Patient Chart Reads", "bench_read_ms", "bench_read_total", "bench_read_ok"),
        ("oltp_mixed", "OLTP Mixed (80% Read / 20% Write)", "bench_mixed_ms", "bench_mixed_total", "bench_mixed_ok"),
    ]

    for prefix, title, lat_m, cnt_m, ok_m in oltp_specs:
        rows = []
        for t in TARGETS:
            s = load_json(RESULTS_DIR / f"{prefix}_{t}.summary.json")
            if not s:
                continue
            lat = metric_vals(s, lat_m)
            cnt = metric_vals(s, cnt_m)
            ok = metric_vals(s, ok_m)
            ok_rate = ok.get("value", ok.get("rate"))
            p99 = lat.get("p(99)", lat.get("max"))
            rows.append(
                f"| `{t}` | {fmt_rate(cnt.get('rate'))} | {fmt_ms(lat.get('med'))} | "
                f"{fmt_ms(lat.get('p(95)'))} | {fmt_ms(p99)} | {fmt_pct(ok_rate)} |"
            )
        if rows:
            lines.append(f"## {title}")
            lines.append("")
            lines.append("| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 (ms) | Success |")
            lines.append("|---|---:|---:|---:|---:|---:|")
            lines.extend(rows)
            lines.append("")

    # OLAP table (p50 / p95 per query)
    olap_rows = []
    for t in TARGETS:
        s = load_json(RESULTS_DIR / f"olap_queries_{t}.summary.json")
        if not s:
            continue
        cells = []
        for m_name, _ in OLAP_QUERIES:
            v = metric_vals(s, m_name)
            cells.append(f"{fmt_ms(v.get('med'))} / {fmt_ms(v.get('p(95)'))}")
        olap_rows.append(f"| `{t}` | " + " | ".join(cells) + " |")

    if olap_rows:
        lines.append("## OLAP / Longitudinal Queries (p50 / p95 ms)")
        lines.append("")
        header = "| Target | " + " | ".join(lbl for _, lbl in OLAP_QUERIES) + " |"
        sep = "|---|" + "|".join("---:" for _ in OLAP_QUERIES) + "|"
        lines.append(header)
        lines.append(sep)
        lines.extend(olap_rows)
        lines.append("")

    # Storage table
    storage = load_json(RESULTS_DIR / "storage.json")
    if storage:
        lines.append("## Disk Footprint (PostgreSQL)")
        lines.append("")
        lines.append("| Database | Total DB Size | User Tables | User Indexes |")
        lines.append("|---|---:|---:|---:|")
        for label, info in storage.items():
            db_mb = info["database_bytes"] / (1024 * 1024)
            tbl_mb = info["user_tables_bytes"] / (1024 * 1024)
            idx_mb = info["user_indexes_bytes"] / (1024 * 1024)
            lines.append(f"| {label} | {db_mb:.2f} MB | {tbl_mb:.2f} MB | {idx_mb:.2f} MB |")
        lines.append("")

    out = RESULTS_DIR / "REPORT.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {out}")
    print()
    print("\n".join(lines))


if __name__ == "__main__":
    main()
