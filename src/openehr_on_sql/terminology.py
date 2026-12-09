"""The codes of the FHIR value sets that a contract checks codes against (section 12.4).

A contract names each value set by its canonical URL. This module expands them from a FHIR
terminology server, with the `$expand` operation, and writes their members as a CSV file in the
shape of the `value_set_member` table. It can also load that file into the table, through Ibis, in
any SQL database that the Data Contract CLI connects to (section 8.4).
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

import httpx
import yaml

from .compile import VALUE_SET_TABLE, loaded_rule

COLUMNS = ["value_set", "system", "code", "display"]
PAGE = 1000


class TerminologyError(ValueError):
    """A value set cannot be expanded, or the data system does not hold the value sets that a contract needs."""


def value_sets(contract: dict) -> list[str]:
    """The canonical URLs of the value sets that a contract checks codes against, in order."""
    out: list[str] = []
    for obj in contract.get("schema") or []:
        for prop in obj.get("properties") or []:
            for d in prop.get("authoritativeDefinitions") or []:
                if d.get("type") == "valueSet" and d.get("url") and d["url"] not in out:
                    out.append(d["url"])
    return out


def read_value_sets(paths: Iterable[str | Path]) -> list[str]:
    out: list[str] = []
    for path in paths:
        for url in value_sets(yaml.safe_load(Path(path).read_text())):
            if url not in out:
                out.append(url)
    return out


@dataclass
class Member:
    value_set: str
    system: str
    code: str
    display: str | None


def _members(entries: list[dict]) -> Iterator[dict]:
    """Every entry of `expansion.contains`, at any depth, that is not abstract (SQL on FHIR, Terminology in SQL)."""
    for e in entries:
        if not e.get("abstract"):
            yield e
        yield from _members(e.get("contains") or [])


class TerminologyServer:
    def __init__(self, url: str, client: httpx.Client | None = None):
        self.url = url.rstrip("/")
        self.client = client or httpx.Client(timeout=120, follow_redirects=True)

    def _page(self, url: str, offset: int) -> dict:
        try:
            r = self.client.get(f"{self.url}/ValueSet/$expand", params={"url": url, "offset": offset, "count": PAGE},
                                headers={"Accept": "application/fhir+json"})
        except httpx.HTTPError as e:
            raise TerminologyError(f"{url}: the terminology server cannot be reached: {e}") from e
        if r.status_code != 200:
            raise TerminologyError(f"{url}: the terminology server answered {r.status_code}: {_issue(r)}")
        body = r.json()
        if body.get("resourceType") != "ValueSet" or "expansion" not in body:
            raise TerminologyError(f"{url}: the terminology server did not return an expansion")
        return body

    def expand(self, url: str) -> list[Member]:
        """Every member of the value set, across the pages of its expansion.

        The canonical URL goes to the server as the template gives it, with its version when it has one (section 12.4).
        """
        entries: list[dict] = []
        while True:
            offset = len(entries)
            body = self._page(url, offset)
            expansion = body["expansion"]
            if expansion.get("offset", 0) != offset:
                raise TerminologyError(f"{url}: the terminology server does not page the expansion from offset {offset}")
            page = expansion.get("contains") or []
            entries.extend(page)
            total = expansion.get("total")
            # A server can leave the total out of a large expansion: then a page shorter than asked is the last one.
            if (total is not None and len(entries) >= total) or (total is None and len(page) < PAGE):
                break
            if not page:
                raise TerminologyError(f"{url}: the expansion stops at {len(entries)} of its {total} codes")
        members: dict[tuple, Member] = {}
        for e in _members(entries):
            if not e.get("system") or not e.get("code"):
                raise TerminologyError(f"{url}: an entry of the expansion has no system or no code")
            # A code listed under two versions of its code system is one member: openEHR codes have no version.
            members.setdefault((e["system"], e["code"]), Member(url, e["system"], e["code"], e.get("display")))
        return list(members.values())


def _issue(r: httpx.Response) -> str:
    try:
        body = r.json()
        return "; ".join(i.get("diagnostics") or (i.get("details") or {}).get("text") or i.get("code", "")
                         for i in body.get("issue", [])) or r.reason_phrase
    except ValueError:
        return r.text[:200] or r.reason_phrase


def expand_all(server: TerminologyServer, urls: list[str]) -> list[Member]:
    """The members of every value set. Fails, naming each one, when any value set cannot be expanded."""
    members, errors = [], []
    for url in urls:
        try:
            members.extend(server.expand(url))
        except TerminologyError as e:
            errors.append(str(e))
    if errors:
        raise TerminologyError("\n".join(errors))
    return members


def write_csv(members: list[Member], path: str | Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(COLUMNS)
        for m in members:
            w.writerow([m.value_set, m.system, m.code, m.display or ""])


# Pinning (section 12.4) ---------------------------------------------------------------------

def pin(contract: dict, members: list[Member]) -> list[str]:
    """Pins the number of codes of each value set of the contract, from `members`, and returns the value sets pinned.

    The numbers go into the rule value_set_member_loaded, which is written again to check that the table holds that many
    distinct (system, code) pairs of each value set. The rule is plain SQL, so any tool that runs the contract checks it.
    """
    urls = value_sets(contract)
    table = next((o for o in contract.get("schema") or [] if o.get("name") == VALUE_SET_TABLE), None)
    if not urls or table is None:
        return []
    by_url: dict[str, set[tuple[str, str]]] = {u: set() for u in urls}
    for m in members:
        if m.value_set in by_url:
            by_url[m.value_set].add((m.system, m.code))
    empty = [u for u, pairs in by_url.items() if not pairs]
    if empty:
        raise TerminologyError(f"no codes to pin for these value sets: {', '.join(empty)}")
    rule = loaded_rule(urls, {u: len(pairs) for u, pairs in by_url.items()})
    for q in table.get("quality") or []:
        if q.get("id") == rule.id:
            q["description"], q["query"] = rule.description, rule.query
    return urls


# Loading (section 8.4) ----------------------------------------------------------------------

def _arrow_schema():
    import pyarrow as pa

    return pa.schema([(c, pa.string()) for c in COLUMNS])


def _ibis_schema():
    import ibis

    required = {"value_set", "system", "code"}
    return ibis.schema({c: "!string" if c in required else "string" for c in COLUMNS})


def read_csv(path: str | Path):
    """The rows of a file written by `write_csv`, as an Arrow table. Empty fields are null."""
    import pyarrow as pa
    from pyarrow import csv as pacsv

    with open(path, newline="", encoding="utf-8") as f:
        header = next(csv.reader(f), [])
    if header != COLUMNS:
        raise TerminologyError(f"{path}: the columns must be {', '.join(COLUMNS)}; they are {', '.join(header)}")
    schema = _arrow_schema()
    table = pacsv.read_csv(path, convert_options=pacsv.ConvertOptions(
        column_types=schema, strings_can_be_null=True, null_values=[""]))
    for c in ("value_set", "system", "code"):
        if table[c].null_count:
            raise TerminologyError(f"{path}: {table[c].null_count} rows have no {c}")
    return table.select(COLUMNS).cast(schema)


def load(backend, rows) -> list[str]:
    """Loads the rows into the table value_set_member, and returns the value sets they hold.

    The table is created when it is missing. The rows of each value set in `rows` replace that value set's rows
    in the table, and the other value sets stay, so one table serves every contract. Ibis has no portable way to
    delete rows, so the DELETE is written by sqlglot in the database's own dialect. The delete and the insert are
    not one transaction: when the insert fails, those value sets have no rows, and a test stops (section 12.4).
    """
    import ibis
    import sqlglot.expressions as sge

    urls = sorted(set(rows["value_set"].to_pylist()))
    if VALUE_SET_TABLE not in backend.list_tables():
        backend.create_table(VALUE_SET_TABLE, schema=_ibis_schema())
    elif urls:
        where = sge.column("value_set", quoted=True).isin(*[sge.convert(u) for u in urls])
        backend.raw_sql(sge.delete(sge.table_(VALUE_SET_TABLE, quoted=True), where=where).sql(dialect=backend.dialect))
    if rows.num_rows:
        backend.insert(VALUE_SET_TABLE, ibis.memtable(rows))
    return urls


# The statement that makes a lookup in value_set_member fast, for each kind of engine (section 12.4). Ibis has no
# portable index, so the load only says what to run; it does not run it, because indexes are the choice of the place
# that holds the data (section 8.4).
_INDEX = f"CREATE INDEX value_set_member_lookup ON {VALUE_SET_TABLE} (value_set, system, code)"
_CLUSTER = f"ALTER TABLE {VALUE_SET_TABLE} CLUSTER BY (value_set)"
INDEX_HINTS = {
    "postgres": _INDEX.replace("CREATE INDEX", "CREATE INDEX IF NOT EXISTS"),
    "mysql": _INDEX,
    "mssql": _INDEX,
    "oracle": _INDEX,
    "snowflake": _CLUSTER,
    "databricks": _CLUSTER,
    "bigquery": f"CREATE OR REPLACE TABLE {VALUE_SET_TABLE} CLUSTER BY value_set AS SELECT * FROM {VALUE_SET_TABLE}",
}


def index_hint(backend) -> str | None:
    """What to run once so that the rules of section 12.4 find a value set's codes without reading the whole table."""
    name = getattr(backend, "name", "")
    if name == "duckdb":
        return None  # DuckDB skips blocks by their minimum and maximum; an index does not speed up its joins
    statement = INDEX_HINTS.get(name)
    if statement:
        return f"To make the checks fast, run once on {name}:\n  {statement};"
    return f"To make the checks fast, index, sort or cluster {VALUE_SET_TABLE} on value_set, system and code."
