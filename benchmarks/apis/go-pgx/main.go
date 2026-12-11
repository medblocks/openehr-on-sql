package main

import (
	"context"
	"encoding/json"
	"log"
	"net/http"
	"os"
	"strconv"
	"time"

	"github.com/google/uuid"
	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
)

type QueryDef struct {
	SQL string `json:"sql"`
}

type EhrReq struct {
	SubjectID        string `json:"subject_id"`
	SubjectNamespace string `json:"subject_namespace"`
}

type BodyWeightReq struct {
	Time               string   `json:"time"`
	EventType          *string  `json:"event_type"`
	WeightMagnitude    float64  `json:"weight_magnitude"`
	WeightUnits        string   `json:"weight_units"`
	Comment            *string  `json:"comment"`
	StateOfDress       *string  `json:"state_of_dress"`
	ConfoundingFactors []string `json:"confounding_factors"`
}

type HeightLengthReq struct {
	Time                  string  `json:"time"`
	EventType             *string `json:"event_type"`
	HeightLengthMagnitude float64 `json:"height_length_magnitude"`
	HeightLengthUnits     string  `json:"height_length_units"`
	Comment               *string `json:"comment"`
	Position              *string `json:"position"`
	ConfoundingFactors    *string `json:"confounding_factors"`
}

type BMIReq struct {
	Time                   string  `json:"time"`
	BodyMassIndexMagnitude float64 `json:"body_mass_index_magnitude"`
	BodyMassIndexUnits     string  `json:"body_mass_index_units"`
	ClinicalInterpretation *string `json:"clinical_interpretation"`
	Comment                *string `json:"comment"`
	ConfoundingFactors     *string `json:"confounding_factors"`
	Method                 *string `json:"method"`
	Formula                *string `json:"formula"`
}

type HeadCircReq struct {
	Time                       string   `json:"time"`
	EventType                  *string  `json:"event_type"`
	HeadCircumferenceMagnitude *float64 `json:"head_circumference_magnitude"`
	HeadCircumferenceUnits     *string  `json:"head_circumference_units"`
	Comment                    *string  `json:"comment"`
}

type CompReq struct {
	ID                string           `json:"id"`
	StartTime         string           `json:"start_time"`
	EndTime           *string          `json:"end_time"`
	ComposerName      string           `json:"composer_name"`
	BodyWeight        *BodyWeightReq   `json:"body_weight"`
	HeightLength      *HeightLengthReq `json:"height_length"`
	BodyMassIndex     *BMIReq          `json:"body_mass_index"`
	HeadCircumference *HeadCircReq     `json:"head_circumference"`
}

func envOr(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

func rowsToMaps(rows pgx.Rows) ([]map[string]any, error) {
	defer rows.Close()
	fds := rows.FieldDescriptions()
	out := make([]map[string]any, 0, 32)
	for rows.Next() {
		vals, err := rows.Values()
		if err != nil {
			return nil, err
		}
		m := make(map[string]any, len(fds))
		for i, fd := range fds {
			m[string(fd.Name)] = vals[i]
		}
		out = append(out, m)
	}
	return out, rows.Err()
}

func main() {
	dbURL := envOr("DATABASE_URL", "postgresql://bench:bench@sql-db:5432/bench")
	port := envOr("PORT", "8000")
	maxConns, _ := strconv.Atoi(envOr("DB_MAX_CONNS", "32"))
	queriesPath := envOr("QUERIES_FILE", "/app/queries.json")

	rawQueries, err := os.ReadFile(queriesPath)
	if err != nil {
		log.Fatalf("read queries: %v", err)
	}
	var queries map[string]QueryDef
	if err := json.Unmarshal(rawQueries, &queries); err != nil {
		log.Fatalf("parse queries: %v", err)
	}

	cfg, err := pgxpool.ParseConfig(dbURL)
	if err != nil {
		log.Fatalf("parse db url: %v", err)
	}
	cfg.MaxConns = int32(maxConns)
	cfg.MinConns = 4

	ctx := context.Background()
	pool, err := pgxpool.NewWithConfig(ctx, cfg)
	if err != nil {
		log.Fatalf("connect db: %v", err)
	}
	defer pool.Close()

	mux := http.NewServeMux()

	mux.HandleFunc("GET /health", func(w http.ResponseWriter, r *http.Request) {
		if err := pool.Ping(r.Context()); err != nil {
			writeJSON(w, http.StatusServiceUnavailable, map[string]string{"error": err.Error()})
			return
		}
		writeJSON(w, http.StatusOK, map[string]string{"status": "ok"})
	})

	mux.HandleFunc("PUT /ehr/{ehr_id}", func(w http.ResponseWriter, r *http.Request) {
		ehrID := r.PathValue("ehr_id")
		var req EhrReq
		if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
			writeJSON(w, http.StatusBadRequest, map[string]string{"error": err.Error()})
			return
		}
		_, err := pool.Exec(r.Context(),
			`INSERT INTO ehr (ehr_id, subject_id, subject_namespace) VALUES ($1, $2, $3) ON CONFLICT (ehr_id) DO NOTHING`,
			ehrID, req.SubjectID, req.SubjectNamespace,
		)
		if err != nil {
			writeJSON(w, http.StatusBadRequest, map[string]string{"error": err.Error()})
			return
		}
		writeJSON(w, http.StatusOK, map[string]string{"ehr_id": ehrID})
	})

	mux.HandleFunc("POST /ehr/{ehr_id}/composition", func(w http.ResponseWriter, r *http.Request) {
		ehrID := r.PathValue("ehr_id")
		var req CompReq
		if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
			writeJSON(w, http.StatusBadRequest, map[string]string{"error": err.Error()})
			return
		}
		compID := req.ID
		if compID == "" {
			compID = uuid.NewString()
		}

		tx, err := pool.Begin(r.Context())
		if err != nil {
			writeJSON(w, http.StatusInternalServerError, map[string]string{"error": err.Error()})
			return
		}
		defer tx.Rollback(r.Context())

		_, err = tx.Exec(r.Context(),
			`INSERT INTO composition (id, ehr_id, start_time, end_time, composer_name) VALUES ($1, $2, $3::timestamptz, $4::timestamptz, $5)`,
			compID, ehrID, req.StartTime, req.EndTime, req.ComposerName,
		)
		if err != nil {
			writeJSON(w, http.StatusBadRequest, map[string]string{"error": err.Error()})
			return
		}

		if bw := req.BodyWeight; bw != nil {
			bwID := uuid.NewString()
			_, err = tx.Exec(r.Context(),
				`INSERT INTO body_weight (id, composition_id, event_type, time, weight_magnitude, weight_units, comment, state_of_dress)
				 VALUES ($1, $2, $3, $4::timestamptz, $5, $6, $7, $8)`,
				bwID, compID, bw.EventType, bw.Time, bw.WeightMagnitude, bw.WeightUnits, bw.Comment, bw.StateOfDress,
			)
			if err != nil {
				writeJSON(w, http.StatusBadRequest, map[string]string{"error": err.Error()})
				return
			}
			for pos, cf := range bw.ConfoundingFactors {
				_, err = tx.Exec(r.Context(),
					`INSERT INTO body_weight_confounding_factors (id, body_weight_id, position, confounding_factors)
					 VALUES ($1, $2, $3, $4)`,
					uuid.NewString(), bwID, pos, cf,
				)
				if err != nil {
					writeJSON(w, http.StatusBadRequest, map[string]string{"error": err.Error()})
					return
				}
			}
		}

		if hl := req.HeightLength; hl != nil {
			_, err = tx.Exec(r.Context(),
				`INSERT INTO height_length (id, composition_id, event_type, time, height_length_magnitude, height_length_units, comment, position, confounding_factors)
				 VALUES ($1, $2, $3, $4::timestamptz, $5, $6, $7, $8, $9)`,
				uuid.NewString(), compID, hl.EventType, hl.Time, hl.HeightLengthMagnitude, hl.HeightLengthUnits, hl.Comment, hl.Position, hl.ConfoundingFactors,
			)
			if err != nil {
				writeJSON(w, http.StatusBadRequest, map[string]string{"error": err.Error()})
				return
			}
		}

		if bmi := req.BodyMassIndex; bmi != nil {
			_, err = tx.Exec(r.Context(),
				`INSERT INTO body_mass_index (id, composition_id, time, body_mass_index_magnitude, body_mass_index_units, clinical_interpretation, comment, confounding_factors, method, formula)
				 VALUES ($1, $2, $3::timestamptz, $4, $5, $6, $7, $8, $9, $10)`,
				uuid.NewString(), compID, bmi.Time, bmi.BodyMassIndexMagnitude, bmi.BodyMassIndexUnits, bmi.ClinicalInterpretation, bmi.Comment, bmi.ConfoundingFactors, bmi.Method, bmi.Formula,
			)
			if err != nil {
				writeJSON(w, http.StatusBadRequest, map[string]string{"error": err.Error()})
				return
			}
		}

		if hc := req.HeadCircumference; hc != nil {
			_, err = tx.Exec(r.Context(),
				`INSERT INTO head_circumference (id, composition_id, event_type, time, head_circumference_magnitude, head_circumference_units, comment)
				 VALUES ($1, $2, $3, $4::timestamptz, $5, $6, $7)`,
				uuid.NewString(), compID, hc.EventType, hc.Time, hc.HeadCircumferenceMagnitude, hc.HeadCircumferenceUnits, hc.Comment,
			)
			if err != nil {
				writeJSON(w, http.StatusBadRequest, map[string]string{"error": err.Error()})
				return
			}
		}

		if err := tx.Commit(r.Context()); err != nil {
			writeJSON(w, http.StatusInternalServerError, map[string]string{"error": err.Error()})
			return
		}
		writeJSON(w, http.StatusCreated, map[string]string{"id": compID})
	})

	mux.HandleFunc("GET /ehr/{ehr_id}/chart", func(w http.ResponseWriter, r *http.Request) {
		ehrID := r.PathValue("ehr_id")
		rows, err := pool.Query(r.Context(), queries["chart_read"].SQL, ehrID)
		if err != nil {
			writeJSON(w, http.StatusInternalServerError, map[string]string{"error": err.Error()})
			return
		}
		data, err := rowsToMaps(rows)
		if err != nil {
			writeJSON(w, http.StatusInternalServerError, map[string]string{"error": err.Error()})
			return
		}
		writeJSON(w, http.StatusOK, map[string]any{"rows": data})
	})

	mux.HandleFunc("POST /query/{query_id}", func(w http.ResponseWriter, r *http.Request) {
		qid := r.PathValue("query_id")
		qdef, ok := queries[qid]
		if !ok || qid == "chart_read" {
			writeJSON(w, http.StatusNotFound, map[string]string{"error": "unknown query"})
			return
		}
		rows, err := pool.Query(r.Context(), qdef.SQL)
		if err != nil {
			writeJSON(w, http.StatusInternalServerError, map[string]string{"error": err.Error()})
			return
		}
		data, err := rowsToMaps(rows)
		if err != nil {
			writeJSON(w, http.StatusInternalServerError, map[string]string{"error": err.Error()})
			return
		}
		writeJSON(w, http.StatusOK, map[string]any{"rows": data})
	})

	srv := &http.Server{
		Addr:         ":" + port,
		Handler:      mux,
		ReadTimeout:  30 * time.Second,
		WriteTimeout: 120 * time.Second,
	}
	log.Printf("go-pgx listening on :%s (max_conns=%d)", port, maxConns)
	log.Fatal(srv.ListenAndServe())
}
