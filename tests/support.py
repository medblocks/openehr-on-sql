"""Helpers for the tests: tables in DuckDB, and rows that conform to a contract."""

from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

import duckdb

from openehr_on_sql.compile import compile_template
from openehr_on_sql.model import Binding, Contract, Group, Table
from dataclasses import replace

from openehr_on_sql.opt import CObject, Interval, read_template

TEMPLATES = Path(__file__).parent / "templates"
NAMES = ["blood_pressure", "growth_chart", "news2", "kds_diagnose", "medication_order",
         "international_patient_summary", "treat_registry", "covid19_infection_report", "ccta_report",
         "molecular_pathology", "breast_tumour_size", "ereferral", "admin_test", "procedure"]

DUCKDB_TYPES = {
    "string": "VARCHAR",
    "number": "DOUBLE",
    "boolean": "BOOLEAN",
    "date": "DATE",
    "timestamp": "TIMESTAMPTZ",
    "time": "TIMETZ",
}

TZ = dt.timezone(dt.timedelta(hours=1))

# A unit for each openEHR property code that the test templates give without units.
PROPERTY_UNITS = {"119": "mg/mL", "124": "kg", "122": "m", "128": "s", "382": "mg", "380": "1"}

# The one code that the sample data takes from each FHIR value set (section 12.4).
MEMBER = {"system": "http://snomed.info/sct", "code": "24484000", "display": "Severe"}


# The test templates that are not contract templates, and what the compiler refuses in each (section 8.1).
REFUSED = {
    "international_patient_summary": [
        "items[openEHR-EHR-CLUSTER.laboratory_test_analyte.v1]/items[at0001]: the element allows any data type"],
    "treat_registry": [
        "items[openEHR-EHR-OBSERVATION.lab_test.v1]/data[at0001]/events[at0002]/data[at0003]/items[at0078]: "
        "the element allows any data type",
        "items[openEHR-EHR-EVALUATION.medication_safety_event.v1]/data[at0001]/items[at0002]/value: "
        "the referenceSetUri 'terminology:SafetyEventType' does not have the form"],
    "molecular_pathology": [
        "items[openEHR-EHR-CLUSTER.reference_sequence.v1]/items[at0020]/value: "
        "the referenceSetUri 'terminology://www.hgvs.org/mutnomen/refseq.html#standard' does not have the form"],
    "ereferral": [
        "items[openEHR-EHR-OBSERVATION.lab_test.v1]/data[at0001]/events[at0002]/data[at0003]/items[at0078]: "
        "the element allows any data type"],
}

_NS = "{http://schemas.openehr.org/v1}"


def template_xml(name: str) -> bytes:
    """The template. A template in REFUSED loses what the compiler refuses in it: the optional elements that allow
    any data type, and the bindings to reference sets that are not FHIR value sets. The rest of it still tests the rest of the
    specification, and its compositions still conform to the template the CDR holds."""
    from lxml import etree

    xml = (TEMPLATES / f"{name}.opt").read_bytes()
    if name not in REFUSED:
        return xml
    doc = etree.fromstring(xml)
    for node in list(doc.iter(f"{_NS}children")):
        if node.findtext(f"{_NS}rm_type_name") == "ELEMENT" and not any(
                a.findtext(f"{_NS}rm_attribute_name") == "value" and a.find(f"{_NS}children") is not None
                for a in node.findall(f"{_NS}attributes")):
            assert node.findtext(f"{_NS}occurrences/{_NS}lower") == "0", "only an optional element can be left out"
            node.getparent().remove(node)
    for uri in list(doc.iter(f"{_NS}referenceSetUri")):
        if not uri.text.startswith("terminology://fhir.hl7.org/"):
            reference = uri.getparent()  # a C_CODE_REFERENCE must have its referenceSetUri: the code is left open
            reference.getparent().remove(reference)
    return etree.tostring(doc)


def compile_xml(xml: bytes) -> Contract:
    import tempfile

    with tempfile.NamedTemporaryFile(suffix=".opt") as f:
        f.write(xml)
        f.flush()
        return compile_template(read_template(f.name))


def contract_for(name: str) -> Contract:
    return compile_xml(template_xml(name))


def create_tables(con: duckdb.DuckDBPyConnection, contract: Contract) -> None:
    for t in contract.tables:
        cols = []
        for c in t.columns:
            if c.logical_type == "integer":
                typ = "BIGINT" if c.options.get("format") == "i64" else "INTEGER"
            else:
                typ = DUCKDB_TYPES[c.logical_type]
            cols.append(f'"{c.name}" {typ}')
        con.execute(f'CREATE OR REPLACE TABLE "{t.name}" ({", ".join(cols)})')


def insert(con: duckdb.DuckDBPyConnection, contract: Contract, rows: dict[str, list[dict]]) -> None:
    for t in contract.tables:
        names = [c.name for c in t.columns]
        for row in rows.get(t.name, []):
            con.execute(
                f'INSERT INTO "{t.name}" ({", ".join(chr(34) + n + chr(34) for n in names)}) VALUES ({", ".join("?" for _ in names)})',
                [row.get(n) for n in names],
            )


# Sample rows ------------------------------------------------------------------


def _text_of(element, code: str, terminology: str) -> str:
    root = element if element.is_root else element.root
    if terminology == "local":
        return root.terms.get(code, {}).get("text") or code
    return root.terms.get(f"{terminology}::{code}", {}).get("text") or f"Term {code}"


def _in_range(interval, default: float = 1) -> float:
    if interval is None:
        return default
    lo, hi = interval.lower, interval.upper
    if lo is not None and hi is not None:
        return (float(lo) + float(hi)) / 2 if not (interval.lower_included and lo == hi) else float(lo)
    if lo is not None:
        return float(lo) + (0 if interval.lower_included else 1)
    if hi is not None:
        return min(default, float(hi) - (0 if interval.upper_included else 1))
    return default


def group_values(t: Table, element, g: Group) -> dict:
    c, v = g.columns, g.constraint
    col = t.column
    kind = g.rm_type
    if kind == "DV_INTERVAL":
        # Both bounds the same value of the bound type: an interval of one point, which every rule allows.
        out = {}
        for b in ("lower", "upper"):
            bound = g.bounds.get(b) or CObject("C_COMPLEX_OBJECT", g.inner, "", Interval(1, 1), parent=v, root=v.root)
            cols = {role[len(b) + 1:]: name for role, name in c.items() if role.startswith(f"{b}_")}
            out.update(group_values(t, element, replace(g, rm_type=g.inner, columns=cols, constraint=bound, inner=None)))
        if g.inner == "DV_DURATION":
            # Durations are not ordered by a rule (section 10.4): one value that both bounds allow, so lower <= upper.
            names = [c["lower_value"], c["upper_value"]]
            patterns = [col(n).options.get("pattern") for n in names]
            d = next(d for d in ("PT1H", "P1D", "PT1S") if all(not p or re.match(p, d) for p in patterns))
            out.update(dict.fromkeys(names, d))
        return out
    if kind in ("DV_CODED_TEXT",):
        if g.codes is not None:
            return {c["value"]: next(iter(g.codes))}
        if g.value_set:
            return {c["value"]: MEMBER["display"], c["code_string"]: MEMBER["code"], c["terminology_id"]: MEMBER["system"]}
        phrase = next((d for d in v.children("defining_code") if d.kind == "C_CODE_PHRASE"), None)
        term = phrase.terminology if phrase and phrase.terminology else "SNOMED-CT"
        code = phrase.codes[0] if phrase and phrase.codes else "12345"
        return {c["value"]: _text_of(element, code, term), c["code_string"]: code, c["terminology_id"]: term}
    if kind in ("DV_ORDINAL", "DV_SCALE"):
        o = v.ordinals[0]
        out = {c["value"]: o.value, c["symbol"]: _text_of(v, o.code, o.terminology)}
        if "symbol_code_string" in c:
            out.update({c["symbol_code_string"]: o.code, c["symbol_terminology_id"]: o.terminology})
        return out
    if kind == "DV_TEXT":
        return {c["value"]: (col(c["value"]).valid_values or ["Some text"])[0]}
    if kind == "DV_QUANTITY":
        q = v.quantity[0] if v.quantity else None
        out = {c["magnitude"]: round(_in_range(q.magnitude if q else None), 1)}
        if "units" in c:
            # A template that gives only the property: a unit of that property (openEHR terminology).
            out[c["units"]] = q.units if q else PROPERTY_UNITS.get(v.quantity_property, "1")
        return out
    if kind == "DV_COUNT":
        rng = next((m.primitive.get("range") for m in v.children("magnitude") if m.primitive), None)
        return {c["magnitude"]: int(_in_range(rng))}
    if kind == "DV_PROPORTION":
        types = col(c["type"]).valid_values if "type" in c else None
        from openehr_on_sql.compile import _proportion_types
        ptype = (types or _proportion_types(v) or [2])[0]
        out = {c["numerator"]: 1.0 if ptype == 1 else 50.0, c["denominator"]: 1.0 if ptype == 1 else 100.0}
        if "type" in c:
            out[c["type"]] = ptype
        return out
    if kind in ("DV_DATE", "DV_DATE_TIME", "DV_TIME") and col(c["value"]).logical_type == "string":
        # A partial value (section 10.3): the most complete one that the template allows.
        pattern = col(c["value"]).options["pattern"]
        return {c["value"]: next(x for x in ("2026-03-01T09:30:00+01:00", "2026-03-01T09:30+01:00", "2026-03-01T09+01:00",
                                             "2026-03-01", "2026-03", "2026", "09:30:00+01:00", "09:30+01:00", "09+01:00")
                                 if re.match(pattern, x))}
    if kind == "DV_DATE":
        return {c["value"]: dt.date(2026, 3, 1)}
    if kind == "DV_DATE_TIME":
        return {c["value"]: dt.datetime(2026, 3, 1, 9, 30, tzinfo=TZ)}
    if kind == "DV_TIME":
        return {c["value"]: dt.time(9, 30, tzinfo=TZ)}
    if kind == "DV_DURATION":
        pattern = col(c["value"]).options.get("pattern")
        return {c["value"]: next(d for d in ("PT1H", "P1D", "PT1S") if not pattern or re.match(pattern, d))}
    if kind == "DV_BOOLEAN":
        return {c["value"]: True}
    if kind == "DV_IDENTIFIER":
        return {c["id"]: "ID-1", c["issuer"]: "Issuer", c["assigner"]: "Assigner", c["type"]: "Type"}
    if kind == "DV_EHR_URI":
        return {c["value"]: "ehr://7d44b88c-4199-4bad-97dc-d78268e01398/"}
    if kind == "DV_URI":
        return {c["value"]: "https://example.org/x"}
    if kind == "DV_PARSABLE":
        return {c["value"]: "text", c["formalism"]: "text/plain"}
    if kind == "DV_MULTIMEDIA":
        media = (col(c["media_type_code_string"]).valid_values or ["text/plain"])[0]
        return {c["uri"]: "https://example.org/x.txt", c["media_type_code_string"]: media, c["size"]: 10,
                c["alternate_text"]: "x"}
    return {}


def _bindings(t: Table) -> list[Binding]:
    seen, out = set(), []
    for b in t.bindings.values():
        if id(b) not in seen:
            seen.add(id(b))
            out.append(b)
    return out


def fill(t: Table, row: dict, k: int = 0) -> dict:
    """A row of the table. Composition k uses the k-th type of an element that allows more than one."""
    for b in _bindings(t):
        row.update(group_values(t, b.element, b.groups[k % len(b.groups)]))
    for column in t.name_columns.values():
        # The last name the template allows, so that the export cannot pass by using the first (section 9.7).
        row[column] = t.column(column).valid_values[-1]
    for upper, children in t.exclusive:
        # The cardinality of an attribute: only the first objects it allows have a value (section 9.2). The
        # tables below the others get no rows.
        for cols, below in [x for x in children if any(row.get(c) is not None for c in x[0])][upper:]:
            for c in cols:
                row[c] = None
            row.setdefault("__no_rows", set()).update(below)
    return row


def sample_rows(contract: Contract, compositions: int = 2) -> dict[str, list[dict]]:
    rows: dict[str, list[dict]] = {t.name: [] for t in contract.tables}
    ehr_id = "7d44b88c-4199-4bad-97dc-d78268e01398"
    rows["ehr"].append({"ehr_id": ehr_id, "subject_id": "1001", "subject_namespace": "hospital_mrn"})
    counter = [0]

    def new_id(prefix: str) -> str:
        counter[0] += 1
        return f"{prefix}-{counter[0]}"

    def below(t: Table, parent_id: str, skip: set[str] = frozenset(), k: int = 0) -> None:
        for child in contract.children_of(t):
            if child.name in skip:
                continue
            n = 1 if child.unique_parent else 2
            for i in range(n):
                row = {"id": new_id(child.name), child.parent_column: parent_id}
                if child.position_column:
                    row[child.position_column] = i
                rows[child.name].append(fill(child, row, k))
                below(child, row["id"], row.pop("__no_rows", set()), k)

    if contract.value_sets:
        rows["value_set_member"] = [dict(MEMBER, value_set=url)
                                    for url in contract.value_sets]
    comp_table = contract.table("composition")
    for k in range(compositions):
        cid = new_id("composition")
        row = {"id": cid, "ehr_id": ehr_id, "start_time": dt.datetime(2026, 3, 1 + k, 9, 0, tzinfo=TZ),
               "end_time": None, "composer_name": "Dr. Example"}
        rows["composition"].append(fill(comp_table, row, k))
        for entry in contract.children_of(comp_table):
            if entry.rm_type == "CLUSTER":
                r = fill(entry, {"id": new_id(entry.name), "composition_id": cid}, k)
                rows[entry.name].append(r)
                below(entry, r["id"], r.pop("__no_rows", set()), k)
                continue
            events = [e for e in entry.events] or [None]
            for i, ev in enumerate(events):
                r = {"id": new_id(entry.name), "composition_id": cid}
                if entry.position_column:
                    r[entry.position_column] = i
                if entry.time_column:  # an event's time, or an action's (sections 9.9 and 9.13)
                    r[entry.time_column] = dt.datetime(2026, 3, 1 + k, 9, 5 + i, tzinfo=TZ)
                if entry.event_column and i != entry.default_event:
                    # The generic event leaves the column empty (section 9.9).
                    r[entry.event_column] = entry.column(entry.event_column).valid_values[i]
                target = ev
                if ev is not None and ev.kind == "ARCHETYPE_INTERNAL_REF":
                    target = contract.template.resolve(ev)
                if target is not None and target.rm_type == "INTERVAL_EVENT":
                    from openehr_on_sql.compile import fixed_width
                    if not fixed_width(target):
                        r[entry.width_column] = "PT1H"
                rows[entry.name].append(fill(entry, r, k))
                below(entry, r["id"], r.pop("__no_rows", set()), k)
    return rows
