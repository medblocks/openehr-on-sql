#!/usr/bin/env python3
"""Generate a unified multi-scale scaling comparison dashboard across small, medium, large, and xlarge.

Uses intuitive, non-log visualizations:
  - Speedup multiplier KPI cards
  - UX-threshold color-coded latency heatmap (Target x Workload/Query)
  - Two-panel linear split (All 6 targets linear + Zoomed 4 SQL APIs linear)
  - Linear throughput & disk footprint scaling curves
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
                rate = (
                    (float(cnt["count"]) / measure_secs)
                    if (cnt.get("count") is not None and measure_secs > 0)
                    else cnt.get("rate")
                )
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

        out["k6Links"][sc] = sorted(p.name for p in d.glob("k6_*.html"))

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
<script src="https://cdn.jsdelivr.net/npm/hammerjs@2.0.8/hammer.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/chartjs-plugin-zoom@2.2.0/dist/chartjs-plugin-zoom.min.js"></script>
<style>
  :root {{ --bg:#f8fafc; --card:#fff; --text:#0f172a; --muted:#475569; --border:#e2e8f0; --accent:#2563eb; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; background:var(--bg); color:var(--text); line-height:1.5; }}
  .wrap {{ max-width:1240px; margin:0 auto; padding:32px 24px 64px; }}
  h1 {{ margin:0 0 8px; font-size:28px; letter-spacing:-0.02em; }}
  .sub {{ color:var(--muted); font-size:14px; margin:0 0 22px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:14px; margin-bottom:22px; }}
  .kpi {{ background:var(--card); border:1px solid var(--border); border-radius:10px; padding:16px 18px; }}
  .kpi .lbl {{ font-size:11px; color:var(--muted); text-transform:uppercase; letter-spacing:.05em; font-weight:600; }}
  .kpi .val {{ font-size:28px; font-weight:800; color:var(--accent); margin:4px 0 2px; }}
  .kpi .note {{ font-size:12px; color:var(--muted); }}
  .scale-links {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:12px; margin-bottom:24px; }}
  a.scale-link {{ display:block; background:var(--card); border:1px solid var(--border); border-radius:10px; padding:12px 16px; text-decoration:none; color:var(--text); transition:border-color .15s; }}
  a.scale-link:hover {{ border-color:var(--accent); }}
  a.scale-link span {{ font-size:13px; color:var(--muted); }}
  .card {{ background:var(--card); border:1px solid var(--border); border-radius:12px; padding:20px 22px; margin-bottom:22px; }}
  .card h2 {{ margin:0 0 6px; font-size:18px; }}
  .card p.desc {{ margin:0 0 14px; color:var(--muted); font-size:13.5px; }}
  .grid-2 {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(500px,1fr)); gap:20px; }}
  .chart-box {{ position:relative; height:320px; }}
  .controls {{ display:flex; gap:8px; flex-wrap:wrap; margin-bottom:12px; align-items:center; }}
  button.toggle {{ border:1px solid var(--border); background:#f1f5f9; color:var(--text); border-radius:6px; padding:5px 11px; font-size:12px; cursor:pointer; }}
  button.toggle.active {{ background:var(--accent); color:#fff; border-color:var(--accent); }}
  /* Heatmap styles */
  table.heatmap {{ width:100%; border-collapse:separate; border-spacing:4px; font-size:13px; }}
  table.heatmap th {{ font-size:12px; font-weight:600; color:var(--muted); padding:6px 8px; text-align:center; }}
  table.heatmap th:first-child {{ text-align:left; }}
  table.heatmap td {{ padding:10px 8px; text-align:center; border-radius:6px; font-weight:600; font-variant-numeric:tabular-nums; }}
  table.heatmap td.row-lbl {{ text-align:left; background:#f8fafc; font-weight:600; color:var(--text); white-space:nowrap; }}
  .hm-instant {{ background:#dcfce7; color:#166534; }}
  .hm-lag     {{ background:#fef9c3; color:#854d0e; }}
  .hm-slow    {{ background:#ffedd5; color:#9a3412; }}
  .hm-bad     {{ background:#fee2e2; color:#991b1b; }}
  .hm-legend {{ display:flex; gap:14px; flex-wrap:wrap; font-size:12px; margin-bottom:12px; color:var(--muted); }}
  .hm-dot {{ display:inline-block; width:12px; height:12px; border-radius:3px; vertical-align:-2px; margin-right:5px; }}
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

  <div class="kpis" id="kpis"></div>
  <div class="scale-links">{scale_cards}</div>

  <!-- 1. UX-Threshold Latency Heatmap (no log scale needed!) -->
  <div class="card">
    <h2>Human UX Latency Heatmap (<span id="hmScaleLbl">XLARGE · 250k</span> · <span id="hmPctLbl">p95</span>)</h2>
    <p class="desc">Exact latency colored by human perception thresholds — no log axis distortion. Switch scales to watch CDR cells turn orange/red while SQL stays green.</p>
    <div class="controls" id="hmScaleBtns"></div>
    <div class="controls">
      <button class="toggle" id="hmP50" onclick="setHmPct('p50')">p50</button>
      <button class="toggle active" id="hmP95" onclick="setHmPct('p95')">p95</button>
      <button class="toggle" id="hmP99" onclick="setHmPct('p99')">p99</button>
    </div>
    <div class="hm-legend">
      <span><span class="hm-dot hm-instant"></span>&lt; 100 ms (Instant)</span>
      <span><span class="hm-dot hm-lag"></span>100 ms – 1 s (Noticeable pause)</span>
      <span><span class="hm-dot hm-slow"></span>1 s – 10 s (Spinner / slow)</span>
      <span><span class="hm-dot hm-bad"></span>&gt; 10 s or TIMEOUT (Unusable interactively)</span>
    </div>
    <div id="heatmapContainer"></div>
  </div>

  <!-- 2. Interactive Zoomable Linear Chart for OLAP Queries -->
  <div class="card">
    <h2>OLAP / Longitudinal Queries — Interactive Zoomable Chart (<span id="splitQueryTitle">Q3 Multi-Entry Join</span> · <span id="splitPctTitle">p95</span>)</h2>
    <p class="desc">100% linear scale. <strong>Scroll / pinch</strong> to zoom, <strong>click-and-drag</strong> to pan, <strong>Shift + drag</strong> to box-zoom, <strong>double-click</strong> to reset, or toggle <strong>SQL APIs Only</strong>.</p>
    <div class="controls" id="splitQueryBtns"></div>
    <div class="controls">
      <button class="toggle" id="spP50" onclick="setSplitPct('p50')">p50</button>
      <button class="toggle active" id="spP95" onclick="setSplitPct('p95')">p95</button>
      <button class="toggle" id="spP99" onclick="setSplitPct('p99')">p99</button>
      <span style="width:12px"></span>
      <button class="toggle active" id="spAll" onclick="setSplitScope('all')">All 6 Targets</button>
      <button class="toggle" id="spSql" onclick="setSplitScope('sql')">SQL APIs Only</button>
      <span style="width:12px"></span>
      <button class="toggle" onclick="olapChart.resetZoom()">Reset Zoom</button>
    </div>
    <div class="chart-box" style="height:390px"><canvas id="olapZoomChart"></canvas></div>
  </div>

  <!-- 3. Linear Throughput & Disk Scaling -->
  <div class="grid-2">
    <div class="card">
      <h2>OLTP Chart Reads Scaling (req/s — linear, higher is better)</h2>
      <p class="desc">True sustained req/s during the 30s measure window at 50 VUs (10k → 250k compositions).</p>
      <div class="chart-box"><canvas id="readsScaling"></canvas></div>
    </div>

    <div class="card">
      <h2>OLTP Writes Scaling (req/s — linear, higher is better)</h2>
      <p class="desc">Multi-table commits at 50 VUs with full Postgres PK/FK/UNIQUE/CHECK constraints active.</p>
      <div class="chart-box"><canvas id="writesScaling"></canvas></div>
    </div>
  </div>

  <div class="grid-2">
    <div class="card">
      <h2>OLTP Mixed 80/20 Scaling (req/s — linear, higher is better)</h2>
      <p class="desc">80% single-patient chart reads / 20% composition writes at 50 VUs.</p>
      <div class="chart-box"><canvas id="mixedScaling"></canvas></div>
    </div>

    <div class="card">
      <h2>PostgreSQL Disk Footprint Scaling (MB — linear, lower is better)</h2>
      <p class="desc">Total DB size from 10k to 250k compositions (openEHR on SQL stays 7×–8× smaller).</p>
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
const SQL_TARGETS = DATA.targets.filter(t => t.startsWith('api-'));

function fmtLat(ms, timeout) {{
  if (timeout) return 'TIMEOUT';
  if (ms == null) return '—';
  if (ms >= 1000) return (ms / 1000).toFixed(2) + ' s';
  if (ms >= 10) return ms.toFixed(0) + ' ms';
  return ms.toFixed(1) + ' ms';
}}

function hmClass(ms, timeout) {{
  if (timeout || ms >= 10000) return 'hm-bad';
  if (ms >= 1000) return 'hm-slow';
  if (ms >= 100) return 'hm-lag';
  return 'hm-instant';
}}

// Speedup KPI cards at largest scale
(function renderKpis() {{
  const top = DATA.scales[DATA.scales.length - 1];
  const bestReadSql = Math.max(...SQL_TARGETS.map(t => DATA.oltp.oltp_read[t]?.[top]?.rate || 0));
  const ehrRead = DATA.oltp.oltp_read.ehrbase?.[top]?.rate || 1;
  const ferroRead = DATA.oltp.oltp_read.ferroehr?.[top]?.rate || 1;

  const bestWriteSql = Math.max(...SQL_TARGETS.map(t => DATA.oltp.oltp_write[t]?.[top]?.rate || 0));
  const bestWriteCdr = Math.max(DATA.oltp.oltp_write.ehrbase?.[top]?.rate || 1, DATA.oltp.oltp_write.ferroehr?.[top]?.rate || 1);

  const sqlDb = DATA.storage[top]?.['sql-db (openEHR on SQL)'] || 1;
  const ehrDb = DATA.storage[top]?.['ehrbase-db (EHRbase)'] || 0;
  const ferroDb = DATA.storage[top]?.['ferroehr-db (FerroEHR)'] || 0;

  const bestQ3Sql = Math.min(...SQL_TARGETS.map(t => DATA.olap.q3_multi_entry_join_ms[t]?.[top]?.p95 || 1e9));
  const ehrQ3 = DATA.olap.q3_multi_entry_join_ms.ehrbase?.[top]?.p95 || 1;

  const cards = [
    {{ lbl: `Chart Reads (${{top}})`, val: `${{(bestReadSql/ferroRead).toFixed(0)}}× / ${{(bestReadSql/ehrRead).toFixed(0)}}×`, note: `Faster than FerroEHR / EHRbase (${{bestReadSql.toFixed(0)}} req/s)` }},
    {{ lbl: `OLAP Join Q3 p95 (${{top}})`, val: `${{(ehrQ3/bestQ3Sql).toFixed(0)}}×`, note: `${{fmtLat(bestQ3Sql)}} SQL vs ${{fmtLat(ehrQ3)}} EHRbase` }},
    {{ lbl: `Composition Writes (${{top}})`, val: `${{(bestWriteSql/bestWriteCdr).toFixed(1)}}×`, note: `${{bestWriteSql.toFixed(0)}} vs ${{bestWriteCdr.toFixed(0)}} req/s (full PG constraints)` }},
    {{ lbl: `Disk Footprint (${{top}})`, val: `${{(ferroDb/sqlDb).toFixed(1)}}× – ${{(ehrDb/sqlDb).toFixed(1)}}×`, note: `Smaller DB (${{sqlDb.toFixed(0)}} MB vs ${{(ferroDb/1024).toFixed(1)}}–${{(ehrDb/1024).toFixed(1)}} GB)` }},
  ];
  document.getElementById('kpis').innerHTML = cards.map(c =>
    `<div class="kpi"><div class="lbl">${{c.lbl}}</div><div class="val">${{c.val}}</div><div class="note">${{c.note}}</div></div>`
  ).join('');
}})();

// 1. Heatmap Matrix
let hmScale = DATA.scales[DATA.scales.length - 1];
let hmPct = 'p95';

const hmScaleBtns = document.getElementById('hmScaleBtns');
DATA.scales.forEach(sc => {{
  const b = document.createElement('button');
  b.className = 'toggle' + (sc === hmScale ? ' active' : '');
  b.textContent = `${{sc.toUpperCase()}} (${{(DATA.compositions[sc]/1000).toFixed(0)}}k)`;
  b.onclick = () => {{
    hmScale = sc;
    Array.from(hmScaleBtns.children).forEach(el => el.classList.toggle('active', el === b));
    renderHeatmap();
  }};
  hmScaleBtns.appendChild(b);
}});

function setHmPct(p) {{
  hmPct = p;
  ['p50', 'p95', 'p99'].forEach(k => document.getElementById('hm' + k.toUpperCase()).classList.toggle('active', k === p));
  renderHeatmap();
}}

function renderHeatmap() {{
  document.getElementById('hmScaleLbl').textContent = `${{hmScale.toUpperCase()}} · ${{(DATA.compositions[hmScale]/1000).toFixed(0)}}k`;
  document.getElementById('hmPctLbl').textContent = hmPct;

  const cols = [
    {{ label: 'Chart Read', get: t => ({{ ms: DATA.oltp.oltp_read[t]?.[hmScale]?.[hmPct], timeout: false }}) }},
    {{ label: 'Write',      get: t => ({{ ms: DATA.oltp.oltp_write[t]?.[hmScale]?.[hmPct], timeout: false }}) }},
    ...DATA.olapQueries.map(q => ({{
      label: q.label.replace(' Cohort', '').replace(' Longitudinal', ''),
      get: t => ({{
        ms: DATA.olap[q.key]?.[t]?.[hmScale]?.[hmPct],
        timeout: !!DATA.olap[q.key]?.[t]?.[hmScale]?.timeout,
      }})
    }}))
  ];

  const head = '<tr><th>Target</th>' + cols.map(c => `<th>${{c.label}}</th>`).join('') + '</tr>';
  const body = DATA.targets.map(t => {{
    const cells = cols.map(c => {{
      const {{ ms, timeout }} = c.get(t);
      return `<td class="${{hmClass(ms, timeout)}}">${{fmtLat(ms, timeout)}}</td>`;
    }}).join('');
    return `<tr><td class="row-lbl">${{DATA.targetLabels[t]}}</td>${{cells}}</tr>`;
  }}).join('');
  document.getElementById('heatmapContainer').innerHTML = `<table class="heatmap"><thead>${{head}}</thead><tbody>${{body}}</tbody></table>`;
}}
renderHeatmap();

// 2. Interactive Zoomable Linear Chart for OLAP
let splitQuery = 'q3_multi_entry_join_ms';
let splitPct = 'p95';
let splitScope = 'all';

const zoomPluginOpts = {{
  zoom: {{
    wheel: {{ enabled: true }},
    pinch: {{ enabled: true }},
    drag: {{ enabled: true, modifierKey: 'shift', backgroundColor: 'rgba(37, 99, 235, 0.12)', borderColor: '#2563eb', borderWidth: 1 }},
    mode: 'y',
  }},
  pan: {{ enabled: true, mode: 'y' }},
}};

const splitQueryBtns = document.getElementById('splitQueryBtns');
DATA.olapQueries.forEach(q => {{
  const b = document.createElement('button');
  b.className = 'toggle' + (q.key === splitQuery ? ' active' : '');
  b.textContent = q.label;
  b.onclick = () => {{
    splitQuery = q.key;
    document.getElementById('splitQueryTitle').textContent = q.label;
    Array.from(splitQueryBtns.children).forEach(el => el.classList.toggle('active', el === b));
    updateOlap();
  }};
  splitQueryBtns.appendChild(b);
}});

function olapDatasets() {{
  const list = splitScope === 'sql' ? SQL_TARGETS : DATA.targets;
  return list.map(t => ({{
    label: DATA.targetLabels[t],
    data: DATA.scales.map(s => {{
      const v = DATA.olap[splitQuery]?.[t]?.[s]?.[splitPct];
      return v != null ? +v.toFixed(2) : null;
    }}),
    borderColor: DATA.targetColors[t],
    backgroundColor: DATA.targetColors[t],
    tension: 0.2,
    borderWidth: 2.5,
    pointRadius: 4,
  }}));
}}

const olapCanvas = document.getElementById('olapZoomChart');
const olapChart = new Chart(olapCanvas, {{
  type: 'line',
  data: {{ labels: xLabels, datasets: olapDatasets() }},
  options: {{
    responsive: true, maintainAspectRatio: false,
    plugins: {{
      legend: {{ position: 'bottom' }},
      zoom: zoomPluginOpts,
      tooltip: {{
        callbacks: {{
          label: ctx => `${{ctx.dataset.label}}: ${{fmtLat(ctx.parsed.y, false)}}`
        }}
      }}
    }},
    scales: {{
      y: {{
        beginAtZero: true,
        title: {{ display: true, text: 'latency (lower is better)' }},
        ticks: {{ callback: v => v >= 1000 ? (v / 1000).toFixed(1) + ' s' : v + ' ms' }}
      }}
    }}
  }}
}});
olapCanvas.addEventListener('dblclick', () => olapChart.resetZoom());

function updateOlap() {{
  olapChart.resetZoom('none');
  olapChart.data.datasets = olapDatasets();
  olapChart.update();
}}

function setSplitPct(p) {{
  splitPct = p;
  document.getElementById('splitPctTitle').textContent = p;
  ['p50', 'p95', 'p99'].forEach(k => document.getElementById('sp' + k.toUpperCase()).classList.toggle('active', k === p));
  updateOlap();
}}

function setSplitScope(sc) {{
  splitScope = sc;
  document.getElementById('spAll').classList.toggle('active', sc === 'all');
  document.getElementById('spSql').classList.toggle('active', sc === 'sql');
  updateOlap();
}}

// 3. Linear Throughput & Storage Charts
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

['readsScaling', 'writesScaling', 'mixedScaling'].forEach((id, idx) => {{
  const wk = ['oltp_read', 'oltp_write', 'oltp_mixed'][idx];
  const el = document.getElementById(id);
  const ch = new Chart(el, {{
    type: 'line',
    data: {{ labels: xLabels, datasets: lineDatasets(DATA.oltp[wk], 'rate') }},
    options: {{
      responsive: true, maintainAspectRatio: false,
      plugins: {{ legend: {{ position: 'bottom' }}, zoom: zoomPluginOpts }},
      scales: {{ y: {{ beginAtZero: true, title: {{ display: true, text: 'req/s' }} }} }}
    }}
  }});
  el.addEventListener('dblclick', () => ch.resetZoom());
}});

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
