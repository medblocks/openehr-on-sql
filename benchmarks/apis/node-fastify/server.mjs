import Fastify from 'fastify';
import pg from 'pg';
import { readFileSync } from 'node:fs';
import { randomUUID } from 'node:crypto';

const { Pool } = pg;

const dbUrl = process.env.DATABASE_URL || 'postgresql://bench:bench@sql-db:5432/bench';
const port = Number(process.env.PORT || 8000);
const maxConns = Number(process.env.DB_MAX_CONNS || 32);
const queriesPath = process.env.QUERIES_FILE || '/app/queries.json';

const queries = JSON.parse(readFileSync(queriesPath, 'utf8'));

const pool = new Pool({
  connectionString: dbUrl,
  max: maxConns,
  min: 4,
});

const app = Fastify({ logger: false });

app.get('/health', async (_req, reply) => {
  try {
    await pool.query('SELECT 1');
    return { status: 'ok' };
  } catch (err) {
    return reply.code(503).send({ error: err.message });
  }
});

app.put('/ehr/:ehr_id', async (req, reply) => {
  const { ehr_id } = req.params;
  const { subject_id, subject_namespace } = req.body;
  try {
    await pool.query(
      'INSERT INTO ehr (ehr_id, subject_id, subject_namespace) VALUES ($1, $2, $3) ON CONFLICT (ehr_id) DO NOTHING',
      [ehr_id, subject_id, subject_namespace]
    );
    return { ehr_id };
  } catch (err) {
    return reply.code(400).send({ error: err.message });
  }
});

app.post('/ehr/:ehr_id/composition', async (req, reply) => {
  const { ehr_id } = req.params;
  const body = req.body;
  const compId = body.id || randomUUID();

  const client = await pool.connect();
  try {
    await client.query('BEGIN');
    await client.query(
      'INSERT INTO composition (id, ehr_id, start_time, end_time, composer_name) VALUES ($1, $2, $3::timestamptz, $4::timestamptz, $5)',
      [compId, ehr_id, body.start_time, body.end_time ?? null, body.composer_name]
    );

    if (body.body_weight) {
      const bw = body.body_weight;
      const bwId = randomUUID();
      await client.query(
        `INSERT INTO body_weight (id, composition_id, event_type, time, weight_magnitude, weight_units, comment, state_of_dress)
         VALUES ($1, $2, $3, $4::timestamptz, $5, $6, $7, $8)`,
        [bwId, compId, bw.event_type ?? null, bw.time, bw.weight_magnitude, bw.weight_units, bw.comment ?? null, bw.state_of_dress ?? null]
      );
      if (Array.isArray(bw.confounding_factors)) {
        for (let i = 0; i < bw.confounding_factors.length; i++) {
          await client.query(
            `INSERT INTO body_weight_confounding_factors (id, body_weight_id, position, confounding_factors)
             VALUES ($1, $2, $3, $4)`,
            [randomUUID(), bwId, i, bw.confounding_factors[i]]
          );
        }
      }
    }

    if (body.height_length) {
      const hl = body.height_length;
      await client.query(
        `INSERT INTO height_length (id, composition_id, event_type, time, height_length_magnitude, height_length_units, comment, position, confounding_factors)
         VALUES ($1, $2, $3, $4::timestamptz, $5, $6, $7, $8, $9)`,
        [randomUUID(), compId, hl.event_type ?? null, hl.time, hl.height_length_magnitude, hl.height_length_units, hl.comment ?? null, hl.position ?? null, hl.confounding_factors ?? null]
      );
    }

    if (body.body_mass_index) {
      const bmi = body.body_mass_index;
      await client.query(
        `INSERT INTO body_mass_index (id, composition_id, time, body_mass_index_magnitude, body_mass_index_units, clinical_interpretation, comment, confounding_factors, method, formula)
         VALUES ($1, $2, $3::timestamptz, $4, $5, $6, $7, $8, $9, $10)`,
        [randomUUID(), compId, bmi.time, bmi.body_mass_index_magnitude, bmi.body_mass_index_units, bmi.clinical_interpretation ?? null, bmi.comment ?? null, bmi.confounding_factors ?? null, bmi.method ?? null, bmi.formula ?? null]
      );
    }

    if (body.head_circumference) {
      const hc = body.head_circumference;
      await client.query(
        `INSERT INTO head_circumference (id, composition_id, event_type, time, head_circumference_magnitude, head_circumference_units, comment)
         VALUES ($1, $2, $3, $4::timestamptz, $5, $6, $7)`,
        [randomUUID(), compId, hc.event_type ?? null, hc.time, hc.head_circumference_magnitude ?? null, hc.head_circumference_units ?? null, hc.comment ?? null]
      );
    }

    await client.query('COMMIT');
    return reply.code(201).send({ id: compId });
  } catch (err) {
    await client.query('ROLLBACK');
    return reply.code(400).send({ error: err.message });
  } finally {
    client.release();
  }
});

app.get('/ehr/:ehr_id/chart', async (req, reply) => {
  try {
    const res = await pool.query(queries.chart_read.sql, [req.params.ehr_id]);
    return { rows: res.rows };
  } catch (err) {
    return reply.code(500).send({ error: err.message });
  }
});

app.post('/query/:query_id', async (req, reply) => {
  const { query_id } = req.params;
  if (query_id === 'chart_read' || !queries[query_id]) {
    return reply.code(404).send({ error: 'unknown query' });
  }
  try {
    const res = await pool.query(queries[query_id].sql);
    return { rows: res.rows };
  } catch (err) {
    return reply.code(500).send({ error: err.message });
  }
});

await app.listen({ host: '0.0.0.0', port });
console.log(`node-fastify listening on :${port} (max_conns=${maxConns})`);
