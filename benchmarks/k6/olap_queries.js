import http from 'k6/http';
import { check } from 'k6';
import { Counter, Rate, Trend } from 'k6/metrics';
import { resolveTarget } from './lib/payloads.js';

const OLAP_VUS = Number(__ENV.BENCH_OLAP_VUS || 4);
const OLAP_ITERS = Number(__ENV.BENCH_OLAP_ITERS || 20);
const WARMUP_ITERS = Number(__ENV.BENCH_OLAP_WARMUP_ITERS || 4);
const QUERIES_FILE = __ENV.QUERIES_FILE || '../queries/queries.json';

const queries = JSON.parse(open(QUERIES_FILE));
const QUERY_IDS = [
  'q1_high_bmi_cohort',
  'q2_weight_threshold_cohort',
  'q3_multi_entry_join',
  'q4_population_agg',
  'q5_longitudinal_patient_summary',
];
const target = resolveTarget();

const trends = {
  q1_high_bmi_cohort: new Trend('q1_high_bmi_cohort_ms', true),
  q2_weight_threshold_cohort: new Trend('q2_weight_threshold_cohort_ms', true),
  q3_multi_entry_join: new Trend('q3_multi_entry_join_ms', true),
  q4_population_agg: new Trend('q4_population_agg_ms', true),
  q5_longitudinal_patient_summary: new Trend('q5_longitudinal_patient_summary_ms', true),
};
const olapOk = new Rate('bench_olap_ok');
const olapTotal = new Counter('bench_olap_total');

export const options = {
  scenarios: {
    warmup: {
      executor: 'per-vu-iterations',
      vus: 1,
      iterations: WARMUP_ITERS,
      exec: 'runWarmup',
    },
    measure: {
      executor: 'per-vu-iterations',
      vus: OLAP_VUS,
      iterations: OLAP_ITERS,
      startTime: '5s',
      exec: 'runMeasure',
    },
  },
  thresholds: {
    bench_olap_ok: ['rate>0.99'],
  },
};

function runQuery(qid) {
  if (target.kind === 'cdr') {
    const body = JSON.stringify({ q: queries[qid].aql });
    return http.post(`${target.baseUrl}/query/aql`, body, {
      headers: target.headers,
      timeout: '120s',
      tags: { name: `POST /query/aql (${qid})`, target: target.name, query: qid },
    });
  }
  return http.post(`${target.baseUrl}/query/${qid}`, '{}', {
    headers: target.headers,
    timeout: '120s',
    tags: { name: `POST /query/${qid}`, target: target.name, query: qid },
  });
}

export function runWarmup() {
  for (const qid of QUERY_IDS) {
    runQuery(qid);
  }
}

export function runMeasure() {
  for (const qid of QUERY_IDS) {
    const res = runQuery(qid);
    const ok = check(res, {
      [`${qid} status 200`]: (r) => r.status === 200,
    });
    trends[qid].add(res.timings.duration);
    olapOk.add(ok);
    olapTotal.add(1);
  }
}
