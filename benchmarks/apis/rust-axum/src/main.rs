use std::collections::HashMap;
use std::env;
use std::fs;
use std::sync::Arc;

use axum::{
    extract::{Path, State},
    http::StatusCode,
    routing::{get, post, put},
    Json, Router,
};
use serde::{Deserialize, Serialize};
use serde_json::{json, Map, Value};
use sqlx::{
    postgres::{PgPoolOptions, PgRow},
    Column, PgPool, Row, TypeInfo,
};
use uuid::Uuid;

#[derive(Deserialize)]
struct QueryDef {
    sql: String,
}

#[derive(Clone)]
struct AppState {
    pool: PgPool,
    queries: Arc<HashMap<String, String>>,
}

#[derive(Deserialize)]
struct EhrReq {
    subject_id: String,
    subject_namespace: String,
}

#[derive(Deserialize)]
struct BodyWeightReq {
    time: String,
    event_type: Option<String>,
    weight_magnitude: f64,
    weight_units: String,
    comment: Option<String>,
    state_of_dress: Option<String>,
    #[serde(default)]
    confounding_factors: Vec<String>,
}

#[derive(Deserialize)]
struct HeightLengthReq {
    time: String,
    event_type: Option<String>,
    height_length_magnitude: f64,
    height_length_units: String,
    comment: Option<String>,
    position: Option<String>,
    confounding_factors: Option<String>,
}

#[derive(Deserialize)]
struct BmiReq {
    time: String,
    body_mass_index_magnitude: f64,
    body_mass_index_units: String,
    clinical_interpretation: Option<String>,
    comment: Option<String>,
    confounding_factors: Option<String>,
    method: Option<String>,
    formula: Option<String>,
}

#[derive(Deserialize)]
struct HeadCircReq {
    time: String,
    event_type: Option<String>,
    head_circumference_magnitude: Option<f64>,
    head_circumference_units: Option<String>,
    comment: Option<String>,
}

#[derive(Deserialize)]
struct CompReq {
    id: Option<String>,
    start_time: String,
    end_time: Option<String>,
    composer_name: String,
    body_weight: Option<BodyWeightReq>,
    height_length: Option<HeightLengthReq>,
    body_mass_index: Option<BmiReq>,
    head_circumference: Option<HeadCircReq>,
}

#[derive(Serialize)]
struct ErrorResp {
    error: String,
}

#[derive(Serialize, sqlx::FromRow)]
struct ChartRow {
    composition_id: String,
    start_time: chrono::DateTime<chrono::Utc>,
    weight_magnitude: Option<f64>,
    weight_units: Option<String>,
    height_length_magnitude: Option<f64>,
    height_length_units: Option<String>,
    body_mass_index_magnitude: Option<f64>,
    body_mass_index_units: Option<String>,
}

fn pg_row_to_json(row: &PgRow) -> Value {
    let mut map = Map::new();
    for (i, col) in row.columns().iter().enumerate() {
        let name = col.name().to_string();
        let ty = col.type_info().name();
        let val = match ty {
            "INT8" => row
                .try_get::<Option<i64>, _>(i)
                .ok()
                .flatten()
                .map(Value::from)
                .unwrap_or(Value::Null),
            "INT4" => row
                .try_get::<Option<i32>, _>(i)
                .ok()
                .flatten()
                .map(Value::from)
                .unwrap_or(Value::Null),
            "FLOAT8" => row
                .try_get::<Option<f64>, _>(i)
                .ok()
                .flatten()
                .map(Value::from)
                .unwrap_or(Value::Null),
            "FLOAT4" => row
                .try_get::<Option<f32>, _>(i)
                .ok()
                .flatten()
                .map(Value::from)
                .unwrap_or(Value::Null),
            "TIMESTAMPTZ" => row
                .try_get::<Option<chrono::DateTime<chrono::Utc>>, _>(i)
                .ok()
                .flatten()
                .map(|dt| Value::String(dt.to_rfc3339()))
                .unwrap_or(Value::Null),
            _ => row
                .try_get::<Option<String>, _>(i)
                .ok()
                .flatten()
                .map(Value::String)
                .unwrap_or(Value::Null),
        };
        map.insert(name, val);
    }
    Value::Object(map)
}

async fn health(State(st): State<AppState>) -> Result<Json<Value>, (StatusCode, Json<ErrorResp>)> {
    sqlx::query("SELECT 1")
        .execute(&st.pool)
        .await
        .map_err(|e| (StatusCode::SERVICE_UNAVAILABLE, Json(ErrorResp { error: e.to_string() })))?;
    Ok(Json(json!({ "status": "ok" })))
}

async fn put_ehr(
    State(st): State<AppState>,
    Path(ehr_id): Path<String>,
    Json(req): Json<EhrReq>,
) -> Result<Json<Value>, (StatusCode, Json<ErrorResp>)> {
    sqlx::query(
        "INSERT INTO ehr (ehr_id, subject_id, subject_namespace) VALUES ($1, $2, $3) ON CONFLICT (ehr_id) DO NOTHING",
    )
    .bind(&ehr_id)
    .bind(&req.subject_id)
    .bind(&req.subject_namespace)
    .execute(&st.pool)
    .await
    .map_err(|e| (StatusCode::BAD_REQUEST, Json(ErrorResp { error: e.to_string() })))?;
    Ok(Json(json!({ "ehr_id": ehr_id })))
}

async fn post_composition(
    State(st): State<AppState>,
    Path(ehr_id): Path<String>,
    Json(req): Json<CompReq>,
) -> Result<(StatusCode, Json<Value>), (StatusCode, Json<ErrorResp>)> {
    let comp_id = req.id.filter(|s| !s.is_empty()).unwrap_or_else(|| Uuid::new_v4().to_string());
    let mut tx = st
        .pool
        .begin()
        .await
        .map_err(|e| (StatusCode::INTERNAL_SERVER_ERROR, Json(ErrorResp { error: e.to_string() })))?;

    sqlx::query(
        "INSERT INTO composition (id, ehr_id, start_time, end_time, composer_name) VALUES ($1, $2, $3::timestamptz, $4::timestamptz, $5)",
    )
    .bind(&comp_id)
    .bind(&ehr_id)
    .bind(&req.start_time)
    .bind(&req.end_time)
    .bind(&req.composer_name)
    .execute(&mut *tx)
    .await
    .map_err(|e| (StatusCode::BAD_REQUEST, Json(ErrorResp { error: e.to_string() })))?;

    if let Some(bw) = req.body_weight {
        let bw_id = Uuid::new_v4().to_string();
        sqlx::query(
            "INSERT INTO body_weight (id, composition_id, event_type, time, weight_magnitude, weight_units, comment, state_of_dress)
             VALUES ($1, $2, $3, $4::timestamptz, $5, $6, $7, $8)",
        )
        .bind(&bw_id)
        .bind(&comp_id)
        .bind(&bw.event_type)
        .bind(&bw.time)
        .bind(bw.weight_magnitude)
        .bind(&bw.weight_units)
        .bind(&bw.comment)
        .bind(&bw.state_of_dress)
        .execute(&mut *tx)
        .await
        .map_err(|e| (StatusCode::BAD_REQUEST, Json(ErrorResp { error: e.to_string() })))?;

        for (pos, cf) in bw.confounding_factors.iter().enumerate() {
            sqlx::query(
                "INSERT INTO body_weight_confounding_factors (id, body_weight_id, position, confounding_factors)
                 VALUES ($1, $2, $3, $4)",
            )
            .bind(Uuid::new_v4().to_string())
            .bind(&bw_id)
            .bind(pos as i32)
            .bind(cf)
            .execute(&mut *tx)
            .await
            .map_err(|e| (StatusCode::BAD_REQUEST, Json(ErrorResp { error: e.to_string() })))?;
        }
    }

    if let Some(hl) = req.height_length {
        sqlx::query(
            "INSERT INTO height_length (id, composition_id, event_type, time, height_length_magnitude, height_length_units, comment, position, confounding_factors)
             VALUES ($1, $2, $3, $4::timestamptz, $5, $6, $7, $8, $9)",
        )
        .bind(Uuid::new_v4().to_string())
        .bind(&comp_id)
        .bind(&hl.event_type)
        .bind(&hl.time)
        .bind(hl.height_length_magnitude)
        .bind(&hl.height_length_units)
        .bind(&hl.comment)
        .bind(&hl.position)
        .bind(&hl.confounding_factors)
        .execute(&mut *tx)
        .await
        .map_err(|e| (StatusCode::BAD_REQUEST, Json(ErrorResp { error: e.to_string() })))?;
    }

    if let Some(bmi) = req.body_mass_index {
        sqlx::query(
            "INSERT INTO body_mass_index (id, composition_id, time, body_mass_index_magnitude, body_mass_index_units, clinical_interpretation, comment, confounding_factors, method, formula)
             VALUES ($1, $2, $3::timestamptz, $4, $5, $6, $7, $8, $9, $10)",
        )
        .bind(Uuid::new_v4().to_string())
        .bind(&comp_id)
        .bind(&bmi.time)
        .bind(bmi.body_mass_index_magnitude)
        .bind(&bmi.body_mass_index_units)
        .bind(&bmi.clinical_interpretation)
        .bind(&bmi.comment)
        .bind(&bmi.confounding_factors)
        .bind(&bmi.method)
        .bind(&bmi.formula)
        .execute(&mut *tx)
        .await
        .map_err(|e| (StatusCode::BAD_REQUEST, Json(ErrorResp { error: e.to_string() })))?;
    }

    if let Some(hc) = req.head_circumference {
        sqlx::query(
            "INSERT INTO head_circumference (id, composition_id, event_type, time, head_circumference_magnitude, head_circumference_units, comment)
             VALUES ($1, $2, $3, $4::timestamptz, $5, $6, $7)",
        )
        .bind(Uuid::new_v4().to_string())
        .bind(&comp_id)
        .bind(&hc.event_type)
        .bind(&hc.time)
        .bind(hc.head_circumference_magnitude)
        .bind(&hc.head_circumference_units)
        .bind(&hc.comment)
        .execute(&mut *tx)
        .await
        .map_err(|e| (StatusCode::BAD_REQUEST, Json(ErrorResp { error: e.to_string() })))?;
    }

    tx.commit()
        .await
        .map_err(|e| (StatusCode::INTERNAL_SERVER_ERROR, Json(ErrorResp { error: e.to_string() })))?;

    Ok((StatusCode::CREATED, Json(json!({ "id": comp_id }))))
}

async fn get_chart(
    State(st): State<AppState>,
    Path(ehr_id): Path<String>,
) -> Result<Json<Value>, (StatusCode, Json<ErrorResp>)> {
    let sql = st.queries.get("chart_read").unwrap();
    let rows = sqlx::query_as::<_, ChartRow>(sql)
        .bind(&ehr_id)
        .fetch_all(&st.pool)
        .await
        .map_err(|e| (StatusCode::INTERNAL_SERVER_ERROR, Json(ErrorResp { error: e.to_string() })))?;
    Ok(Json(json!({ "rows": rows })))
}

async fn post_query(
    State(st): State<AppState>,
    Path(query_id): Path<String>,
) -> Result<Json<Value>, (StatusCode, Json<ErrorResp>)> {
    if query_id == "chart_read" {
        return Err((StatusCode::NOT_FOUND, Json(ErrorResp { error: "unknown query".into() })));
    }
    let Some(sql) = st.queries.get(&query_id) else {
        return Err((StatusCode::NOT_FOUND, Json(ErrorResp { error: "unknown query".into() })));
    };
    let rows = sqlx::query(sql)
        .fetch_all(&st.pool)
        .await
        .map_err(|e| (StatusCode::INTERNAL_SERVER_ERROR, Json(ErrorResp { error: e.to_string() })))?;
    let out: Vec<Value> = rows.iter().map(pg_row_to_json).collect();
    Ok(Json(json!({ "rows": out })))
}

#[tokio::main]
async fn main() {
    let db_url = env::var("DATABASE_URL").unwrap_or_else(|_| "postgresql://bench:bench@sql-db:5432/bench".into());
    let port = env::var("PORT").unwrap_or_else(|_| "8000".into());
    let max_conns: u32 = env::var("DB_MAX_CONNS").ok().and_then(|v| v.parse().ok()).unwrap_or(32);
    let queries_path = env::var("QUERIES_FILE").unwrap_or_else(|_| "/app/queries.json".into());

    let raw = fs::read_to_string(&queries_path).expect("read queries.json");
    let parsed: HashMap<String, QueryDef> = serde_json::from_str(&raw).expect("parse queries.json");
    let queries: HashMap<String, String> = parsed.into_iter().map(|(k, v)| (k, v.sql)).collect();

    let pool = PgPoolOptions::new()
        .max_connections(max_conns)
        .min_connections(4)
        .connect(&db_url)
        .await
        .expect("connect postgres");

    let state = AppState {
        pool,
        queries: Arc::new(queries),
    };

    let app = Router::new()
        .route("/health", get(health))
        .route("/ehr/{ehr_id}", put(put_ehr))
        .route("/ehr/{ehr_id}/composition", post(post_composition))
        .route("/ehr/{ehr_id}/chart", get(get_chart))
        .route("/query/{query_id}", post(post_query))
        .with_state(state);

    let addr = format!("0.0.0.0:{port}");
    println!("rust-axum listening on {addr} (max_conns={max_conns})");
    let listener = tokio::net::TcpListener::bind(&addr).await.unwrap();
    axum::serve(listener, app).await.unwrap();
}
