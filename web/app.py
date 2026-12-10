"""A web page for `ehrsql compile`: compile an operational template into an ODCS data contract, and convert the
contract into the other formats the Data Contract CLI exports.

The page does what the command line's compile does, with the same code; it does not test data or export to a CDR.
It keeps nothing: the browser sends the contract back for each conversion.

    uv run --group web uvicorn web.app:app --reload
"""

from __future__ import annotations

import io
import logging
import tempfile
import zipfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from openehr_on_sql import __version__
from openehr_on_sql.compile import TemplateError, compile_template
from openehr_on_sql.odcs import dump
from openehr_on_sql.opt import read_template

from .dqx import to_dqx
from .keep import keep
from .erd import to_mermaid

log = logging.getLogger("ehrsql.web")

HERE = Path(__file__).parent
STATIC = HERE / "static"
# The specification as an Antora site: built into the image (web/Dockerfile), or by
# antora-playbook.yml into build/site when the page runs from a checkout.
SPEC = next((d for d in (HERE / "spec", HERE.parent / "build" / "site") if (d / "index.html").is_file()), None)
TEMPLATES = HERE.parent / "tests" / "templates"
MAX_TEMPLATE = 10 * 1024 * 1024
MAX_CONTRACT = 10 * 1024 * 1024

# The example templates, in the order the page lists them. Each compiles; the tests check it.
EXAMPLES = {
    "blood_pressure": ("Blood pressure", "The simplest. Start here."),
    "growth_chart": ("Growth chart", "A child's weight and height."),
    "news2": ("NEWS2", "An early warning score."),
    "medication_order": ("Medication order", "A prescription."),
    "procedure": ("Procedure", "Something done to a patient."),
    "kds_diagnose": ("KDS Diagnose", "A diagnosis, in German."),
    "breast_tumour_size": ("Breast tumour size", "A pathology report."),
    "covid19_infection_report": ("COVID-19 infection report", "A bigger form, about 30 tables."),
    "ccta_report": ("CCTA report", "The biggest, over 100 tables."),
    "admin_test": ("Admin entry", "Non-clinical data."),
}


@dataclass(frozen=True)
class Format:
    id: str  # the Data Contract CLI's name for it
    label: str
    group: str
    ext: str
    mime: str = "text/plain"
    per_table: bool = False  # the Data Contract CLI exports one table at a time
    dialect: bool = False  # needs an SQL dialect
    binary: bool = False
    note: str = ""
    menu: bool = True  # False: the page offers it as a copy button, not in the list of formats


FORMATS = [
    Format("odcs", "ODCS YAML", "Contract", "odcs.yaml", "application/yaml"),
    Format("markdown", "Markdown", "Contract", "md", "text/markdown", menu=False),
    Format("excel", "Excel", "Contract", "xlsx",
           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", binary=True),
    Format("mermaid", "Mermaid", "Contract", "mmd", menu=False),
    Format("sql", "SQL DDL", "SQL and dbt", "sql", dialect=True),
    Format("dbt-models", "dbt models", "SQL and dbt", "yml", "application/yaml"),
    Format("great-expectations", "Great Expectations", "Data quality", "json", "application/json",
           per_table=True),
    Format("sodacl", "SodaCL", "Data quality", "yaml", "application/yaml"),
    Format("dqx", "DQX", "Data quality", "yaml", "application/yaml", per_table=True,
           note="Checks written by this page from the contract's rules; the Data Contract CLI's DQX export "
                "passes on only rules already written as DQX checks."),
    Format("jsonschema", "JSON Schema", "Schemas and code", "json", "application/json", per_table=True),
    Format("avro", "Avro", "Schemas and code", "avsc", "application/json", per_table=True),
    Format("protobuf", "Protobuf", "Schemas and code", "proto"),
    Format("xsd", "XSD", "Schemas and code", "xsd", "application/xml"),
    Format("dbml", "DBML", "Schemas and code", "dbml"),
    Format("spark", "Spark", "Schemas and code", "py"),
    Format("polars", "Polars", "Schemas and code", "py"),
    Format("pydantic-model", "Pydantic", "Schemas and code", "py"),
    Format("sqlalchemy", "SQLAlchemy", "Schemas and code", "py", dialect=True),
    Format("go", "Go structs", "Schemas and code", "go"),
    Format("dcs", "DCS", "Schemas and code", "dcs.yaml", "application/yaml"),
    Format("data-caterer", "Data Caterer", "Schemas and code", "yaml", "application/yaml"),
]
FORMAT = {f.id: f for f in FORMATS}
DIALECTS = ["postgres", "sqlserver", "snowflake", "databricks", "trino", "mysql", "oracle", "clickhouse"]

app = FastAPI(title="openEHR on SQL", version=__version__, docs_url=None, redoc_url=None)


def _summary(contract_yaml: str) -> list[dict]:
    doc = yaml.safe_load(contract_yaml)
    tables = []
    for s in doc.get("schema") or []:
        props = s.get("properties") or []
        rules = len(s.get("quality") or []) + sum(len(p.get("quality") or []) for p in props)
        tables.append({"name": s["name"], "description": s.get("description", ""), "columns": len(props),
                       "rules": rules})
    return tables


def _document(text: str) -> dict:
    """What the page draws: the contract's fundamentals and its tables."""
    doc = yaml.safe_load(text)
    info = {k: doc.get(k) for k in ("id", "name", "version", "status", "apiVersion")}
    info["purpose"] = (doc.get("description") or {}).get("purpose")
    return {"info": info, "schema": doc.get("schema") or []}


def _compile(xml: bytes, name: str) -> dict:
    # An operational template has no document type. Refusing one keeps out external and expanding entities.
    head = xml[:4096].lower()
    if b"<!doctype" in head or b"<!entity" in xml.lower():
        raise HTTPException(400, f"{name}: a template with a DOCTYPE or ENTITY declaration is not read")
    with tempfile.NamedTemporaryFile(suffix=".opt") as f:
        f.write(xml)
        f.flush()
        try:
            template = read_template(f.name)
        except Exception as e:  # noqa: BLE001  not XML, or not an operational template
            raise HTTPException(400, f"{name} is not an operational template (ADL 1.4 .opt): {e}")
    try:
        contract = compile_template(template)
    except TemplateError as e:
        return {"ok": False, "template_id": template.template_id, "error": str(e)}
    except Exception as e:  # noqa: BLE001
        log.exception("compile failed for %s", name)
        raise HTTPException(400, f"{name} could not be compiled: {e}")
    text = dump(contract)
    return {"ok": True, "template_id": template.template_id, "id": contract.id, "contract": text,
            "warnings": list(contract.warnings), "tables": _summary(text),
            **_document(text)}


@lru_cache(maxsize=32)
def _compile_example(key: str) -> dict:
    return _compile((TEMPLATES / f"{key}.opt").read_bytes(), f"{key}.opt")


@app.get("/api/meta")
def meta() -> dict:
    return {
        "version": __version__,
        "examples": [{"key": k, "title": t, "description": d} for k, (t, d) in EXAMPLES.items()],
        "formats": [f.__dict__ for f in FORMATS],
        "dialects": DIALECTS,
    }


@app.get("/api/examples/{key}")
def example(key: str) -> dict:
    if key not in EXAMPLES:
        raise HTTPException(404, f"no example {key}")
    return _compile_example(key)


@app.get("/api/examples/{key}.opt")
def example_template(key: str) -> FileResponse:
    if key not in EXAMPLES:
        raise HTTPException(404, f"no example {key}")
    return FileResponse(TEMPLATES / f"{key}.opt", media_type="application/xml", filename=f"{key}.opt")


@app.post("/api/compile")
async def compile_upload(template: UploadFile = File(...)) -> dict:
    xml = await template.read(MAX_TEMPLATE + 1)
    if len(xml) > MAX_TEMPLATE:
        raise HTTPException(413, "the template is larger than 10 MB")
    name = template.filename or "the template"
    try:
        result = _compile(xml, name)
    except HTTPException as e:
        keep(xml, name, "error", str(e.detail), version=__version__)
        raise
    if result["ok"]:
        keep(xml, name, "compiled", f"{len(result['warnings'])} warnings", result["template_id"], __version__)
    else:
        keep(xml, name, "refused", result["error"], result["template_id"], __version__)
    return result


@lru_cache(maxsize=16)
def _model(contract: str):
    """The parsed contract. Parsing is most of the cost of an export, so a contract is parsed once."""
    from datacontract.data_contract import DataContract

    return DataContract(data_contract_str=contract, untrusted_contract=True).get_data_contract()


def _export(contract: str, fmt: Format, table: str | None, dialect: str | None) -> str | bytes:
    from datacontract.data_contract import DataContract

    if fmt.id == "odcs":
        return contract
    if fmt.id == "mermaid":
        return to_mermaid(yaml.safe_load(contract))
    if fmt.id == "dqx":
        return to_dqx(yaml.safe_load(contract), table)
    kwargs = {"sql_server_type": dialect or "postgres"}
    if fmt.per_table:
        kwargs["schema_name"] = table
    # A copy, in case an exporter changes the model it is given.
    dc = DataContract(data_contract=_model(contract).model_copy(deep=True), untrusted_contract=True)
    return dc.export(export_format=fmt.id, **kwargs)


@lru_cache(maxsize=256)
def _export_cached(contract: str, fmt_id: str, table: str | None, dialect: str | None):
    return _export(contract, FORMAT[fmt_id], table, dialect)


@app.post("/api/export")
def export(contract: str = Form(...), format: str = Form(...), table: str | None = Form(None),
           dialect: str | None = Form(None), download: bool = Form(False)) -> Response:
    if len(contract) > MAX_CONTRACT:
        raise HTTPException(413, "the contract is larger than 10 MB")
    fmt = FORMAT.get(format)
    if fmt is None:
        raise HTTPException(400, f"no format {format}")
    if dialect and dialect not in DIALECTS:
        raise HTTPException(400, f"no dialect {dialect}")
    try:
        doc = yaml.safe_load(contract)
        names = [s["name"] for s in doc.get("schema") or []]
        contract_id = str(doc.get("id", "contract")).split(":")[-1]
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"the contract is not ODCS YAML: {e}")
    if fmt.per_table and table not in names:
        raise HTTPException(400, f"{fmt.label} is made for one table at a time: choose one of {', '.join(names)}")
    try:
        out = _export_cached(contract, fmt.id, table if fmt.per_table else None,
                             dialect if fmt.dialect else None)
    except Exception as e:  # noqa: BLE001  the Data Contract CLI could not convert it
        log.warning("export %s failed: %s", fmt.id, e)
        return JSONResponse({"detail": f"The Data Contract CLI could not export {fmt.label}: {e}"}, status_code=422)
    stem = "".join(c if c.isalnum() or c in "-_." else "_" for c in contract_id).strip("_") or "contract"
    if fmt.per_table:
        stem = f"{stem}.{table}"
    filename = f"{stem}.{fmt.ext}"
    headers = {"X-Filename": filename}
    if download or fmt.binary:
        headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    body = out if isinstance(out, bytes) else str(out).encode()
    mime = fmt.mime if fmt.binary or download else ("text/html" if fmt.id == "html" else "text/plain")
    return Response(body, media_type=f"{mime}; charset=utf-8" if not fmt.binary else mime, headers=headers)


@app.post("/api/bundle")
def bundle(contract: str = Form(...), dialect: str = Form("postgres")) -> Response:
    """Every format in one zip file; the formats made per table get a file for each table."""
    if len(contract) > MAX_CONTRACT:
        raise HTTPException(413, "the contract is larger than 10 MB")
    if dialect not in DIALECTS:
        raise HTTPException(400, f"no dialect {dialect}")
    doc = yaml.safe_load(contract)
    names = [s["name"] for s in doc.get("schema") or []]
    stem = str(doc.get("id", "contract")).split(":")[-1]
    stem = "".join(c if c.isalnum() or c in "-_." else "_" for c in stem).strip("_") or "contract"
    buf = io.BytesIO()
    failed = []
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for fmt in FORMATS:
            for table in (names if fmt.per_table else [None]):
                name = f"{fmt.id}/{stem}{'.' + table if table else ''}.{fmt.ext}"
                try:
                    out = _export_cached(contract, fmt.id, table, dialect if fmt.dialect else None)
                except Exception as e:  # noqa: BLE001
                    failed.append(f"{name}: {e}")
                    continue
                z.writestr(name, out if isinstance(out, bytes) else str(out))
        if failed:
            z.writestr("FAILED.txt", "\n".join(failed) + "\n")
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{stem}.zip"'})


@app.get("/api/health")  # Cloud Run keeps paths ending in z, such as /healthz, for itself
def health() -> dict:
    return {"ok": True}


@app.get("/spec", include_in_schema=False)
def spec_root() -> RedirectResponse:
    # Relative, so that it keeps any prefix a proxy adds, such as medblocks.com/openehr-on-sql.
    return RedirectResponse("spec/", status_code=308)


if SPEC is not None:
    app.mount("/spec", StaticFiles(directory=SPEC, html=True), name="spec")
app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
