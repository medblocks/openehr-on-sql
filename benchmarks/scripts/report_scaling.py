#!/usr/bin/env python3
"""Generate a unified multi-scale scaling comparison dashboard across small, medium, large, and xlarge.

Reads benchmarks/reports/{small,medium,large,xlarge}/ (or benchmarks/results/) and writes:
  - benchmarks/reports/SCALING.md
  - benchmarks/reports/index.html
"""

from __future__ import annotations

import json
import os
import platform
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
BENCH_DIR = HERE.parent
SRC_DIR = Path(os.environ.get("BENCH_REPORTS_SRC", str(BENCH_DIR / "reports")))
OUT_DIR = Path(os.environ.get("BENCH_REPORTS_OUT", str(BENCH_DIR / "reports")))

SCALES = ["small", "medium", "large", "xlarge"]
TARGETS = ["ehrbase", "ferroehr", "api-rust", "api-go", "api-node", "api-python"]
TARGET_LABELS = {
    "ehrbase": "EHRbase (Java CDR)",
    "ferroehr": "FerroEHR (Rust CDR)",
    "api-rust": "Rust (Axum + sqlx)",
    "api-go": "Go (net/http + pgx)",
    "api-node": "Node (Fastify + pg)",
    "api-python": "Python (FastAPI + asyncpg)",
}
TARGET_COLORS = {
    "ehrbase": "#d97706",
    "ferroehr": "#dc2626",
    "api-rust": "#2563eb",
    "api-go": "#0891b2",
    "api-node": "#16a34a",
    "api-python": "#7c3aed",
}
OLAP_QUERIES = [
    ("q1_high_bmi_cohort_ms", "Q1 High BMI Cohort"),
    ("q2_weight_threshold_cohort_ms", "Q2 Weight > 90kg"),
    ("q3_multi_entry_join_ms", "Q3 Multi-Entry Join"),
    ("q4_population_agg_ms", "Q4 Population Agg"),
    ("q5_longitudinal_patient_summary_ms", "Q5 Longitudinal Timeline"),
]


def load_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def metric_vals(summary: dict[str, Any], name: str) -> dict[str, Any]:
    m = summary.get("metrics", {}).get(name, {})
    return m.get("values", m) if isinstance(m, dict) else {}


def parse_duration_secs(s: str) -> float:
    s = s.strip().lower()
    if s.endswith("ms"):
        return float(s[:-2]) / 1000.0
    if s.endswith("s"):
        return float(s[:-1])
    if s.endswith("m"):
        return float(s[:-1]) * 60.0
    return float(s)


def collect_data() -> dict[str, Any]:
    measure_secs = parse_duration_secs(os.environ.get("BENCH_DURATION", "30s"))
    scales_present = []
    out: dict[str, Any] = {
        "host": f"{platform.platform()} ({platform.machine()})",
        "scales": [],
        "compositions": {},
        "targets": TARGETS,
        "targetLabels": TARGET_LABELS,
        "targetColors": TARGET_COLORS,
        "olapQueries": [{"key": k, "label": lbl} for k, lbl in OLAP_QUERIES],
        "oltp": {w: {t: {} for t in TARGETS} for w in ("oltp_read", "oltp_write", "oltp_mixed")},
        "olap": {q: {t: {} for t in TARGETS} for q, _ in OLAP_QUERIES},
        "storage": {},
        "k6Links": {},
    }

    oltp_map = {
        "oltp_read": ("bench_read_ms", "bench_read_total"),
        "oltp_write": ("bench_write_ms", "bench_write_total"),
        "oltp_mixed": ("bench_mixed_ms", "bench_mixed_total"),
    }

    for sc in SCALES:
        d = SRC_DIR / sc
        meta = load_json(d / "dataset_meta.json")
        if not meta:
            continue
        scales_present.append(sc)
        out["compositions"][sc] = meta["compositions"]

        for w, (lat_m, cnt_m) in oltp_map.items():
            for t in TARGETS:
                s = load_json(d / f"{w}_{t}.summary.json")
                if not s:
                    continue
                lat = metric_vals(s, lat_m)
                cnt = metric_vals(s, cnt_m)
                rate = (float(cnt["count"]) / measure_secs) if (cnt.get("count") is not None and measure_secs > 0) else cnt.get("rate")
                out["oltp"][w][t][sc] = {
                    "rate": rate,
                    "p50": lat.get("med"),
                    "p95": lat.get("p(95)"),
                    "p99": lat.get("p(99)", lat.get("max")),
                }

        for t in TARGETS:
            s = load_json(d / f"olap_queries_{t}.summary.json")
            if not s:
                continue
            checks = s.get("root_group", {}).get("checks", {})
            for qk, _ in OLAP_QUERIES:
                qid = qk.removesuffix("_ms")
                v = metric_vals(s, qk)
                chk = checks.get(f"{qid} status 200", {})
                failed = chk.get("fails", 0) > 0 and chk.get("passes", 0) == 0
                out["olap"][qk][t][sc] = {
                    "p50": v.get("med"),
                    "p95": v.get("p(95)"),
                    "p99": v.get("p(99)", v.get("max")),
                    "timeout": failed,
                }

        st = load_json(d / "storage.json")
        if st:
            out["storage"][sc] = {
                k: round(v["database_bytes"] / (1024 * 1024), 2) for k, v in st.items()
            }

        k6_files = sorted(p.name for p in d.glob("k6_*.html"))
        out["k6Links"][sc] = k6_files

    out["scales"] = scales_present
    return out


def build_html(data: dict[str, Any]) -> str:
    payload = json.dumps(data)
    scale_cards = "".join(
        f'<a class="scale-link" href="{sc}/report.html"><strong>{sc.upper()}</strong><br>'
        f'<span>{data["compositions"][sc]:,} compositions</span></a>'
        for sc in data["scales"]
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>openEHR on SQL vs CDR — Multi-Scale Scaling Benchmark</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js"></script>
<style>
  :root {{ --bg:#f8fafc; --card:#fff; --text:#0f172a; --muted:#475569; --border:#e2e8f0; --accent:#2563eb; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; background:var(--bg); color:var(--text); line-height:1.5; }}
  .wrap {{ max-width:1200px; margin:0 auto; padding:32px 24px 64px; }}
  h1 {{ margin:0 0 8px; font-size:28px; letter-spacing:-0.02em; }}
  .sub {{ color:var(--muted); font-size:14px; margin:0 0 22px; }}
  .scale-links {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:12px; margin-bottom:24px; }}
  a.scale-link {{ display:block; background:var(--card); border:1px solid var(--border); border-radius:10px; padding:14px 16px; text-decoration:none; color:var(--text); transition:border-color .15s; }}
  a.scale-link:hover {{ border-color:var(--accent); }}
  a.scale-link span {{ font-size:13px; color:var(--muted); }}
  .card {{ background:var(--card); border:1px solid var(--border); border-radius:12px; padding:20px 22px; margin-bottom:22px; }}
  .card h2 {{ margin:0 0 6px; font-size:18px; }}
  .card p.desc {{ margin:0 0 14px; color:var(--muted); font-size:13.5px; }}
  .grid-2 {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(500px,1fr)); gap:20px; }}
  .chart-box {{ position:relative; height:330px; }}
  .chart-box.tall {{ height:380px; }}
  .controls {{ display:flex; gap:8px; flex-wrap:wrap; margin-bottom:12px; align-items:center; }}
  button.toggle {{ border:1px solid var(--border); background:#f1f5f9; color:var(--text); border-radius:6px; padding:5px 11px; font-size:12px; cursor:pointer; }}
  button.toggle.active {{ background:var(--accent); color:#fff; border-color:var(--accent); }}
  .k6-list {{ display:flex; flex-wrap:wrap; gap:8px; margin-top:8px; }}
  .k6-list a {{ font-size:12px; padding:4px 9px; background:#f1f5f9; border:1px solid var(--border); border-radius:6px; text-decoration:none; color:var(--text); }}
  .k6-list a:hover {{ border-color:var(--accent); color:var(--accent); }}
  footer {{ color:var(--muted); font-size:12px; margin-top:24px; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>openEHR on SQL vs CDR — Multi-Scale Benchmark (10k → 250k)</h1>
  <p class="sub">
    <strong>Host:</strong> {data['host']} &nbsp;|&nbsp;
    <strong>Budgets:</strong> 4.0 CPU / 16 GB RAM per app &amp; per DB (native arm64) &nbsp;|&nbsp;
    <strong>OLTP:</strong> 50 VUs, 10s warmup + 30s measure
  </p>

  <div class="scale-links">{scale_cards}</div>

  <div class="grid-2">
    <div class="card">
      <h2>OLTP Chart Reads Scaling (req/s — higher is better)</h2>
      <p class="desc">Single-patient last-10-visits chart load at 50 VUs from 10,000 to 250,000 compositions.</p>
      <div class="chart-box"><canvas id="readsScaling"></canvas></div>
    </div>

    <div class="card">
      <h2>OLTP Writes Scaling (req/s — higher is better)</h2>
      <p class="desc">Multi-table Growth Chart commits at 50 VUs with full Postgres PK/FK/UNIQUE/CHECK constraints active.</p>
      <div class="chart-box"><canvas id="writesScaling"></canvas></div>
    </div>
  </div>

  <div class="card">
    <h2>OLAP / Longitudinal Query Scaling (<span id="olapQueryTitle">Q3 Multi-Entry Join</span> · <span id="olapPctTitle">p95</span> ms — lower is better)</h2>
    <p class="desc">Select any query (Q1–Q5) and percentile (p50 / p95 / p99). At 50k–250k rows, CDR AQL queries climb into multi-second and 30s–120s timeout territory while indexed SQL stays under ~55 ms.</p>
    <div class="controls" id="olapQueryBtns"></div>
    <div class="controls">
      <button class="toggle" id="olapP50" onclick="setOlapPct('p50')">p50</button>
      <button class="toggle active" id="olapP95" onclick="setOlapPct('p95')">p95</button>
      <button class="toggle" id="olapP99" onclick="setOlapPct('p99')">p99</button>
      <span style="width:12px"></span>
      <button class="toggle active" id="olapLog" onclick="setOlapScale('logarithmic')">Log</button>
      <button class="toggle" id="olapLin" onclick="setOlapScale('linear')">Linear</button>
    </div>
    <div class="chart-box tall"><canvas id="olapScaling"></canvas></div>
  </div>

  <div class="grid-2">
    <div class="card">
      <h2>OLTP Mixed 80/20 Scaling (req/s — higher is better)</h2>
      <p class="desc">80% single-patient chart reads / 20% composition writes at 50 VUs.</p>
      <div class="chart-box"><canvas id="mixedScaling"></canvas></div>
    </div>

    <div class="card">
      <h2>PostgreSQL Disk Footprint Scaling (MB — lower is better)</h2>
      <p class="desc">Total PostgreSQL database size from 10k to 250k compositions (sql-db stays 7x–8x smaller).</p>
      <div class="chart-box"><canvas id="storageScaling"></canvas></div>
    </div>
  </div>

  <div class="card">
    <h2>Official k6 Built-In Dashboards (xlarge · 250k compositions)</h2>
    <p class="desc">Time-series throughput, latency, HTTP breakdown, and checks exported directly by k6 v1.1.0.</p>
    <div class="k6-list" id="k6Links"></div>
  </div>

  <footer>
    Generated by <code>benchmarks/scripts/report_scaling.py</code>. Click any scale card above to open its full per-scale dashboard.
  </footer>
</div>

<script>
const DATA = {payload};
const xLabels = DATA.scales.map(s => `${{s}} (${{(DATA.compositions[s]/1000).toFixed(0)}}k)`);

function logTick(v) {{
  const l = Math.log10(v);
  if (Math.abs(l - Math.round(l)) < 1e-6) return v >= 1000 ? (v/1000) + 's' : v + ' ms';
  return '';
}}

function lineDatasets(seriesByTarget, field) {{
  return DATA.targets.map(t => ({{
    label: DATA.targetLabels[t],
    data: DATA.scales.map(s => seriesByTarget[t]?.[s]?.[field] ?? null),
    borderColor: DATA.targetColors[t],
    backgroundColor: DATA.targetColors[t],
    tension: 0.2,
    borderWidth: 2.5,
    pointRadius: 4,
  }}));
}}

new Chart(document.getElementById('readsScaling'), {{
  type: 'line',
  data: {{ labels: xLabels, datasets: lineDatasets(DATA.oltp.oltp_read, 'rate') }},
  options: {{ responsive: true, maintainAspectRatio: false, plugins: {{ legend: {{ position: 'bottom' }} }}, scales: {{ y: {{ beginAtZero: true, title: {{ display: true, text: 'req/s' }} }} }} }}
}});

new Chart(document.getElementById('writesScaling'), {{
  type: 'line',
  data: {{ labels: xLabels, datasets: lineDatasets(DATA.oltp.oltp_write, 'rate') }},
  options: {{ responsive: true, maintainAspectRatio: false, plugins: {{ legend: {{ position: 'bottom' }} }}, scales: {{ y: {{ beginAtZero: true, title: {{ display: true, text: 'req/s' }} }} }} }}
}});

new Chart(document.getElementById('mixedScaling'), {{
  type: 'line',
  data: {{ labels: xLabels, datasets: lineDatasets(DATA.oltp.oltp_mixed, 'rate') }},
  options: {{ responsive: true, maintainAspectRatio: false, plugins: {{ legend: {{ position: 'bottom' }} }}, scales: {{ y: {{ beginAtZero: true, title: {{ display: true, text: 'req/s' }} }} }} }}
}});

// OLAP interactive scaling chart
let curQuery = 'q3_multi_entry_join_ms';
let curPct = 'p95';
const qBtns = document.getElementById('olapQueryBtns');
DATA.olapQueries.forEach(q => {{
  const b = document.createElement('button');
  b.className = 'toggle' + (q.key === curQuery ? ' active' : '');
  b.textContent = q.label;
  b.onclick = () => {{
    curQuery = q.key;
    document.getElementById('olapQueryTitle').textContent = q.label;
    Array.from(qBtns.children).forEach(el => el.classList.toggle('active', el === b));
    updateOlap();
  }};
  qBtns.appendChild(b);
}});

const olapChart = new Chart(document.getElementById('olapScaling'), {{
  type: 'line',
  data: {{ labels: xLabels, datasets: lineDatasets(DATA.olap[curQuery], curPct) }},
  options: {{
    responsive: true,
    maintainAspectRatio: false,
    plugins: {{ legend: {{ position: 'bottom' }} }},
    scales: {{ y: {{ type: 'logarithmic', title: {{ display: true, text: 'latency (lower is better)' }}, ticks: {{ callback: logTick, autoSkip: false }} }} }}
  }}
}});

function updateOlap() {{
  olapChart.data.datasets = lineDatasets(DATA.olap[curQuery], curPct);
  olapChart.update();
}}
function setOlapPct(p) {{
  curPct = p;
  document.getElementById('olapPctTitle').textContent = p;
  ['p50', 'p95', 'p99'].forEach(k => document.getElementById('olap' + k.toUpperCase()).classList.toggle('active', k === p));
  updateOlap();
}}
function setOlapScale(t) {{
  olapChart.options.scales.y.type = t;
  olapChart.options.scales.y.ticks = t === 'logarithmic' ? {{ callback: logTick, autoSkip: false }} : {{ callback: v => v + ' ms' }};
  olapChart.update();
  document.getElementById('olapLog').classList.toggle('active', t === 'logarithmic');
  document.getElementById('olapLin').classList.toggle('active', t === 'linear');
}}

// Storage scaling chart
const dbKeys = Object.keys(DATA.storage[DATA.scales[0]] || {{}});
const dbColors = {{
  'sql-db (openEHR on SQL)': '#2563eb',
  'ehrbase-db (EHRbase)': '#d97706',
  'ferroehr-db (FerroEHR)': '#dc2626',
}};
new Chart(document.getElementById('storageScaling'), {{
  type: 'line',
  data: {{
    labels: xLabels,
    datasets: dbKeys.map(k => ({{
      label: k,
      data: DATA.scales.map(s => DATA.storage[s]?.[k] ?? null),
      borderColor: dbColors[k] || '#64748b',
      backgroundColor: dbColors[k] || '#64748b',
      tension: 0.2,
      borderWidth: 2.5,
      pointRadius: 4,
    }}))
  }},
  options: {{ responsive: true, maintainAspectRatio: false, plugins: {{ legend: {{ position: 'bottom' }} }}, scales: {{ y: {{ beginAtZero: true, title: {{ display: true, text: 'Total DB Size (MB)' }} }} }} }}
}});

// k6 links for xlarge
const xLinks = DATA.k6Links.xlarge || [];
document.getElementById('k6Links').innerHTML = xLinks.map(f =>
  `<a href="xlarge/${{f}}" target="_blank">${{f.replace('k6_', '').replace('.html', '')}}</a>`
).join('') || '<span>No k6 dashboards exported.</span>';
</script>
</body>
</html>
"""


def main() -> None:
    data = collect_data()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    html_out = OUT_DIR / "index.html"
    html_out.write_text(build_html(data), encoding="utf-8")
    print(f"Wrote {html_out} (scales: {', '.join(data['scales'])})")


if __name__ == "__main__":
    main()
