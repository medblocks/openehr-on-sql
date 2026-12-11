import http from 'k6/http';
import { check } from 'k6';
import { SharedArray } from 'k6/data';
import { Counter, Rate, Trend } from 'k6/metrics';
import { buildCdrPayload, buildSqlPayload, makeSample, resolveTarget } from './lib/payloads.js';

const VUS = Number(__ENV.BENCH_VUS || 20);
const WARMUP = __ENV.BENCH_WARMUP || '10s';
const DURATION = __ENV.BENCH_DURATION || '30s';
const EHR_IDS_FILE = __ENV.EHR_IDS_FILE || '../results/ehr_ids.json';
const QUERIES_FILE = __ENV.QUERIES_FILE || '../queries/queries.json';

const ehrIds = new SharedArray('ehrIds', () => JSON.parse(open(EHR_IDS_FILE)));
const queries = JSON.parse(open(QUERIES_FILE));
const chartAql = queries.chart_read.aql;
const target = resolveTarget();

const mixedLatency = new Trend('bench_mixed_ms', true);
const readLatency = new Trend('bench_read_ms', true);
const writeLatency = new Trend('bench_write_ms', true);
const mixedOk = new Rate('bench_mixed_ok');
const mixedCount = new Counter('bench_mixed_total');

export const options = {
  scenarios: {
    warmup: {
      executor: 'constant-vus',
      vus: Math.min(VUS, 10),
      duration: WARMUP,
      exec: 'runWarmup',
    },
    measure: {
      executor: 'constant-vus',
      vus: VUS,
      duration: DURATION,
      startTime: WARMUP,
      exec: 'runMeasure',
    },
  },
  thresholds: {
    bench_mixed_ok: ['rate>0.99'],
  },
};

function step() {
  const idx = (__VU * 997 + __ITER) % ehrIds.length;
  const ehrId = ehrIds[idx];
  // Deterministic 80% read / 20% write mix
  const isWrite = (__ITER % 5) === 0;
  if (isWrite) {
    const sample = makeSample(__VU, __ITER);
    const body = target.kind === 'cdr' ? buildCdrPayload(sample) : buildSqlPayload(sample);
    const headers = Object.assign({}, target.headers);
    if (target.kind === 'cdr') headers.Prefer = 'return=minimal';
    const res = http.post(`${target.baseUrl}/ehr/${ehrId}/composition`, body, {
      headers,
      tags: { name: 'POST /ehr/{ehr_id}/composition', target: target.name, op: 'write' },
    });
    return { isWrite: true, res };
  }
  if (target.kind === 'cdr') {
    const body = JSON.stringify({ q: chartAql.replace('$ehr_id', ehrId) });
    const res = http.post(`${target.baseUrl}/query/aql`, body, {
      headers: target.headers,
      tags: { name: 'POST /query/aql (chart_read)', target: target.name, op: 'chart_read' },
    });
    return { isWrite: false, res };
  }
  const res = http.get(`${target.baseUrl}/ehr/${ehrId}/chart`, {
    headers: target.headers,
    tags: { name: 'GET /ehr/{ehr_id}/chart', target: target.name, op: 'chart_read' },
  });
  return { isWrite: false, res };
}

export function runWarmup() {
  step();
}

export function runMeasure() {
  const { isWrite, res } = step();
  const ok = isWrite
    ? check(res, { 'write 201/204': (r) => r.status === 201 || r.status === 204 })
    : check(res, { 'read 200': (r) => r.status === 200 });
  mixedLatency.add(res.timings.duration);
  if (isWrite) {
    writeLatency.add(res.timings.duration);
  } else {
    readLatency.add(res.timings.duration);
  }
  mixedOk.add(ok);
  mixedCount.add(1);
}
