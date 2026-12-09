"""The codes of the FHIR value sets that a contract checks codes against (section 12.4).

A contract names each value set by its canonical URL. This module expands them from a FHIR
terminology server, with the `$expand` operation, and writes their members as a CSV file in the
shape of the `value_set_member` table. It can also load that file into the table, through Ibis, in
any SQL database that the Data Contract CLI connects to (section 8.4).
"""

from __future__ import annotations

import csv
import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

import httpx
import yaml

from .compile import VALUE_SET_TABLE, loaded_rule

COLUMNS = ["value_set", "system", "version", "code", "display"]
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
    version: str | None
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
            key = (e["system"], e.get("version"), e["code"])
            members.setdefault(key, Member(url, e["system"], e.get("version"), e["code"], e.get("display")))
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
            w.writerow([m.value_set, m.system, m.version or "", m.code, m.display or ""])


# Pinning (section 12.4) ---------------------------------------------------------------------

PIN = "valueSetExpansions"


def fingerprint(pairs: Iterable[tuple[str, str]]) -> tuple[int, str]:
    """The number of distinct (system, code) pairs, and the SHA-256 of them, one `system TAB code LF` line each,
    in UTF-8, sorted by Unicode code point. A code and a system URI hold no tab or line feed, so the lines are
    unambiguous; display and version are left out, because membership does not depend on them."""
    unique = sorted(set(pairs))
    h = hashlib.sha256()
    for system, code in unique:
        h.update(f"{system}\t{code}\n".encode())
    return len(unique), h.hexdigest()


def _member_table(contract: dict) -> dict | None:
    return next((o for o in contract.get("schema") or [] if o.get("name") == VALUE_SET_TABLE), None)


def pins(contract: dict) -> dict[str, dict]:
    """The pinned expansion of each value set of the contract: {url: {"codes": n, "sha256": hex}}."""
    table = _member_table(contract) or {}
    for p in table.get("customProperties") or []:
        if p.get("property") == PIN:
            return {e["url"]: e for e in p.get("value") or []}
    return {}


def pin(contract: dict, members: list[Member]) -> list[str]:
    """Pins the expansion of each value set of the contract, from `members`, and returns the value sets pinned.

    The pins go into the contract as a custom property of the table value_set_member, which tools that do not know
    it carry along. The rule value_set_member_loaded is written again to check the number of codes of each value set.
    """
    urls = value_sets(contract)
    table = _member_table(contract)
    if not urls or table is None:
        return []
    by_url: dict[str, list[tuple[str, str]]] = {u: [] for u in urls}
    for m in members:
        if m.value_set in by_url:
            by_url[m.value_set].append((m.system, m.code))
    empty = [u for u, pairs in by_url.items() if not pairs]
    if empty:
        raise TerminologyError(f"no codes to pin for these value sets: {', '.join(empty)}")
    entries = []
    for u in urls:
        codes, digest = fingerprint(by_url[u])
        entries.append({"url": u, "codes": codes, "sha256": digest})
    others = [p for p in table.get("customProperties") or [] if p.get("property") != PIN]
    table["customProperties"] = others + [{"property": PIN, "value": entries}]
    rule = loaded_rule(urls, {e["url"]: e["codes"] for e in entries})
    for q in table.get("quality") or []:
        if q.get("id") == rule.id:
            q["description"], q["query"] = rule.description, rule.query
    return urls


def check_loaded(contract: dict, backend) -> None:
    """Fails when the data system does not hold exactly the pinned codes of every value set of the contract."""
    needed = value_sets(contract)
    if not needed:
        return
    pinned = pins(contract)
    unpinned = [u for u in needed if u not in pinned]
    if unpinned:
        raise TerminologyError(
            f"the contract does not pin the codes of these value sets: {', '.join(unpinned)}. Run `ehrsql value-sets "
            "expand` on the contract, which pins them in it, and publish the contract with the file it writes.")
    how = f"Expand them with `ehrsql value-sets expand`, and load the file into the table {VALUE_SET_TABLE} with `ehrsql value-sets load`."
    if VALUE_SET_TABLE not in backend.list_tables():
        raise TerminologyError(f"the contract checks codes against value sets, and there is no table "
                               f"{VALUE_SET_TABLE}. {how}")
    t = backend.table(VALUE_SET_TABLE)
    found = {r["value_set"] for r in t.filter(t.value_set.isin(needed)).select("value_set").distinct()
             .to_pyarrow().to_pylist()}
    missing = [u for u in needed if u not in found]
    if missing:
        raise TerminologyError(f"the table {VALUE_SET_TABLE} has no codes of these value sets: "
                               f"{', '.join(missing)}. {how}")
    rows = t.filter(t.value_set.isin(needed)).select("value_set", "system", "code").distinct().to_pyarrow().to_pylist()
    loaded: dict[str, list[tuple[str, str]]] = {u: [] for u in needed}
    for r in rows:
        loaded[r["value_set"]].append((r["system"], r["code"]))
    changed = []
    for u in needed:
        codes, digest = fingerprint(loaded[u])
        if (codes, digest) != (pinned[u]["codes"], pinned[u]["sha256"]):
            changed.append(f"{u} ({codes} codes; the contract pins {pinned[u]['codes']})")
    if changed:
        raise TerminologyError(
            f"the table {VALUE_SET_TABLE} does not hold the codes that the contract pins for these value sets: "
            f"{'; '.join(changed)}. Load the file that was published with the contract, with "
            "`ehrsql value-sets load`, and do not change its rows.")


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
