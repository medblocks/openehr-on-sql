package org.openehr.bench;

import org.openehr.bench.BenchDtos.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.sql.ResultSetMetaData;
import java.sql.Timestamp;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

@Service
public class ClinicalService {
    private static final String INSERT_EHR_SQL =
            "INSERT INTO ehr (ehr_id, subject_id, subject_namespace) VALUES (?, ?, ?) ON CONFLICT (ehr_id) DO NOTHING";

    private static final String INSERT_COMP_SQL =
            "INSERT INTO composition (id, ehr_id, start_time, end_time, composer_name) VALUES (?, ?, ?, ?, ?)";

    private static final String INSERT_BW_SQL =
            "INSERT INTO body_weight (id, composition_id, event_type, time, weight_magnitude, weight_units, comment, state_of_dress) " +
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)";

    private static final String INSERT_BW_CF_SQL =
            "INSERT INTO body_weight_confounding_factors (id, body_weight_id, position, confounding_factors) VALUES (?, ?, ?, ?)";

    private static final String INSERT_HL_SQL =
            "INSERT INTO height_length (id, composition_id, event_type, time, height_length_magnitude, height_length_units, comment, position, confounding_factors) " +
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)";

    private static final String INSERT_BMI_SQL =
            "INSERT INTO body_mass_index (id, composition_id, time, body_mass_index_magnitude, body_mass_index_units, clinical_interpretation, comment, confounding_factors, method, formula) " +
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)";

    private static final String INSERT_HC_SQL =
            "INSERT INTO head_circumference (id, composition_id, event_type, time, head_circumference_magnitude, head_circumference_units, comment) " +
            "VALUES (?, ?, ?, ?, ?, ?, ?)";

    private static final RowMapper<ChartRow> CHART_ROW_MAPPER = (rs, rowNum) -> {
        Timestamp ts = rs.getTimestamp("start_time");
        OffsetDateTime startTime = ts != null ? ts.toInstant().atOffset(ZoneOffset.UTC) : null;
        return new ChartRow(
                rs.getString("composition_id"),
                startTime,
                rs.getObject("weight_magnitude", Double.class),
                rs.getString("weight_units"),
                rs.getObject("height_length_magnitude", Double.class),
                rs.getString("height_length_units"),
                rs.getObject("body_mass_index_magnitude", Double.class),
                rs.getString("body_mass_index_units")
        );
    };

    private static final RowMapper<Map<String, Object>> GENERIC_ROW_MAPPER = (rs, rowNum) -> {
        ResultSetMetaData meta = rs.getMetaData();
        int cols = meta.getColumnCount();
        Map<String, Object> row = new LinkedHashMap<>(cols);
        for (int i = 1; i <= cols; i++) {
            String name = meta.getColumnLabel(i);
            Object val = rs.getObject(i);
            if (val instanceof Timestamp ts) {
                val = ts.toInstant().atOffset(ZoneOffset.UTC);
            }
            row.put(name, val);
        }
        return row;
    };

    private final JdbcTemplate jdbc;
    private final Map<String, String> queries;

    public ClinicalService(JdbcTemplate jdbc, Map<String, String> benchmarkQueries) {
        this.jdbc = jdbc;
        this.queries = benchmarkQueries;
    }

    public void checkHealth() {
        jdbc.queryForObject("SELECT 1", Integer.class);
    }

    public void upsertEhr(String ehrId, EhrReq req) {
        jdbc.update(INSERT_EHR_SQL, ehrId, req.subjectId(), req.subjectNamespace());
    }

    @Transactional
    public String createComposition(String ehrId, CompReq req) {
        String compId = (req.id() != null && !req.id().isEmpty())
                ? req.id()
                : UUID.randomUUID().toString();

        jdbc.update(
                INSERT_COMP_SQL,
                compId,
                ehrId,
                parseTime(req.startTime()),
                parseTime(req.endTime()),
                req.composerName()
        );

        BodyWeightReq bw = req.bodyWeight();
        if (bw != null) {
            String bwId = UUID.randomUUID().toString();
            jdbc.update(
                    INSERT_BW_SQL,
                    bwId,
                    compId,
                    bw.eventType(),
                    parseTime(bw.time()),
                    bw.weightMagnitude(),
                    bw.weightUnits(),
                    bw.comment(),
                    bw.stateOfDress()
            );

            List<String> cfs = bw.confoundingFactors();
            if (cfs != null && !cfs.isEmpty()) {
                for (int pos = 0; pos < cfs.size(); pos++) {
                    jdbc.update(
                            INSERT_BW_CF_SQL,
                            UUID.randomUUID().toString(),
                            bwId,
                            pos,
                            cfs.get(pos)
                    );
                }
            }
        }

        HeightLengthReq hl = req.heightLength();
        if (hl != null) {
            jdbc.update(
                    INSERT_HL_SQL,
                    UUID.randomUUID().toString(),
                    compId,
                    hl.eventType(),
                    parseTime(hl.time()),
                    hl.heightLengthMagnitude(),
                    hl.heightLengthUnits(),
                    hl.comment(),
                    hl.position(),
                    hl.confoundingFactors()
            );
        }

        BmiReq bmi = req.bodyMassIndex();
        if (bmi != null) {
            jdbc.update(
                    INSERT_BMI_SQL,
                    UUID.randomUUID().toString(),
                    compId,
                    parseTime(bmi.time()),
                    bmi.bodyMassIndexMagnitude(),
                    bmi.bodyMassIndexUnits(),
                    bmi.clinicalInterpretation(),
                    bmi.comment(),
                    bmi.confoundingFactors(),
                    bmi.method(),
                    bmi.formula()
            );
        }

        HeadCircReq hc = req.headCircumference();
        if (hc != null) {
            jdbc.update(
                    INSERT_HC_SQL,
                    UUID.randomUUID().toString(),
                    compId,
                    hc.eventType(),
                    parseTime(hc.time()),
                    hc.headCircumferenceMagnitude(),
                    hc.headCircumferenceUnits(),
                    hc.comment()
            );
        }

        return compId;
    }

    public List<ChartRow> getChart(String ehrId) {
        String sql = queries.get("chart_read");
        return jdbc.query(sql, CHART_ROW_MAPPER, ehrId);
    }

    public List<Map<String, Object>> runQuery(String queryId) {
        if ("chart_read".equals(queryId)) {
            return null;
        }
        String sql = queries.get(queryId);
        if (sql == null) {
            return null;
        }
        return jdbc.query(sql, GENERIC_ROW_MAPPER);
    }

    private static OffsetDateTime parseTime(String iso) {
        if (iso == null || iso.isEmpty()) {
            return null;
        }
        return OffsetDateTime.parse(iso);
    }
}
