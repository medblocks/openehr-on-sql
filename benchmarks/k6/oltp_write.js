import http from 'k6/http';
import { check } from 'k6';
import { SharedArray } from 'k6/data';
import { Counter, Rate, Trend } from 'k6/metrics';
import { buildCdrPayload, buildSqlPayload, makeSample, resolveTarget } from './lib/payloads.js';

const VUS = Number(__ENV.BENCH_VUS || 20);
const WARMUP = __ENV.BENCH_WARMUP || '10s';
const DURATION = __ENV.BENCH_DURATION || '30s';
const EHR_IDS_FILE = __ENV.EHR_IDS_FILE || '../results/ehr_ids.json';

const ehrIds = new SharedArray('ehrIds', () => JSON.parse(open(EHR_IDS_FILE)));
const target = resolveTarget();

const writeLatency = new Trend('bench_write_ms', true);
const writeOk = new Rate('bench_write_ok');
const writeCount = new Counter('bench_write_total');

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
    bench_write_ok: ['rate>0.99'],
  },
};

function doWrite() {
  const idx = (__VU * 997 + __ITER) % ehrIds.length;
  const ehrId = ehrIds[idx];
  const sample = makeSample(__VU, __ITER);
  const body = target.kind === 'cdr' ? buildCdrPayload(sample) : buildSqlPayload(sample);
  const url = `${target.baseUrl}/ehr/${ehrId}/composition`;
  const headers = Object.assign({}, target.headers);
  if (target.kind === 'cdr') {
    headers.Prefer = 'return=minimal';
  }
  return http.post(url, body, { headers, tags: { name: 'POST /ehr/{ehr_id}/composition', target: target.name, op: 'write' } });
}

export function runWarmup() {
  doWrite();
}

export function runMeasure() {
  const res = doWrite();
  const ok = check(res, {
    'status is 201 or 204': (r) => r.status === 201 || r.status === 204,
  });
  writeLatency.add(res.timings.duration);
  writeOk.add(ok);
  writeCount.add(1);
}
