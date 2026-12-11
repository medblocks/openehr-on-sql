import encoding from 'k6/encoding';

export const TARGET_DEFAULTS = {
  ehrbase: {
    kind: 'cdr',
    baseUrl: 'http://127.0.0.1:8081/ehrbase/rest/openehr/v1',
    auth: '',
  },
  ferroehr: {
    kind: 'cdr',
    baseUrl: 'http://127.0.0.1:8080/ferroehr/rest/openehr/v1',
    auth: 'ferroehr:ferroehr',
  },
  'api-rust': {
    kind: 'sql',
    baseUrl: 'http://127.0.0.1:8101',
    auth: '',
  },
  'api-go': {
    kind: 'sql',
    baseUrl: 'http://127.0.0.1:8102',
    auth: '',
  },
  'api-node': {
    kind: 'sql',
    baseUrl: 'http://127.0.0.1:8103',
    auth: '',
  },
  'api-python': {
    kind: 'sql',
    baseUrl: 'http://127.0.0.1:8104',
    auth: '',
  },
  'api-java': {
    kind: 'sql',
    baseUrl: 'http://127.0.0.1:8105',
    auth: '',
  },
  'api-dotnet': {
    kind: 'sql',
    baseUrl: 'http://127.0.0.1:8106',
    auth: '',
  },
};

export function resolveTarget() {
  const name = __ENV.TARGET || 'api-rust';
  const def = TARGET_DEFAULTS[name];
  if (!def) {
    throw new Error(`Unknown TARGET="${name}". Expected one of: ${Object.keys(TARGET_DEFAULTS).join(', ')}`);
  }
  const baseUrl = (__ENV.BASE_URL || def.baseUrl).replace(/\/$/, '');
  const auth = __ENV.AUTH !== undefined ? __ENV.AUTH : def.auth;
  const headers = {
    'Content-Type': 'application/json',
    Accept: 'application/json',
  };
  if (auth) {
    headers.Authorization = `Basic ${encoding.b64encode(auth)}`;
  }
  return { name, kind: def.kind, baseUrl, headers };
}

const DRESS_CODES = [
  ['Naked', 'at0013'],
  ['Lightly clothed/underwear', 'at0011'],
  ['Fully clothed, without shoes', 'at0028'],
  ['Fully clothed, including shoes', 'at0010'],
];

const POSITIONS = [
  ['Standing', 'at0016'],
  ['Lying', 'at0020'],
];

/**
 * Deterministic clinical sample for iteration `iter` + VU `vu` so every target
 * writes clinically identical values.
 */
export function makeSample(vu, iter) {
  const seed = (vu * 1000003 + iter * 9176) >>> 0;
  const weightKg = Number((45.0 + (seed % 700) / 10.0).toFixed(1)); // 45.0 .. 114.9 kg
  const heightCm = Number((150.0 + ((seed >>> 4) % 450) / 10.0).toFixed(1)); // 150.0 .. 194.9 cm
  const bmi = Number((weightKg / Math.pow(heightCm / 100.0, 2)).toFixed(2));
  const headCm = Number((50.0 + ((seed >>> 8) % 120) / 10.0).toFixed(1));
  const dress = DRESS_CODES[seed % DRESS_CODES.length];
  const pos = POSITIONS[(seed >>> 2) % POSITIONS.length];

  // Spread timestamps across 2025-01-01 .. 2026-03-01
  const dayOffset = seed % 420;
  const baseMs = Date.UTC(2025, 0, 1, 8, 0, 0) + dayOffset * 86400000 + (seed % 3600) * 1000;
  const startTime = new Date(baseMs).toISOString().replace('.000Z', '+00:00');
  const obsTime = new Date(baseMs + 300000).toISOString().replace('.000Z', '+00:00');

  return {
    startTime,
    obsTime,
    composerName: 'Dr. Benchmark',
    weightKg,
    heightCm,
    bmi,
    headCm,
    dressText: dress[0],
    dressCode: dress[1],
    positionText: pos[0],
    positionCode: pos[1],
    confoundingFactors: ['Recent meal'],
  };
}

/**
 * Contract JSON payload for the thin SQL API wrappers.
 */
export function buildSqlPayload(s) {
  return JSON.stringify({
    start_time: s.startTime,
    composer_name: s.composerName,
    body_weight: {
      time: s.obsTime,
      event_type: 'Any event',
      weight_magnitude: s.weightKg,
      weight_units: 'kg',
      comment: 'Benchmark visit',
      state_of_dress: s.dressText,
      confounding_factors: s.confoundingFactors,
    },
    height_length: {
      time: s.obsTime,
      event_type: 'Any event',
      height_length_magnitude: s.heightCm,
      height_length_units: 'cm',
      position: s.positionText,
    },
    body_mass_index: {
      time: s.obsTime,
      body_mass_index_magnitude: s.bmi,
      body_mass_index_units: 'kg/m2',
      method: 'Automatic entry',
    },
    head_circumference: {
      time: s.obsTime,
      event_type: 'Any event',
      head_circumference_magnitude: s.headCm,
      head_circumference_units: 'cm',
    },
  });
}

/**
 * Canonical openEHR RM JSON payload matching tests/templates/growth_chart.opt,
 * accepted by both EHRbase and FerroEHR.
 */
export function buildCdrPayload(s) {
  return JSON.stringify({
    _type: 'COMPOSITION',
    name: { _type: 'DV_TEXT', value: 'Growth chart' },
    archetype_node_id: 'openEHR-EHR-COMPOSITION.growth_chart.v0',
    archetype_details: {
      archetype_id: { value: 'openEHR-EHR-COMPOSITION.growth_chart.v0' },
      template_id: { value: 'Growth chart' },
      rm_version: '1.1.0',
    },
    language: { terminology_id: { value: 'ISO_639-1' }, code_string: 'en' },
    territory: { terminology_id: { value: 'ISO_3166-1' }, code_string: 'US' },
    category: {
      _type: 'DV_CODED_TEXT',
      value: 'event',
      defining_code: { terminology_id: { value: 'openehr' }, code_string: '433' },
    },
    composer: { _type: 'PARTY_IDENTIFIED', name: s.composerName },
    context: {
      _type: 'EVENT_CONTEXT',
      start_time: { _type: 'DV_DATE_TIME', value: s.startTime },
      setting: {
        _type: 'DV_CODED_TEXT',
        value: 'other care',
        defining_code: { terminology_id: { value: 'openehr' }, code_string: '238' },
      },
    },
    content: [
      {
        _type: 'OBSERVATION',
        name: { _type: 'DV_TEXT', value: 'Body weight' },
        archetype_node_id: 'openEHR-EHR-OBSERVATION.body_weight.v2',
        archetype_details: {
          archetype_id: { value: 'openEHR-EHR-OBSERVATION.body_weight.v2' },
          rm_version: '1.1.0',
        },
        language: { terminology_id: { value: 'ISO_639-1' }, code_string: 'en' },
        encoding: { terminology_id: { value: 'IANA_character-sets' }, code_string: 'UTF-8' },
        subject: { _type: 'PARTY_SELF' },
        data: {
          _type: 'HISTORY',
          name: { _type: 'DV_TEXT', value: 'history' },
          archetype_node_id: 'at0002',
          origin: { _type: 'DV_DATE_TIME', value: s.obsTime },
          events: [
            {
              _type: 'POINT_EVENT',
              name: { _type: 'DV_TEXT', value: 'Any event' },
              archetype_node_id: 'at0003',
              time: { _type: 'DV_DATE_TIME', value: s.obsTime },
              data: {
                _type: 'ITEM_TREE',
                name: { _type: 'DV_TEXT', value: 'Simple' },
                archetype_node_id: 'at0001',
                items: [
                  {
                    _type: 'ELEMENT',
                    name: { _type: 'DV_TEXT', value: 'Weight' },
                    archetype_node_id: 'at0004',
                    value: { _type: 'DV_QUANTITY', magnitude: s.weightKg, units: 'kg' },
                  },
                  {
                    _type: 'ELEMENT',
                    name: { _type: 'DV_TEXT', value: 'Comment' },
                    archetype_node_id: 'at0024',
                    value: { _type: 'DV_TEXT', value: 'Benchmark visit' },
                  },
                ],
              },
              state: {
                _type: 'ITEM_TREE',
                name: { _type: 'DV_TEXT', value: 'state structure' },
                archetype_node_id: 'at0008',
                items: [
                  {
                    _type: 'ELEMENT',
                    name: { _type: 'DV_TEXT', value: 'State of dress' },
                    archetype_node_id: 'at0009',
                    value: {
                      _type: 'DV_CODED_TEXT',
                      value: s.dressText,
                      defining_code: { terminology_id: { value: 'local' }, code_string: s.dressCode },
                    },
                  },
                  {
                    _type: 'ELEMENT',
                    name: { _type: 'DV_TEXT', value: 'Confounding factors' },
                    archetype_node_id: 'at0025',
                    value: { _type: 'DV_TEXT', value: s.confoundingFactors[0] },
                  },
                ],
              },
            },
          ],
        },
      },
      {
        _type: 'OBSERVATION',
        name: { _type: 'DV_TEXT', value: 'Height/Length' },
        archetype_node_id: 'openEHR-EHR-OBSERVATION.height.v2',
        archetype_details: {
          archetype_id: { value: 'openEHR-EHR-OBSERVATION.height.v2' },
          rm_version: '1.1.0',
        },
        language: { terminology_id: { value: 'ISO_639-1' }, code_string: 'en' },
        encoding: { terminology_id: { value: 'IANA_character-sets' }, code_string: 'UTF-8' },
        subject: { _type: 'PARTY_SELF' },
        data: {
          _type: 'HISTORY',
          name: { _type: 'DV_TEXT', value: 'history' },
          archetype_node_id: 'at0001',
          origin: { _type: 'DV_DATE_TIME', value: s.obsTime },
          events: [
            {
              _type: 'POINT_EVENT',
              name: { _type: 'DV_TEXT', value: 'Any event' },
              archetype_node_id: 'at0002',
              time: { _type: 'DV_DATE_TIME', value: s.obsTime },
              data: {
                _type: 'ITEM_TREE',
                name: { _type: 'DV_TEXT', value: 'Simple' },
                archetype_node_id: 'at0003',
                items: [
                  {
                    _type: 'ELEMENT',
                    name: { _type: 'DV_TEXT', value: 'Height/Length' },
                    archetype_node_id: 'at0004',
                    value: { _type: 'DV_QUANTITY', magnitude: s.heightCm, units: 'cm' },
                  },
                ],
              },
              state: {
                _type: 'ITEM_TREE',
                name: { _type: 'DV_TEXT', value: 'Tree' },
                archetype_node_id: 'at0013',
                items: [
                  {
                    _type: 'ELEMENT',
                    name: { _type: 'DV_TEXT', value: 'Position' },
                    archetype_node_id: 'at0014',
                    value: {
                      _type: 'DV_CODED_TEXT',
                      value: s.positionText,
                      defining_code: { terminology_id: { value: 'local' }, code_string: s.positionCode },
                    },
                  },
                ],
              },
            },
          ],
        },
      },
      {
        _type: 'OBSERVATION',
        name: { _type: 'DV_TEXT', value: 'Body mass index' },
        archetype_node_id: 'openEHR-EHR-OBSERVATION.body_mass_index.v2',
        archetype_details: {
          archetype_id: { value: 'openEHR-EHR-OBSERVATION.body_mass_index.v2' },
          rm_version: '1.1.0',
        },
        language: { terminology_id: { value: 'ISO_639-1' }, code_string: 'en' },
        encoding: { terminology_id: { value: 'IANA_character-sets' }, code_string: 'UTF-8' },
        subject: { _type: 'PARTY_SELF' },
        data: {
          _type: 'HISTORY',
          name: { _type: 'DV_TEXT', value: 'history' },
          archetype_node_id: 'at0001',
          origin: { _type: 'DV_DATE_TIME', value: s.obsTime },
          events: [
            {
              _type: 'POINT_EVENT',
              name: { _type: 'DV_TEXT', value: 'Any event' },
              archetype_node_id: 'at0002',
              time: { _type: 'DV_DATE_TIME', value: s.obsTime },
              data: {
                _type: 'ITEM_TREE',
                name: { _type: 'DV_TEXT', value: 'Single' },
                archetype_node_id: 'at0003',
                items: [
                  {
                    _type: 'ELEMENT',
                    name: { _type: 'DV_TEXT', value: 'Body mass index' },
                    archetype_node_id: 'at0004',
                    value: { _type: 'DV_QUANTITY', magnitude: s.bmi, units: 'kg/m2' },
                  },
                ],
              },
            },
          ],
        },
        protocol: {
          _type: 'ITEM_TREE',
          name: { _type: 'DV_TEXT', value: 'List' },
          archetype_node_id: 'at0005',
          items: [
            {
              _type: 'ELEMENT',
              name: { _type: 'DV_TEXT', value: 'Method' },
              archetype_node_id: 'at0006',
              value: {
                _type: 'DV_CODED_TEXT',
                value: 'Automatic entry',
                defining_code: { terminology_id: { value: 'local' }, code_string: 'at0007' },
              },
            },
          ],
        },
      },
      {
        _type: 'OBSERVATION',
        name: { _type: 'DV_TEXT', value: 'Head circumference' },
        archetype_node_id: 'openEHR-EHR-OBSERVATION.head_circumference.v1',
        archetype_details: {
          archetype_id: { value: 'openEHR-EHR-OBSERVATION.head_circumference.v1' },
          rm_version: '1.1.0',
        },
        language: { terminology_id: { value: 'ISO_639-1' }, code_string: 'en' },
        encoding: { terminology_id: { value: 'IANA_character-sets' }, code_string: 'UTF-8' },
        subject: { _type: 'PARTY_SELF' },
        data: {
          _type: 'HISTORY',
          name: { _type: 'DV_TEXT', value: 'Event Series' },
          archetype_node_id: 'at0001',
          origin: { _type: 'DV_DATE_TIME', value: s.obsTime },
          events: [
            {
              _type: 'POINT_EVENT',
              name: { _type: 'DV_TEXT', value: 'Any event' },
              archetype_node_id: 'at0010',
              time: { _type: 'DV_DATE_TIME', value: s.obsTime },
              data: {
                _type: 'ITEM_TREE',
                name: { _type: 'DV_TEXT', value: 'Tree' },
                archetype_node_id: 'at0003',
                items: [
                  {
                    _type: 'ELEMENT',
                    name: { _type: 'DV_TEXT', value: 'Head circumference' },
                    archetype_node_id: 'at0004',
                    value: { _type: 'DV_QUANTITY', magnitude: s.headCm, units: 'cm' },
                  },
                ],
              },
            },
          ],
        },
      },
    ],
  });
}
