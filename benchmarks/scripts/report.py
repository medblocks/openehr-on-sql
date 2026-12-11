#!/usr/bin/env python3
"""Aggregate k6 JSON summaries + storage report into:
  - benchmarks/results/REPORT.md   (Markdown tables)
  - benchmarks/results/report.html (Interactive visual dashboard with diagrams & charts)
"""

from __future__ import annotations

import json
import os
import platform
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
RESULTS_DIR = Path(os.environ.get("BENCH_RESULTS_DIR", str(HERE.parent / "results")))

TARGETS = ["ehrbase", "ferroehr", "api-rust", "api-go", "api-node", "api-python", "api-java", "api-dotnet"]
TARGET_LABELS = {
    "ehrbase": "EHRbase (Java CDR)",
    "ferroehr": "FerroEHR (Rust CDR)",
    "api-rust": "Rust (Axum + sqlx)",
    "api-go": "Go (net/http + pgx)",
    "api-node": "Node (Fastify + pg)",
    "api-python": "Python (FastAPI + asyncpg)",
    "api-java": "Java (Spring Boot + JDBC)",
    "api-dotnet": ".NET 8 (ASP.NET Core + Dapper)",
}
TARGET_COLORS = {
    "ehrbase": "#d97706",
    "ferroehr": "#dc2626",
    "api-rust": "#2563eb",
    "api-go": "#0891b2",
    "api-node": "#16a34a",
    "api-python": "#7c3aed",
    "api-java": "#db2777",
    "api-dotnet": "#4f46e5",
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


def true_measure_rate(cnt: dict[str, Any], measure_secs: float) -> float | None:
    """Compute true req/s during the measurement window (k6 Counter.rate divides by warmup + measure)."""
    if cnt.get("count") is not None and measure_secs > 0:
        return float(cnt["count"]) / measure_secs
    return cnt.get("rate")


def fmt_ms(v: Any) -> str:
    return f"{float(v):.2f}" if v is not None else "—"


def fmt_rate(v: Any) -> str:
    return f"{float(v):.1f}" if v is not None else "—"


def fmt_pct(v: Any) -> str:
    return f"{float(v) * 100:.2f}%" if v is not None else "—"


def build_html(data: dict[str, Any]) -> str:
    payload = json.dumps(data)
    meta = data.get("meta") or {}
    dataset_line = (
        f"scale={meta.get('scale', '?')} &middot; "
        f"{meta.get('patients', '?')} patients &times; {meta.get('visits_per_patient', '?')} visits = "
        f"{meta.get('compositions', '?')} compositions (seed {meta.get('seed', 42)})"
        if meta
        else "Dataset metadata not found"
    )
    app_cpus = os.environ.get("APP_CPUS", "4.0")
    app_mem = os.environ.get("APP_MEM", "16g")
    db_cpus = os.environ.get("DB_CPUS", "4.0")
    db_mem = os.environ.get("DB_MEM", "16g")
    limits_line = f"App: {app_cpus} CPU / {app_mem} &middot; DB: {db_cpus} CPU / {db_mem}"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>openEHR on SQL vs CDR Benchmark Report</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js"></script>
<style>
  :root {{
    --bg: #f8fafc;
    --card: #ffffff;
    --text: #0f172a;
    --muted: #475569;
    --border: #e2e8f0;
    --accent: #2563eb;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.5;
  }}
  .wrap {{ max-width: 1180px; margin: 0 auto; padding: 32px 24px 64px; }}
  header {{ margin-bottom: 28px; }}
  h1 {{ margin: 0 0 8px; font-size: 28px; letter-spacing: -0.02em; }}
  .subtitle {{ color: var(--muted); font-size: 14px; margin: 0; }}
  .kpis {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 14px;
    margin: 22px 0 28px;
  }}
  .kpi {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 16px 18px;
  }}
  .kpi .label {{ font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }}
  .kpi .val {{ font-size: 26px; font-weight: 700; margin: 4px 0 2px; color: var(--accent); }}
  .kpi .note {{ font-size: 12px; color: var(--muted); }}
  .card {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 20px 22px;
    margin-bottom: 22px;
  }}
  .card h2 {{ margin: 0 0 6px; font-size: 18px; }}
  .card p.desc {{ margin: 0 0 16px; color: var(--muted); font-size: 13.5px; }}
  .grid-2 {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(480px, 1fr));
    gap: 20px;
  }}
  .chart-box {{ position: relative; height: 320px; }}
  .chart-box.tall {{ height: 360px; }}
  .controls {{ display: flex; gap: 8px; margin-bottom: 12px; align-items: center; }}
  button.toggle {{
    border: 1px solid var(--border);
    background: #f1f5f9;
    color: var(--text);
    border-radius: 6px;
    padding: 5px 11px;
    font-size: 12px;
    cursor: pointer;
  }}
  button.toggle.active {{ background: var(--accent); color: #fff; border-color: var(--accent); }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; margin-top: 12px; }}
  th, td {{ padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: right; }}
  th:first-child, td:first-child {{ text-align: left; }}
  th {{ background: #f8fafc; font-weight: 600; color: var(--muted); font-size: 12px; }}
  .badge {{
    display: inline-block; padding: 2px 7px; border-radius: 999px; font-size: 11px; font-weight: 600;
  }}
  .badge-cdr {{ background: #fef3c7; color: #92400e; }}
  .badge-sql {{ background: #dbeafe; color: #1e40af; }}
  .arch-svg {{ width: 100%; height: auto; display: block; }}
  footer {{ color: var(--muted); font-size: 12px; margin-top: 24px; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>openEHR on SQL vs CDR — Benchmark Report</h1>
    <p class="subtitle">
      <strong>Host:</strong> {data['host']} &nbsp;|&nbsp;
      <strong>Dataset:</strong> {dataset_line} &nbsp;|&nbsp;
      <strong>Limits:</strong> {limits_line}
    </p>
  </header>

  <div class="kpis" id="kpis"></div>

  <div class="card">
    <h2>Benchmark Architecture &amp; Fairness Setup</h2>
    <p class="desc">
      Both paths receive clinically identical Growth Chart compositions (4 observations, 8 relational tables) and run under identical Docker CPU/RAM budgets. PostgreSQL enforces all ODCS primary keys, foreign keys, uniqueness rules, partial unique indexes, value-set CHECKs, and per-unit range CHECKs on every write.
    </p>
    <svg class="arch-svg" viewBox="0 0 1060 270" xmlns="http://www.w3.org/2000/svg" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif">
      <!-- k6 box -->
      <rect x="16" y="88" width="140" height="94" rx="10" fill="#0f172a" />
      <text x="86" y="124" text-anchor="middle" fill="#fff" font-size="15" font-weight="700">k6 Load Driver</text>
      <text x="86" y="144" text-anchor="middle" fill="#94a3b8" font-size="11">Warmup → Measure</text>
      <text x="86" y="160" text-anchor="middle" fill="#94a3b8" font-size="11">OLTP + OLAP (Q1–Q5)</text>

      <!-- Top path: CDRs -->
      <rect x="220" y="14" width="820" height="110" rx="12" fill="#fffbeb" stroke="#f59e0b" stroke-width="1.5" />
      <text x="238" y="36" fill="#92400e" font-size="12" font-weight="700">OPENEHR CDR PATH (REST + AQL)</text>

      <rect x="240" y="48" width="220" height="62" rx="8" fill="#fff" stroke="#f59e0b" />
      <text x="350" y="73" text-anchor="middle" fill="#0f172a" font-size="13" font-weight="600">EHRbase (Java) / FerroEHR (Rust)</text>
      <text x="350" y="92" text-anchor="middle" fill="#64748b" font-size="11">{app_cpus} CPU · {app_mem} RAM · OPT + RM validation</text>

      <rect x="520" y="48" width="220" height="62" rx="8" fill="#fff" stroke="#f59e0b" />
      <text x="630" y="73" text-anchor="middle" fill="#0f172a" font-size="13" font-weight="600">AQL → SQL Engine</text>
      <text x="630" y="92" text-anchor="middle" fill="#64748b" font-size="11">Generic RM paths &amp; JSONB/EAV</text>

      <rect x="800" y="48" width="220" height="62" rx="8" fill="#fff" stroke="#f59e0b" />
      <text x="910" y="73" text-anchor="middle" fill="#0f172a" font-size="13" font-weight="600">PostgreSQL (CDR DB)</text>
      <text x="910" y="92" text-anchor="middle" fill="#64748b" font-size="11">{db_cpus} CPU · {db_mem} RAM · RM tables</text>

      <!-- Bottom path: openEHR on SQL -->
      <rect x="220" y="144" width="820" height="110" rx="12" fill="#eff6ff" stroke="#3b82f6" stroke-width="1.5" />
      <text x="238" y="166" fill="#1e40af" font-size="12" font-weight="700">OPENEHR ON SQL PATH (DIRECT RELATIONAL CONTRACT)</text>

      <rect x="240" y="178" width="220" height="62" rx="8" fill="#fff" stroke="#3b82f6" />
      <text x="350" y="202" text-anchor="middle" fill="#0f172a" font-size="13" font-weight="600">Thin API (Rust / Go / Node / Py)</text>
      <text x="350" y="221" text-anchor="middle" fill="#64748b" font-size="11">{app_cpus} CPU · {app_mem} RAM · pool=32</text>

      <rect x="520" y="178" width="220" height="62" rx="8" fill="#fff" stroke="#3b82f6" />
      <text x="630" y="202" text-anchor="middle" fill="#0f172a" font-size="13" font-weight="600">Direct SQL Transactions</text>
      <text x="630" y="221" text-anchor="middle" fill="#64748b" font-size="11">BEGIN…COMMIT · 8 flat tables</text>

      <rect x="800" y="178" width="220" height="62" rx="8" fill="#fff" stroke="#3b82f6" />
      <text x="910" y="202" text-anchor="middle" fill="#0f172a" font-size="13" font-weight="600">PostgreSQL 16.2 (Contract DB)</text>
      <text x="910" y="221" text-anchor="middle" fill="#64748b" font-size="11">{db_cpus} CPU · {db_mem} RAM · FKs+CHECKs+Idx</text>

      <!-- Arrows -->
      <defs>
        <marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path d="M 0 1 L 10 5 L 0 9 z" fill="#475569" />
        </marker>
      </defs>
      <line x1="156" y1="120" x2="236" y2="82" stroke="#475569" stroke-width="1.8" marker-end="url(#arr)" />
      <line x1="156" y1="150" x2="236" y2="206" stroke="#475569" stroke-width="1.8" marker-end="url(#arr)" />
      <line x1="460" y1="79" x2="516" y2="79" stroke="#475569" stroke-width="1.8" marker-end="url(#arr)" />
      <line x1="740" y1="79" x2="796" y2="79" stroke="#475569" stroke-width="1.8" marker-end="url(#arr)" />
      <line x1="460" y1="209" x2="516" y2="209" stroke="#475569" stroke-width="1.8" marker-end="url(#arr)" />
      <line x1="740" y1="209" x2="796" y2="209" stroke="#475569" stroke-width="1.8" marker-end="url(#arr)" />
    </svg>
  </div>

  <div class="grid-2">
    <div class="card">
      <h2>OLTP Throughput (req/s — higher is better)</h2>
      <p class="desc">Sustained requests/sec at 20 VUs after warm-up across Writes, Single-Patient Chart Reads, and 80/20 Mixed.</p>
      <div class="chart-box"><canvas id="oltpThroughputChart"></canvas></div>
    </div>

    <div class="card">
      <h2>OLTP Latency (<span id="oltpPctTitle">p95</span> ms — lower is better)</h2>
      <p class="desc">Switch between p50, p95, and p99 tail latency, and toggle logarithmic vs linear scale.</p>
      <div class="controls">
        <button class="toggle" id="oltpP50Btn" onclick="setOltpPct('p50')">p50</button>
        <button class="toggle active" id="oltpP95Btn" onclick="setOltpPct('p95')">p95</button>
        <button class="toggle" id="oltpP99Btn" onclick="setOltpPct('p99')">p99</button>
        <span style="width:12px"></span>
        <button class="toggle active" id="oltpLogBtn" onclick="setOltpScale('logarithmic')">Log</button>
        <button class="toggle" id="oltpLinBtn" onclick="setOltpScale('linear')">Linear</button>
      </div>
      <div class="chart-box"><canvas id="oltpLatencyChart"></canvas></div>
    </div>
  </div>

  <div class="card">
    <h2>OLAP / Longitudinal Queries Q1–Q5 (<span id="olapPctTitle">p95</span> ms — lower is better)</h2>
    <p class="desc">Paired SQL vs AQL queries verified for identical row counts and aggregates before timing.</p>
    <div class="controls">
      <button class="toggle" id="olapP50Btn" onclick="setOlapPct('p50')">p50</button>
      <button class="toggle active" id="olapP95Btn" onclick="setOlapPct('p95')">p95</button>
      <button class="toggle" id="olapP99Btn" onclick="setOlapPct('p99')">p99</button>
      <span style="width:12px"></span>
      <button class="toggle active" id="olapLogBtn" onclick="setOlapScale('logarithmic')">Log</button>
      <button class="toggle" id="olapLinBtn" onclick="setOlapScale('linear')">Linear</button>
    </div>
    <div class="chart-box tall"><canvas id="olapChart"></canvas></div>
  </div>

  <div class="grid-2">
    <div class="card">
      <h2>PostgreSQL Disk Footprint (MB — lower is better)</h2>
      <p class="desc">User table + index bytes on disk for the exact same 500 seeded Growth Chart compositions.</p>
      <div class="chart-box"><canvas id="storageChart"></canvas></div>
    </div>

    <div class="card">
      <h2>Raw OLTP &amp; Storage Tables</h2>
      <p class="desc">Full p50 / p95 / throughput numbers from k6 JSON summaries.</p>
      <div id="rawTables"></div>
    </div>
  </div>

  <footer>
    Generated by <code>benchmarks/scripts/report.py</code> from k6 <code>--summary-export</code> JSON files.
    Note: CDRs dynamically validate arbitrary templates and maintain full RM versioning/audit; thin SQL APIs trade that generality for relational performance.
  </footer>
</div>

<script>
const DATA = {payload};

const labels = DATA.targets.map(t => DATA.targetLabels[t] || t);
const colors = DATA.targets.map(t => DATA.targetColors[t] || '#64748b');

// Populate KPI cards
(function renderKpis() {{
  const bestReadSql = Math.max(...DATA.targets.filter(t => t.startsWith('api-')).map(t => DATA.oltp.oltp_read[t]?.rate || 0));
  const bestReadCdr = Math.max(...DATA.targets.filter(t => !t.startsWith('api-')).map(t => DATA.oltp.oltp_read[t]?.rate || 0));
  const bestWriteSql = Math.max(...DATA.targets.filter(t => t.startsWith('api-')).map(t => DATA.oltp.oltp_write[t]?.rate || 0));
  const bestWriteCdr = Math.max(...DATA.targets.filter(t => !t.startsWith('api-')).map(t => DATA.oltp.oltp_write[t]?.rate || 0));
  const bestMixedSql = Math.max(...DATA.targets.filter(t => t.startsWith('api-')).map(t => DATA.oltp.oltp_mixed[t]?.rate || 0));
  const bestMixedCdr = Math.max(...DATA.targets.filter(t => !t.startsWith('api-')).map(t => DATA.oltp.oltp_mixed[t]?.rate || 0));

  const sqlBytes = DATA.storage['sql-db (openEHR on SQL)']?.user_total_bytes || 1;
  const ehrBytes = DATA.storage['ehrbase-db (EHRbase)']?.user_total_bytes || 0;
  const ferroBytes = DATA.storage['ferroehr-db (FerroEHR)']?.user_total_bytes || 0;
  const storageRatio = ((ehrBytes + ferroBytes) / 2 / sqlBytes).toFixed(1);

  const items = [
    {{ label: 'Chart Reads Speedup', val: (bestReadSql / Math.max(bestReadCdr, 1)).toFixed(1) + 'x', note: `${{bestReadSql.toFixed(0)}} vs ${{bestReadCdr.toFixed(0)}} req/s (best SQL vs best CDR)` }},
    {{ label: 'Composition Writes Speedup', val: (bestWriteSql / Math.max(bestWriteCdr, 1)).toFixed(1) + 'x', note: `${{bestWriteSql.toFixed(0)}} vs ${{bestWriteCdr.toFixed(0)}} req/s (full PG constraints)` }},
    {{ label: 'Mixed 80/20 Speedup', val: (bestMixedSql / Math.max(bestMixedCdr, 1)).toFixed(1) + 'x', note: `${{bestMixedSql.toFixed(0)}} vs ${{bestMixedCdr.toFixed(0)}} req/s` }},
    {{ label: 'Smaller Table+Index Footprint', val: storageRatio + 'x', note: 'User tables + indexes vs avg CDR DB' }},
  ];
  document.getElementById('kpis').innerHTML = items.map(k =>
    `<div class="kpi"><div class="label">${{k.label}}</div><div class="val">${{k.val}}</div><div class="note">${{k.note}}</div></div>`
  ).join('');
}})();

// 1. OLTP Throughput chart
new Chart(document.getElementById('oltpThroughputChart'), {{
  type: 'bar',
  data: {{
    labels,
    datasets: [
      {{ label: 'Writes (req/s)', data: DATA.targets.map(t => DATA.oltp.oltp_write[t]?.rate || 0), backgroundColor: '#2563eb' }},
      {{ label: 'Chart Reads (req/s)', data: DATA.targets.map(t => DATA.oltp.oltp_read[t]?.rate || 0), backgroundColor: '#16a34a' }},
      {{ label: 'Mixed 80/20 (req/s)', data: DATA.targets.map(t => DATA.oltp.oltp_mixed[t]?.rate || 0), backgroundColor: '#7c3aed' }},
    ]
  }},
  options: {{
    responsive: true,
    maintainAspectRatio: false,
    plugins: {{ legend: {{ position: 'bottom' }} }},
    scales: {{ y: {{ beginAtZero: true, title: {{ display: true, text: 'req/s' }} }} }}
  }}
}});

function logTickCallback(v) {{
  const log = Math.log10(v);
  if (Math.abs(log - Math.round(log)) < 1e-6) {{
    return v >= 1000 ? (v / 1000) + 's' : v + ' ms';
  }}
  return '';
}}

// 2. OLTP Latency chart (default p95, switchable to p50/p95/p99)
let oltpPct = 'p95';
function oltpLatencyDatasets(pct) {{
  return [
    {{ label: `Writes ${{pct}} (ms)`, data: DATA.targets.map(t => DATA.oltp.oltp_write[t]?.[pct] || null), backgroundColor: '#2563eb' }},
    {{ label: `Chart Reads ${{pct}} (ms)`, data: DATA.targets.map(t => DATA.oltp.oltp_read[t]?.[pct] || null), backgroundColor: '#16a34a' }},
    {{ label: `Mixed 80/20 ${{pct}} (ms)`, data: DATA.targets.map(t => DATA.oltp.oltp_mixed[t]?.[pct] || null), backgroundColor: '#7c3aed' }},
  ];
}}
const oltpLatencyChart = new Chart(document.getElementById('oltpLatencyChart'), {{
  type: 'bar',
  data: {{ labels, datasets: oltpLatencyDatasets(oltpPct) }},
  options: {{
    responsive: true,
    maintainAspectRatio: false,
    plugins: {{ legend: {{ position: 'bottom' }} }},
    scales: {{
      y: {{
        type: 'logarithmic',
        title: {{ display: true, text: 'latency (lower is better)' }},
        ticks: {{ callback: logTickCallback, autoSkip: false }}
      }}
    }}
  }}
}});

function setOltpPct(pct) {{
  oltpPct = pct;
  oltpLatencyChart.data.datasets = oltpLatencyDatasets(pct);
  oltpLatencyChart.update();
  document.getElementById('oltpPctTitle').textContent = pct;
  ['p50', 'p95', 'p99'].forEach(p => {{
    document.getElementById('oltp' + p.toUpperCase() + 'Btn').classList.toggle('active', p === pct);
  }});
}}

function setOltpScale(type) {{
  oltpLatencyChart.options.scales.y.type = type;
  oltpLatencyChart.options.scales.y.ticks = type === 'logarithmic'
    ? {{ callback: logTickCallback, autoSkip: false }}
    : {{ callback: v => v + ' ms' }};
  oltpLatencyChart.update();
  document.getElementById('oltpLogBtn').classList.toggle('active', type === 'logarithmic');
  document.getElementById('oltpLinBtn').classList.toggle('active', type === 'linear');
}}

// 3. OLAP chart (default p95, switchable to p50/p95/p99)
const olapLabels = DATA.olapQueries.map(q => q.label);
let olapPct = 'p95';
function olapDatasets(pct) {{
  return DATA.targets.map((t, i) => ({{
    label: labels[i],
    data: DATA.olapQueries.map(q => DATA.olap[t]?.[q.key]?.[pct] || null),
    backgroundColor: colors[i],
  }}));
}}
const olapChart = new Chart(document.getElementById('olapChart'), {{
  type: 'bar',
  data: {{ labels: olapLabels, datasets: olapDatasets(olapPct) }},
  options: {{
    responsive: true,
    maintainAspectRatio: false,
    plugins: {{ legend: {{ position: 'bottom' }} }},
    scales: {{
      y: {{
        type: 'logarithmic',
        title: {{ display: true, text: 'latency (lower is better)' }},
        ticks: {{ callback: logTickCallback, autoSkip: false }}
      }}
    }}
  }}
}});

function setOlapPct(pct) {{
  olapPct = pct;
  olapChart.data.datasets = olapDatasets(pct);
  olapChart.update();
  document.getElementById('olapPctTitle').textContent = pct;
  ['p50', 'p95', 'p99'].forEach(p => {{
    document.getElementById('olap' + p.toUpperCase() + 'Btn').classList.toggle('active', p === pct);
  }});
}}

function setOlapScale(type) {{
  olapChart.options.scales.y.type = type;
  olapChart.options.scales.y.ticks = type === 'logarithmic'
    ? {{ callback: logTickCallback, autoSkip: false }}
    : {{ callback: v => v + ' ms' }};
  olapChart.update();
  document.getElementById('olapLogBtn').classList.toggle('active', type === 'logarithmic');
  document.getElementById('olapLinBtn').classList.toggle('active', type === 'linear');
}}

// 4. Storage stacked bar chart
const dbLabels = Object.keys(DATA.storage);
new Chart(document.getElementById('storageChart'), {{
  type: 'bar',
  data: {{
    labels: dbLabels,
    datasets: [
      {{ label: 'User Tables (MB)', data: dbLabels.map(k => +(DATA.storage[k].user_tables_bytes / 1048576).toFixed(2)), backgroundColor: '#2563eb' }},
      {{ label: 'User Indexes (MB)', data: dbLabels.map(k => +(DATA.storage[k].user_indexes_bytes / 1048576).toFixed(2)), backgroundColor: '#93c5fd' }},
    ]
  }},
  options: {{
    responsive: true,
    maintainAspectRatio: false,
    plugins: {{ legend: {{ position: 'bottom' }} }},
    scales: {{
      x: {{ stacked: true }},
      y: {{ stacked: true, beginAtZero: true, title: {{ display: true, text: 'MB' }} }}
    }}
  }}
}});

// 5. Compact raw table
(function renderRawTables() {{
  const fmtTriple = o => o.p50 != null
    ? `${{o.rate ? o.rate.toFixed(0) + ' rps' : ''}}<br><span style="color:#64748b;font-size:11px">${{o.p50.toFixed(1)}} / ${{o.p95 ? o.p95.toFixed(1) : '—'}} / ${{o.p99 ? o.p99.toFixed(1) : '—'}} ms</span>`
    : '—';
  const rows = DATA.targets.map(t => {{
    const w = DATA.oltp.oltp_write[t] || {{}};
    const r = DATA.oltp.oltp_read[t] || {{}};
    const m = DATA.oltp.oltp_mixed[t] || {{}};
    const cls = t.startsWith('api-') ? 'badge-sql' : 'badge-cdr';
    const kind = t.startsWith('api-') ? 'SQL' : 'CDR';
    return `<tr>
      <td><span class="badge ${{cls}}">${{kind}}</span> ${{DATA.targetLabels[t]}}</td>
      <td>${{fmtTriple(w)}}</td>
      <td>${{fmtTriple(r)}}</td>
      <td>${{fmtTriple(m)}}</td>
    </tr>`;
  }}).join('');
  document.getElementById('rawTables').innerHTML = `
    <table>
      <thead><tr><th>Target</th><th>Writes<br><span style="font-weight:400">rps · p50/p95/p99</span></th><th>Reads<br><span style="font-weight:400">rps · p50/p95/p99</span></th><th>Mixed<br><span style="font-weight:400">rps · p50/p95/p99</span></th></tr></thead>
      <tbody>${{rows}}</tbody>
    </table>`;
}})();
</script>
</body>
</html>
"""


def main() -> None:
    lines: list[str] = ["# openEHR on SQL vs CDR Benchmark Report", ""]

    host = f"{platform.platform()} ({platform.machine()})"
    meta = load_json(RESULTS_DIR / "dataset_meta.json")
    lines.append("## Environment & Dataset")
    lines.append("")
    lines.append(f"- **Host:** `{host}`")
    if meta:
        lines.append(
            f"- **Dataset:** scale=`{meta['scale']}`, `{meta['patients']}` patients × "
            f"`{meta['visits_per_patient']}` visits = `{meta['compositions']}` compositions (seed `{meta['seed']}`)"
        )
    lines.append("")

    oltp_specs = [
        ("oltp_write", "OLTP Writes (`POST /ehr/{id}/composition`)", "bench_write_ms", "bench_write_total", "bench_write_ok"),
        ("oltp_read", "OLTP Single-Patient Chart Reads", "bench_read_ms", "bench_read_total", "bench_read_ok"),
        ("oltp_mixed", "OLTP Mixed (80% Read / 20% Write)", "bench_mixed_ms", "bench_mixed_total", "bench_mixed_ok"),
    ]

    html_data: dict[str, Any] = {
        "host": host,
        "meta": meta,
        "targets": TARGETS,
        "targetLabels": TARGET_LABELS,
        "targetColors": TARGET_COLORS,
        "oltp": {"oltp_write": {}, "oltp_read": {}, "oltp_mixed": {}},
        "olapQueries": [{"key": k, "label": lbl} for k, lbl in OLAP_QUERIES],
        "olap": {},
        "storage": {},
    }

    measure_secs = parse_duration_secs(os.environ.get("BENCH_DURATION", "30s"))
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
            rate = true_measure_rate(cnt, measure_secs)
            html_data["oltp"][prefix][t] = {
                "rate": rate,
                "p50": lat.get("med"),
                "p95": lat.get("p(95)"),
                "p99": p99,
                "ok": ok_rate,
            }
            rows.append(
                f"| `{t}` | {fmt_rate(rate)} | {fmt_ms(lat.get('med'))} | "
                f"{fmt_ms(lat.get('p(95)'))} | {fmt_ms(p99)} | {fmt_pct(ok_rate)} |"
            )
        if rows:
            lines.append(f"## {title}")
            lines.append("")
            lines.append("| Target | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 / max (ms) | Success |")
            lines.append("|---|---:|---:|---:|---:|---:|")
            lines.extend(rows)
            lines.append("")

    olap_rows = []
    for t in TARGETS:
        s = load_json(RESULTS_DIR / f"olap_queries_{t}.summary.json")
        if not s:
            continue
        html_data["olap"][t] = {}
        cells = []
        checks = s.get("root_group", {}).get("checks", {})
        for m_name, _ in OLAP_QUERIES:
            qid = m_name.removesuffix("_ms")
            v = metric_vals(s, m_name)
            p99 = v.get("p(99)", v.get("max"))
            chk = checks.get(f"{qid} status 200", {})
            failed = chk.get("fails", 0) > 0 and chk.get("passes", 0) == 0
            html_data["olap"][t][m_name] = {
                "p50": v.get("med"),
                "p95": v.get("p(95)"),
                "p99": p99,
                "timeout": failed,
            }
            if failed:
                cells.append(f"TIMEOUT ({fmt_ms(v.get('med'))} ms)")
            else:
                cells.append(f"{fmt_ms(v.get('med'))} / {fmt_ms(v.get('p(95)'))} / {fmt_ms(p99)}")
        olap_rows.append(f"| `{t}` | " + " | ".join(cells) + " |")

    if olap_rows:
        lines.append("## OLAP / Longitudinal Queries (p50 / p95 / p99 ms)")
        lines.append("")
        header = "| Target | " + " | ".join(lbl for _, lbl in OLAP_QUERIES) + " |"
        sep = "|---|" + "|".join("---:" for _ in OLAP_QUERIES) + "|"
        lines.append(header)
        lines.append(sep)
        lines.extend(olap_rows)
        lines.append("")

    storage = load_json(RESULTS_DIR / "storage.json")
    if storage:
        html_data["storage"] = storage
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

    md_out = RESULTS_DIR / "REPORT.md"
    md_out.write_text("\n".join(lines), encoding="utf-8")

    html_out = RESULTS_DIR / "report.html"
    html_out.write_text(build_html(html_data), encoding="utf-8")

    print(f"Wrote {md_out}")
    print(f"Wrote {html_out}")


if __name__ == "__main__":
    main()
