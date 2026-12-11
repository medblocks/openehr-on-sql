import http from 'k6/http';
import { check } from 'k6';
import { SharedArray } from 'k6/data';
import { Counter, Rate, Trend } from 'k6/metrics';
import { resolveTarget } from './lib/payloads.js';

const VUS = Number(__ENV.BENCH_VUS || 20);
const WARMUP = __ENV.BENCH_WARMUP || '10s';
const DURATION = __ENV.BENCH_DURATION || '30s';
const EHR_IDS_FILE = __ENV.EHR_IDS_FILE || '../results/ehr_ids.json';
const QUERIES_FILE = __ENV.QUERIES_FILE || '../queries/queries.json';

const ehrIds = new SharedArray('ehrIds', () => JSON.parse(open(EHR_IDS_FILE)));
const queries = JSON.parse(open(QUERIES_FILE));
const chartAql = queries.chart_read.aql;
const target = resolveTarget();

const readLatency = new Trend('bench_read_ms', true);
const readOk = new Rate('bench_read_ok');
const readCount = new Counter('bench_read_total');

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
    bench_read_ok: ['rate>0.99'],
  },
};

function doRead() {
  const idx = (__VU * 997 + __ITER) % ehrIds.length;
  const ehrId = ehrIds[idx];
  if (target.kind === 'cdr') {
    const body = JSON.stringify({
      q: chartAql.replace('$ehr_id', ehrId),
    });
    return http.post(`${target.baseUrl}/query/aql`, body, {
      headers: target.headers,
      tags: { name: 'POST /query/aql (chart_read)', target: target.name, op: 'chart_read' },
    });
  }
  return http.get(`${target.baseUrl}/ehr/${ehrId}/chart`, {
    headers: target.headers,
    tags: { name: 'GET /ehr/{ehr_id}/chart', target: target.name, op: 'chart_read' },
  });
}

export function runWarmup() {
  doRead();
}

export function runMeasure() {
  const res = doRead();
  const ok = check(res, {
    'status is 200': (r) => r.status === 200,
  });
  readLatency.add(res.timings.duration);
  readOk.add(ok);
  readCount.add(1);
}
