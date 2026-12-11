#!/usr/bin/env python3
"""Deterministic synthetic dataset generator and loader for PostgreSQL, EHRbase, and FerroEHR.

Generates identical clinical visits (Growth chart OPT) for N patients x M visits,
applies PostgreSQL DDL + constraints + indexes in three clean stages, and loads
the exact same records into PostgreSQL (COPY) and each CDR (REST API).
"""

from __future__ import annotations

import argparse
import json
import os
import random
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
import psycopg

HERE = Path(__file__).resolve().parent
BENCH_DIR = HERE.parent
REPO_DIR = BENCH_DIR.parent
SQL_DIR = BENCH_DIR / "sql"
RESULTS_DIR = Path(os.environ.get("BENCH_RESULTS_DIR", str(BENCH_DIR / "results")))
OPT_PATH = REPO_DIR / "tests" / "templates" / "growth_chart.opt"

SCALES = {
    "smoke": (100, 5),
    "small": (1_000, 10),
    "medium": (5_000, 10),
    "large": (10_000, 10),
    "xlarge": (25_000, 10),
}

DRESS_CODES = [
    ("Naked", "at0013"),
    ("Lightly clothed/underwear", "at0011"),
    ("Fully clothed, without shoes", "at0028"),
    ("Fully clothed, including shoes", "at0010"),
]

POSITIONS = [
    ("Standing", "at0016"),
    ("Lying", "at0020"),
]

CONFOUNDING = [
    "Recent meal",
    "Heavy clothing",
    "Calibration pending",
    "Post-exercise",
]


def deterministic_uuid(rng: random.Random) -> str:
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


def generate_dataset(patients: int, visits_per_patient: int, seed: int = 42) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    rng = random.Random(seed)
    base_dt = datetime(2024, 1, 1, 8, 0, 0, tzinfo=timezone.utc)

    ehrs: list[dict[str, Any]] = []
    visits: list[dict[str, Any]] = []

    for p in range(patients):
        ehr_id = deterministic_uuid(rng)
        ehrs.append({
            "ehr_id": ehr_id,
            "subject_id": f"patient-{p:07d}",
            "subject_namespace": "bench_hospital",
        })
        # Individual patient baseline for realistic longitudinal trajectories
        base_weight = rng.uniform(52.0, 112.0)
        base_height = rng.uniform(152.0, 194.0)
        base_head = rng.uniform(51.0, 60.0)
        drift_per_visit = rng.uniform(-0.8, 0.9)

        for v in range(visits_per_patient):
            days = int((760 / max(1, visits_per_patient)) * v + rng.randint(0, 20))
            start_dt = base_dt + timedelta(days=days, minutes=rng.randint(0, 600))
            obs_dt = start_dt + timedelta(minutes=5)

            weight_kg = round(max(35.0, min(220.0, base_weight + drift_per_visit * v + rng.uniform(-1.5, 1.5))), 1)
            height_cm = round(base_height + rng.uniform(-0.3, 0.3), 1)
            bmi = round(weight_kg / ((height_cm / 100.0) ** 2), 2)
            head_cm = round(base_head + rng.uniform(-0.2, 0.2), 1)
            dress_text, dress_code = DRESS_CODES[rng.randrange(len(DRESS_CODES))]
            pos_text, pos_code = POSITIONS[rng.randrange(len(POSITIONS))]
            cf = CONFOUNDING[rng.randrange(len(CONFOUNDING))]

            visits.append({
                "comp_id": deterministic_uuid(rng),
                "ehr_id": ehr_id,
                "start_time": start_dt.isoformat(),
                "obs_time": obs_dt.isoformat(),
                "composer_name": "Dr. Seed",
                "bw_id": deterministic_uuid(rng),
                "bw_cf_id": deterministic_uuid(rng),
                "hl_id": deterministic_uuid(rng),
                "bmi_id": deterministic_uuid(rng),
                "hc_id": deterministic_uuid(rng),
                "weight_kg": weight_kg,
                "height_cm": height_cm,
                "bmi": bmi,
                "head_cm": head_cm,
                "dress_text": dress_text,
                "dress_code": dress_code,
                "pos_text": pos_text,
                "pos_code": pos_code,
                "confounding_factor": cf,
            })

    return ehrs, visits


def build_ehr_status(ehr: dict[str, Any]) -> dict[str, Any]:
    return {
        "_type": "EHR_STATUS",
        "archetype_node_id": "openEHR-EHR-EHR_STATUS.generic.v1",
        "archetype_details": {
            "archetype_id": {"value": "openEHR-EHR-EHR_STATUS.generic.v1"},
            "rm_version": "1.1.0",
        },
        "name": {"_type": "DV_TEXT", "value": "EHR status"},
        "subject": {
            "_type": "PARTY_SELF",
            "external_ref": {
                "_type": "PARTY_REF",
                "id": {"_type": "GENERIC_ID", "value": ehr["subject_id"], "scheme": ehr["subject_namespace"]},
                "namespace": ehr["subject_namespace"],
                "type": "PERSON",
            },
        },
        "is_queryable": True,
        "is_modifiable": True,
    }


def build_canonical_composition(v: dict[str, Any]) -> dict[str, Any]:
    return {
        "_type": "COMPOSITION",
        "name": {"_type": "DV_TEXT", "value": "Growth chart"},
        "archetype_node_id": "openEHR-EHR-COMPOSITION.growth_chart.v0",
        "archetype_details": {
            "archetype_id": {"value": "openEHR-EHR-COMPOSITION.growth_chart.v0"},
            "template_id": {"value": "Growth chart"},
            "rm_version": "1.1.0",
        },
        "language": {"terminology_id": {"value": "ISO_639-1"}, "code_string": "en"},
        "territory": {"terminology_id": {"value": "ISO_3166-1"}, "code_string": "US"},
        "category": {
            "_type": "DV_CODED_TEXT",
            "value": "event",
            "defining_code": {"terminology_id": {"value": "openehr"}, "code_string": "433"},
        },
        "composer": {"_type": "PARTY_IDENTIFIED", "name": v["composer_name"]},
        "context": {
            "_type": "EVENT_CONTEXT",
            "start_time": {"_type": "DV_DATE_TIME", "value": v["start_time"]},
            "setting": {
                "_type": "DV_CODED_TEXT",
                "value": "other care",
                "defining_code": {"terminology_id": {"value": "openehr"}, "code_string": "238"},
            },
        },
        "content": [
            {
                "_type": "OBSERVATION",
                "name": {"_type": "DV_TEXT", "value": "Body weight"},
                "archetype_node_id": "openEHR-EHR-OBSERVATION.body_weight.v2",
                "archetype_details": {
                    "archetype_id": {"value": "openEHR-EHR-OBSERVATION.body_weight.v2"},
                    "rm_version": "1.1.0",
                },
                "language": {"terminology_id": {"value": "ISO_639-1"}, "code_string": "en"},
                "encoding": {"terminology_id": {"value": "IANA_character-sets"}, "code_string": "UTF-8"},
                "subject": {"_type": "PARTY_SELF"},
                "data": {
                    "_type": "HISTORY",
                    "name": {"_type": "DV_TEXT", "value": "history"},
                    "archetype_node_id": "at0002",
                    "origin": {"_type": "DV_DATE_TIME", "value": v["obs_time"]},
                    "events": [
                        {
                            "_type": "POINT_EVENT",
                            "name": {"_type": "DV_TEXT", "value": "Any event"},
                            "archetype_node_id": "at0003",
                            "time": {"_type": "DV_DATE_TIME", "value": v["obs_time"]},
                            "data": {
                                "_type": "ITEM_TREE",
                                "name": {"_type": "DV_TEXT", "value": "Simple"},
                                "archetype_node_id": "at0001",
                                "items": [
                                    {
                                        "_type": "ELEMENT",
                                        "name": {"_type": "DV_TEXT", "value": "Weight"},
                                        "archetype_node_id": "at0004",
                                        "value": {"_type": "DV_QUANTITY", "magnitude": v["weight_kg"], "units": "kg"},
                                    },
                                    {
                                        "_type": "ELEMENT",
                                        "name": {"_type": "DV_TEXT", "value": "Comment"},
                                        "archetype_node_id": "at0024",
                                        "value": {"_type": "DV_TEXT", "value": "Seeded visit"},
                                    },
                                ],
                            },
                            "state": {
                                "_type": "ITEM_TREE",
                                "name": {"_type": "DV_TEXT", "value": "state structure"},
                                "archetype_node_id": "at0008",
                                "items": [
                                    {
                                        "_type": "ELEMENT",
                                        "name": {"_type": "DV_TEXT", "value": "State of dress"},
                                        "archetype_node_id": "at0009",
                                        "value": {
                                            "_type": "DV_CODED_TEXT",
                                            "value": v["dress_text"],
                                            "defining_code": {"terminology_id": {"value": "local"}, "code_string": v["dress_code"]},
                                        },
                                    },
                                    {
                                        "_type": "ELEMENT",
                                        "name": {"_type": "DV_TEXT", "value": "Confounding factors"},
                                        "archetype_node_id": "at0025",
                                        "value": {"_type": "DV_TEXT", "value": v["confounding_factor"]},
                                    },
                                ],
                            },
                        }
                    ],
                },
            },
            {
                "_type": "OBSERVATION",
                "name": {"_type": "DV_TEXT", "value": "Height/Length"},
                "archetype_node_id": "openEHR-EHR-OBSERVATION.height.v2",
                "archetype_details": {
                    "archetype_id": {"value": "openEHR-EHR-OBSERVATION.height.v2"},
                    "rm_version": "1.1.0",
                },
                "language": {"terminology_id": {"value": "ISO_639-1"}, "code_string": "en"},
                "encoding": {"terminology_id": {"value": "IANA_character-sets"}, "code_string": "UTF-8"},
                "subject": {"_type": "PARTY_SELF"},
                "data": {
                    "_type": "HISTORY",
                    "name": {"_type": "DV_TEXT", "value": "history"},
                    "archetype_node_id": "at0001",
                    "origin": {"_type": "DV_DATE_TIME", "value": v["obs_time"]},
                    "events": [
                        {
                            "_type": "POINT_EVENT",
                            "name": {"_type": "DV_TEXT", "value": "Any event"},
                            "archetype_node_id": "at0002",
                            "time": {"_type": "DV_DATE_TIME", "value": v["obs_time"]},
                            "data": {
                                "_type": "ITEM_TREE",
                                "name": {"_type": "DV_TEXT", "value": "Simple"},
                                "archetype_node_id": "at0003",
                                "items": [
                                    {
                                        "_type": "ELEMENT",
                                        "name": {"_type": "DV_TEXT", "value": "Height/Length"},
                                        "archetype_node_id": "at0004",
                                        "value": {"_type": "DV_QUANTITY", "magnitude": v["height_cm"], "units": "cm"},
                                    },
                                ],
                            },
                            "state": {
                                "_type": "ITEM_TREE",
                                "name": {"_type": "DV_TEXT", "value": "Tree"},
                                "archetype_node_id": "at0013",
                                "items": [
                                    {
                                        "_type": "ELEMENT",
                                        "name": {"_type": "DV_TEXT", "value": "Position"},
                                        "archetype_node_id": "at0014",
                                        "value": {
                                            "_type": "DV_CODED_TEXT",
                                            "value": v["pos_text"],
                                            "defining_code": {"terminology_id": {"value": "local"}, "code_string": v["pos_code"]},
                                        },
                                    },
                                ],
                            },
                        }
                    ],
                },
            },
            {
                "_type": "OBSERVATION",
                "name": {"_type": "DV_TEXT", "value": "Body mass index"},
                "archetype_node_id": "openEHR-EHR-OBSERVATION.body_mass_index.v2",
                "archetype_details": {
                    "archetype_id": {"value": "openEHR-EHR-OBSERVATION.body_mass_index.v2"},
                    "rm_version": "1.1.0",
                },
                "language": {"terminology_id": {"value": "ISO_639-1"}, "code_string": "en"},
                "encoding": {"terminology_id": {"value": "IANA_character-sets"}, "code_string": "UTF-8"},
                "subject": {"_type": "PARTY_SELF"},
                "data": {
                    "_type": "HISTORY",
                    "name": {"_type": "DV_TEXT", "value": "history"},
                    "archetype_node_id": "at0001",
                    "origin": {"_type": "DV_DATE_TIME", "value": v["obs_time"]},
                    "events": [
                        {
                            "_type": "POINT_EVENT",
                            "name": {"_type": "DV_TEXT", "value": "Any event"},
                            "archetype_node_id": "at0002",
                            "time": {"_type": "DV_DATE_TIME", "value": v["obs_time"]},
                            "data": {
                                "_type": "ITEM_TREE",
                                "name": {"_type": "DV_TEXT", "value": "Single"},
                                "archetype_node_id": "at0003",
                                "items": [
                                    {
                                        "_type": "ELEMENT",
                                        "name": {"_type": "DV_TEXT", "value": "Body mass index"},
                                        "archetype_node_id": "at0004",
                                        "value": {"_type": "DV_QUANTITY", "magnitude": v["bmi"], "units": "kg/m2"},
                                    },
                                ],
                            },
                        }
                    ],
                },
                "protocol": {
                    "_type": "ITEM_TREE",
                    "name": {"_type": "DV_TEXT", "value": "List"},
                    "archetype_node_id": "at0005",
                    "items": [
                        {
                            "_type": "ELEMENT",
                            "name": {"_type": "DV_TEXT", "value": "Method"},
                            "archetype_node_id": "at0006",
                            "value": {
                                "_type": "DV_CODED_TEXT",
                                "value": "Automatic entry",
                                "defining_code": {"terminology_id": {"value": "local"}, "code_string": "at0007"},
                            },
                        }
                    ],
                },
            },
            {
                "_type": "OBSERVATION",
                "name": {"_type": "DV_TEXT", "value": "Head circumference"},
                "archetype_node_id": "openEHR-EHR-OBSERVATION.head_circumference.v1",
                "archetype_details": {
                    "archetype_id": {"value": "openEHR-EHR-OBSERVATION.head_circumference.v1"},
                    "rm_version": "1.1.0",
                },
                "language": {"terminology_id": {"value": "ISO_639-1"}, "code_string": "en"},
                "encoding": {"terminology_id": {"value": "IANA_character-sets"}, "code_string": "UTF-8"},
                "subject": {"_type": "PARTY_SELF"},
                "data": {
                    "_type": "HISTORY",
                    "name": {"_type": "DV_TEXT", "value": "Event Series"},
                    "archetype_node_id": "at0001",
                    "origin": {"_type": "DV_DATE_TIME", "value": v["obs_time"]},
                    "events": [
                        {
                            "_type": "POINT_EVENT",
                            "name": {"_type": "DV_TEXT", "value": "Any event"},
                            "archetype_node_id": "at0010",
                            "time": {"_type": "DV_DATE_TIME", "value": v["obs_time"]},
                            "data": {
                                "_type": "ITEM_TREE",
                                "name": {"_type": "DV_TEXT", "value": "Tree"},
                                "archetype_node_id": "at0003",
                                "items": [
                                    {
                                        "_type": "ELEMENT",
                                        "name": {"_type": "DV_TEXT", "value": "Head circumference"},
                                        "archetype_node_id": "at0004",
                                        "value": {"_type": "DV_QUANTITY", "magnitude": v["head_cm"], "units": "cm"},
                                    },
                                ],
                            },
                        }
                    ],
                },
            },
        ],
    }


def seed_postgres(dsn: str, ehrs: list[dict[str, Any]], visits: list[dict[str, Any]]) -> None:
    t0 = time.perf_counter()
    print(f"[postgres] resetting schema and applying 01_schema -> 02_constraints -> 03_indexes...")
    with psycopg.connect(dsn, autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
            for sql_file in ("01_schema.sql", "02_constraints.sql", "03_indexes.sql"):
                cur.execute((SQL_DIR / sql_file).read_text(encoding="utf-8"))

    print(f"[postgres] loading {len(ehrs)} EHRs and {len(visits)} compositions via COPY (constraints & indexes active)...")
    with psycopg.connect(dsn) as conn:
        with conn.cursor() as cur:
            with cur.copy("COPY ehr (ehr_id, subject_id, subject_namespace) FROM STDIN") as cp:
                for e in ehrs:
                    cp.write_row((e["ehr_id"], e["subject_id"], e["subject_namespace"]))

            with cur.copy("COPY composition (id, ehr_id, start_time, end_time, composer_name) FROM STDIN") as cp:
                for v in visits:
                    cp.write_row((v["comp_id"], v["ehr_id"], v["start_time"], None, v["composer_name"]))

            with cur.copy(
                "COPY body_weight (id, composition_id, event_type, time, weight_magnitude, weight_units, comment, state_of_dress) FROM STDIN"
            ) as cp:
                for v in visits:
                    cp.write_row((v["bw_id"], v["comp_id"], "Any event", v["obs_time"], v["weight_kg"], "kg", "Seeded visit", v["dress_text"]))

            with cur.copy(
                "COPY body_weight_confounding_factors (id, body_weight_id, position, confounding_factors) FROM STDIN"
            ) as cp:
                for v in visits:
                    cp.write_row((v["bw_cf_id"], v["bw_id"], 0, v["confounding_factor"]))

            with cur.copy(
                "COPY height_length (id, composition_id, event_type, time, height_length_magnitude, height_length_units, comment, position, confounding_factors) FROM STDIN"
            ) as cp:
                for v in visits:
                    cp.write_row((v["hl_id"], v["comp_id"], "Any event", v["obs_time"], v["height_cm"], "cm", None, v["pos_text"], None))

            with cur.copy(
                "COPY body_mass_index (id, composition_id, time, body_mass_index_magnitude, body_mass_index_units, clinical_interpretation, comment, confounding_factors, method, formula) FROM STDIN"
            ) as cp:
                for v in visits:
                    cp.write_row((v["bmi_id"], v["comp_id"], v["obs_time"], v["bmi"], "kg/m2", None, None, None, "Automatic entry", None))

            with cur.copy(
                "COPY head_circumference (id, composition_id, event_type, time, head_circumference_magnitude, head_circumference_units, comment) FROM STDIN"
            ) as cp:
                for v in visits:
                    cp.write_row((v["hc_id"], v["comp_id"], "Any event", v["obs_time"], v["head_cm"], "cm", None))
        conn.commit()

    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute("VACUUM ANALYZE;")

    print(f"[postgres] done in {time.perf_counter() - t0:.2f}s")


def _vacuum_analyze(label: str, dsn: str) -> None:
    try:
        t0 = time.perf_counter()
        with psycopg.connect(dsn, autocommit=True, connect_timeout=5) as conn:
            conn.execute("VACUUM ANALYZE;")
        print(f"[{label}] VACUUM ANALYZE done in {time.perf_counter() - t0:.2f}s")
    except Exception as exc:
        print(f"[{label}] WARN: VACUUM ANALYZE skipped ({exc})")


def seed_cdr(name: str, base_url: str, ehrs: list[dict[str, Any]], visits: list[dict[str, Any]], workers: int = 16) -> None:
    t0 = time.perf_counter()
    base_url = base_url.rstrip("/")
    opt_bytes = OPT_PATH.read_bytes()

    with httpx.Client(base_url=base_url, timeout=60.0) as client:
        r = client.post(
            "/definition/template/adl1.4",
            content=opt_bytes,
            headers={"Content-Type": "application/xml"},
        )
        if r.status_code not in (200, 201, 204, 409):
            raise RuntimeError(f"[{name}] failed to upload template: {r.status_code} {r.text[:300]}")
        print(f"[{name}] template ready (status {r.status_code})")

    print(f"[{name}] creating {len(ehrs)} EHRs with {workers} workers...")
    limits = httpx.Limits(max_connections=workers * 2, max_keepalive_connections=workers)
    with httpx.Client(base_url=base_url, timeout=60.0, limits=limits) as client:
        def put_ehr(e: dict[str, Any]) -> None:
            resp = client.put(
                f"/ehr/{e['ehr_id']}",
                json=build_ehr_status(e),
                headers={"Content-Type": "application/json", "Accept": "application/json", "Prefer": "return=minimal"},
            )
            if resp.status_code not in (200, 201, 204, 409):
                raise RuntimeError(f"[{name}] PUT /ehr/{e['ehr_id']} failed: {resp.status_code} {resp.text[:300]}")

        # Create first EHR sequentially to initialize any lazy server-side user/cache state (e.g., EHRbase ehr.users).
        if ehrs:
            put_ehr(ehrs[0])
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(put_ehr, e) for e in ehrs[1:]]
            for fut in as_completed(futs):
                fut.result()

        print(f"[{name}] committing {len(visits)} compositions with {workers} workers...")
        def post_comp(v: dict[str, Any]) -> None:
            resp = client.post(
                f"/ehr/{v['ehr_id']}/composition",
                json=build_canonical_composition(v),
                headers={"Content-Type": "application/json", "Accept": "application/json", "Prefer": "return=minimal"},
            )
            if resp.status_code not in (200, 201, 204):
                raise RuntimeError(f"[{name}] POST composition failed: {resp.status_code} {resp.text[:300]}")

        done = 0
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(post_comp, v) for v in visits]
            for fut in as_completed(futs):
                fut.result()
                done += 1
                if done % 1000 == 0 or done == len(visits):
                    print(f"[{name}] committed {done}/{len(visits)} ({time.perf_counter() - t0:.1f}s)")

    print(f"[{name}] done in {time.perf_counter() - t0:.2f}s")


def main() -> None:
    ap = argparse.ArgumentParser(description="Seed identical Growth Chart data across PostgreSQL, EHRbase, and FerroEHR.")
    ap.add_argument("--scale", choices=list(SCALES.keys()), default=os.environ.get("BENCH_SCALE", "smoke"))
    ap.add_argument("--patients", type=int, default=None)
    ap.add_argument("--visits", type=int, default=None)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--targets", default="postgres,ehrbase,ferroehr", help="Comma-separated: postgres,ehrbase,ferroehr")
    ap.add_argument("--pg-dsn", default=os.environ.get("BENCH_PG_DSN", "postgresql://bench:bench@127.0.0.1:55432/bench"))
    ap.add_argument("--ehrbase-url", default=os.environ.get("EHRBASE_URL", "http://127.0.0.1:8081/ehrbase/rest/openehr/v1"))
    ap.add_argument("--ferroehr-url", default=os.environ.get("FERROEHR_URL", "http://ferroehr:ferroehr@127.0.0.1:8080/ferroehr/rest/openehr/v1"))
    args = ap.parse_args()

    patients, visits_per = SCALES[args.scale]
    if args.patients is not None:
        patients = args.patients
    if args.visits is not None:
        visits_per = args.visits

    print(f"Generating dataset: {patients} patients x {visits_per} visits = {patients * visits_per} compositions (seed={args.seed})")
    ehrs, visits = generate_dataset(patients, visits_per, seed=args.seed)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ehr_ids_path = RESULTS_DIR / "ehr_ids.json"
    ehr_ids_path.write_text(json.dumps([e["ehr_id"] for e in ehrs]), encoding="utf-8")
    (RESULTS_DIR / "dataset_meta.json").write_text(
        json.dumps({"scale": args.scale, "patients": patients, "visits_per_patient": visits_per, "compositions": len(visits), "seed": args.seed}, indent=2),
        encoding="utf-8",
    )
    print(f"Wrote {len(ehrs)} EHR IDs to {ehr_ids_path}")

    targets = {t.strip() for t in args.targets.split(",") if t.strip()}
    if "postgres" in targets:
        seed_postgres(args.pg_dsn, ehrs, visits)
    if "ehrbase" in targets:
        seed_cdr("ehrbase", args.ehrbase_url, ehrs, visits, workers=args.workers)
        _vacuum_analyze("ehrbase-db", os.environ.get("EHRBASE_PG_DSN", "postgresql://postgres:postgres@127.0.0.1:55433/ehrbase"))
    if "ferroehr" in targets:
        seed_cdr("ferroehr", args.ferroehr_url, ehrs, visits, workers=args.workers)
        _vacuum_analyze("ferroehr-db", os.environ.get("FERROEHR_PG_DSN", "postgresql://ferroehr:ferroehr@127.0.0.1:55434/ferroehr"))


if __name__ == "__main__":
    main()
