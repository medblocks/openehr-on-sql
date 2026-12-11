import json
import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any

import asyncpg
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

DB_URL = os.environ.get("DATABASE_URL", "postgresql://bench:bench@sql-db:5432/bench")
WORKERS = int(os.environ.get("WEB_CONCURRENCY", "2"))
TOTAL_MAX_CONNS = int(os.environ.get("DB_MAX_CONNS", "32"))
PER_WORKER_MAX = max(4, TOTAL_MAX_CONNS // max(1, WORKERS))
QUERIES_FILE = os.environ.get("QUERIES_FILE", "/app/queries.json")

with open(QUERIES_FILE, encoding="utf-8") as f:
    QUERIES: dict[str, dict[str, str]] = json.load(f)

pool: asyncpg.Pool | None = None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global pool
    pool = await asyncpg.create_pool(dsn=DB_URL, min_size=2, max_size=PER_WORKER_MAX)
    try:
        yield
    finally:
        await pool.close()


app = FastAPI(lifespan=lifespan)


class EhrReq(BaseModel):
    subject_id: str
    subject_namespace: str


class BodyWeightReq(BaseModel):
    time: datetime
    event_type: str | None = None
    weight_magnitude: float
    weight_units: str
    comment: str | None = None
    state_of_dress: str | None = None
    confounding_factors: list[str] = Field(default_factory=list)


class HeightLengthReq(BaseModel):
    time: datetime
    event_type: str | None = None
    height_length_magnitude: float
    height_length_units: str
    comment: str | None = None
    position: str | None = None
    confounding_factors: str | None = None


class BmiReq(BaseModel):
    time: datetime
    body_mass_index_magnitude: float
    body_mass_index_units: str
    clinical_interpretation: str | None = None
    comment: str | None = None
    confounding_factors: str | None = None
    method: str | None = None
    formula: str | None = None


class HeadCircReq(BaseModel):
    time: datetime
    event_type: str | None = None
    head_circumference_magnitude: float | None = None
    head_circumference_units: str | None = None
    comment: str | None = None


class CompReq(BaseModel):
    id: str | None = None
    start_time: datetime
    end_time: datetime | None = None
    composer_name: str
    body_weight: BodyWeightReq | None = None
    height_length: HeightLengthReq | None = None
    body_mass_index: BmiReq | None = None
    head_circumference: HeadCircReq | None = None


def _serialize_records(records: list[asyncpg.Record]) -> list[dict[str, Any]]:
    out = []
    for rec in records:
        row: dict[str, Any] = {}
        for k, v in rec.items():
            row[k] = v.isoformat() if isinstance(v, datetime) else v
        out.append(row)
    return out


@app.get("/health")
async def health():
    assert pool is not None
    await pool.fetchval("SELECT 1")
    return {"status": "ok"}


@app.put("/ehr/{ehr_id}")
async def put_ehr(ehr_id: str, req: EhrReq):
    assert pool is not None
    try:
        await pool.execute(
            "INSERT INTO ehr (ehr_id, subject_id, subject_namespace) VALUES ($1, $2, $3) ON CONFLICT (ehr_id) DO NOTHING",
            ehr_id,
            req.subject_id,
            req.subject_namespace,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ehr_id": ehr_id}


@app.post("/ehr/{ehr_id}/composition")
async def post_composition(ehr_id: str, req: CompReq):
    assert pool is not None
    comp_id = req.id or str(uuid.uuid4())
    try:
        async with pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    "INSERT INTO composition (id, ehr_id, start_time, end_time, composer_name) VALUES ($1, $2, $3, $4, $5)",
                    comp_id,
                    ehr_id,
                    req.start_time,
                    req.end_time,
                    req.composer_name,
                )
                if req.body_weight is not None:
                    bw = req.body_weight
                    bw_id = str(uuid.uuid4())
                    await conn.execute(
                        """INSERT INTO body_weight
                           (id, composition_id, event_type, time, weight_magnitude, weight_units, comment, state_of_dress)
                           VALUES ($1, $2, $3, $4, $5, $6, $7, $8)""",
                        bw_id,
                        comp_id,
                        bw.event_type,
                        bw.time,
                        bw.weight_magnitude,
                        bw.weight_units,
                        bw.comment,
                        bw.state_of_dress,
                    )
                    for pos, cf in enumerate(bw.confounding_factors):
                        await conn.execute(
                            """INSERT INTO body_weight_confounding_factors
                               (id, body_weight_id, position, confounding_factors)
                               VALUES ($1, $2, $3, $4)""",
                            str(uuid.uuid4()),
                            bw_id,
                            pos,
                            cf,
                        )
                if req.height_length is not None:
                    hl = req.height_length
                    await conn.execute(
                        """INSERT INTO height_length
                           (id, composition_id, event_type, time, height_length_magnitude, height_length_units, comment, position, confounding_factors)
                           VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)""",
                        str(uuid.uuid4()),
                        comp_id,
                        hl.event_type,
                        hl.time,
                        hl.height_length_magnitude,
                        hl.height_length_units,
                        hl.comment,
                        hl.position,
                        hl.confounding_factors,
                    )
                if req.body_mass_index is not None:
                    bmi = req.body_mass_index
                    await conn.execute(
                        """INSERT INTO body_mass_index
                           (id, composition_id, time, body_mass_index_magnitude, body_mass_index_units,
                            clinical_interpretation, comment, confounding_factors, method, formula)
                           VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)""",
                        str(uuid.uuid4()),
                        comp_id,
                        bmi.time,
                        bmi.body_mass_index_magnitude,
                        bmi.body_mass_index_units,
                        bmi.clinical_interpretation,
                        bmi.comment,
                        bmi.confounding_factors,
                        bmi.method,
                        bmi.formula,
                    )
                if req.head_circumference is not None:
                    hc = req.head_circumference
                    await conn.execute(
                        """INSERT INTO head_circumference
                           (id, composition_id, event_type, time, head_circumference_magnitude, head_circumference_units, comment)
                           VALUES ($1, $2, $3, $4, $5, $6, $7)""",
                        str(uuid.uuid4()),
                        comp_id,
                        hc.event_type,
                        hc.time,
                        hc.head_circumference_magnitude,
                        hc.head_circumference_units,
                        hc.comment,
                    )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse(status_code=201, content={"id": comp_id})


@app.get("/ehr/{ehr_id}/chart")
async def get_chart(ehr_id: str):
    assert pool is not None
    rows = await pool.fetch(QUERIES["chart_read"]["sql"], ehr_id)
    return {"rows": _serialize_records(rows)}


@app.post("/query/{query_id}")
async def post_query(query_id: str):
    assert pool is not None
    if query_id == "chart_read" or query_id not in QUERIES:
        raise HTTPException(status_code=404, detail="unknown query")
    rows = await pool.fetch(QUERIES[query_id]["sql"])
    return {"rows": _serialize_records(rows)}
