"""Write a contract, and the sample rows of one template into a data source: DuckDB or PostgreSQL."""

from __future__ import annotations

import os
import uuid
from pathlib import Path
from urllib.parse import urlparse

import duckdb
import pytest

import yaml

from openehr_on_sql.check import Connection, connect
from openehr_on_sql.export import Cdr, IbisSource
from openehr_on_sql.odcs import dump, dump_dict
from openehr_on_sql.terminology import Member, pin
from support import contract_for, create_tables, insert, sample_rows

POSTGRES = os.environ.get("OPENEHR_ON_SQL_TEST_POSTGRES")
CDRS = {
    "ehrbase": os.environ.get("EHRBASE_URL"),
    "ferroehr": os.environ.get("FERROEHR_URL"),
}
# With REQUIRE_SERVICES=1 a missing service fails the run, so a full run cannot pass by skipping.
REQUIRE = bool(os.environ.get("REQUIRE_SERVICES"))


def need(value, what: str):
    if not value:
        if REQUIRE:
            pytest.fail(f"{what} is not configured (REQUIRE_SERVICES=1)")
        pytest.skip(f"{what} is not configured")
    return value


POSTGRES_TYPES = {
    "string": "text",
    "number": "double precision",
    "boolean": "boolean",
    "date": "date",
    "timestamp": "timestamptz",
    "time": "timetz",
}


class Loaded:
    def __init__(self, contract_path: Path, connection: Connection, contract, open_source):
        self.contract_path = contract_path
        self.connection = connection
        self.contract = contract
        self.open_source = open_source


def load(name: str, folder: Path, mutate=None, source: str = "duckdb", contract=None) -> Loaded:
    contract = contract or contract_for(name)
    path = folder / f"{name}.yaml"
    rows = sample_rows(contract)
    document = yaml.safe_load(dump(contract))
    # The publisher pins the codes of the value sets that it published: here, the sample codes (section 12.4).
    pin(document, [Member(**r) for r in rows.get("value_set_member", [])])
    path.write_text(dump_dict(document))
    if mutate:
        mutate(rows)
    if source == "duckdb":
        db = str(folder / f"{name}.duckdb")
        con = duckdb.connect(db)
        create_tables(con, contract)
        insert(con, contract, rows)
        con.close()
        server = {"server": "local", "type": "duckdb", "database": db, "schema": "main"}
    else:
        url = urlparse(need(POSTGRES, "OPENEHR_ON_SQL_TEST_POSTGRES"))
        schema = f"t_{name}_{uuid.uuid4().hex[:8]}"
        _postgres(url.geturl(), schema, contract, rows)
        # The credentials go where the Data Contract CLI reads them, not into the servers file.
        os.environ["DATACONTRACT_POSTGRES_USERNAME"] = url.username or ""
        os.environ["DATACONTRACT_POSTGRES_PASSWORD"] = url.password or ""
        server = {"server": "lake", "type": "postgres", "host": url.hostname, "port": url.port or 5432,
                  "database": url.path.lstrip("/"), "schema": schema}
    servers = folder / "servers.yaml"
    servers.write_text(yaml.safe_dump({"servers": [server]}))
    connection = Connection(servers=servers)
    return Loaded(path, connection, contract, lambda: IbisSource(connect(path, connection)))


def _postgres(url: str, schema: str, contract, rows) -> None:
    import psycopg

    with psycopg.connect(url, autocommit=True) as con:
        con.execute(f'CREATE SCHEMA "{schema}"')
        for t in contract.tables:
            cols = []
            for c in t.columns:
                typ = ("bigint" if c.options.get("format") == "i64" else "integer") if c.logical_type == "integer" \
                    else POSTGRES_TYPES[c.logical_type]
                cols.append(f'"{c.name}" {typ}')
            con.execute(f'CREATE TABLE "{schema}"."{t.name}" ({", ".join(cols)})')
            names = [c.name for c in t.columns]
            for row in rows.get(t.name, []):
                con.execute(
                    f'INSERT INTO "{schema}"."{t.name}" ({", ".join(chr(34) + n + chr(34) for n in names)}) '
                    f'VALUES ({", ".join("%s" for _ in names)})',
                    [row.get(n) for n in names],
                )


def cdr(name: str) -> Cdr:
    url = need(CDRS[name], f"{name.upper()}_URL")
    parsed = urlparse(url)
    base = parsed._replace(netloc=parsed.hostname + (f":{parsed.port}" if parsed.port else "")).geturl()
    return Cdr(base, parsed.username, parsed.password)
