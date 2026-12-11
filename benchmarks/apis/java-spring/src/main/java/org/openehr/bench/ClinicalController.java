package org.openehr.bench;

import org.openehr.bench.BenchDtos.ChartRow;
import org.openehr.bench.BenchDtos.CompReq;
import org.openehr.bench.BenchDtos.EhrReq;
import org.springframework.dao.DataAccessException;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Map;

@RestController
public class ClinicalController {
    private final ClinicalService service;

    public ClinicalController(ClinicalService service) {
        this.service = service;
    }

    @GetMapping("/health")
    public ResponseEntity<Map<String, Object>> health() {
        try {
            service.checkHealth();
            return ResponseEntity.ok(Map.of("status", "ok"));
        } catch (Exception e) {
            return ResponseEntity.status(HttpStatus.SERVICE_UNAVAILABLE)
                    .body(Map.of("error", e.getMessage() != null ? e.getMessage() : "db error"));
        }
    }

    @PutMapping("/ehr/{ehrId}")
    public ResponseEntity<Map<String, Object>> putEhr(
            @PathVariable String ehrId,
            @RequestBody EhrReq req
    ) {
        try {
            service.upsertEhr(ehrId, req);
            return ResponseEntity.ok(Map.of("ehr_id", ehrId));
        } catch (DataAccessException e) {
            return ResponseEntity.badRequest()
                    .body(Map.of("error", e.getMostSpecificCause().getMessage()));
        }
    }

    @PostMapping("/ehr/{ehrId}/composition")
    public ResponseEntity<Map<String, Object>> postComposition(
            @PathVariable String ehrId,
            @RequestBody CompReq req
    ) {
        try {
            String compId = service.createComposition(ehrId, req);
            return ResponseEntity.status(HttpStatus.CREATED).body(Map.of("id", compId));
        } catch (DataAccessException | IllegalArgumentException e) {
            String msg = (e instanceof DataAccessException dae)
                    ? dae.getMostSpecificCause().getMessage()
                    : e.getMessage();
            return ResponseEntity.badRequest().body(Map.of("error", msg != null ? msg : "invalid payload"));
        }
    }

    @GetMapping("/ehr/{ehrId}/chart")
    public ResponseEntity<Map<String, Object>> getChart(@PathVariable String ehrId) {
        List<ChartRow> rows = service.getChart(ehrId);
        return ResponseEntity.ok(Map.of("rows", rows));
    }

    @PostMapping("/query/{queryId}")
    public ResponseEntity<Map<String, Object>> postQuery(@PathVariable String queryId) {
        List<Map<String, Object>> rows = service.runQuery(queryId);
        if (rows == null) {
            return ResponseEntity.status(HttpStatus.NOT_FOUND)
                    .body(Map.of("error", "unknown query"));
        }
        return ResponseEntity.ok(Map.of("rows", rows));
    }
}
