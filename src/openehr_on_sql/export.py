"""Build EHR_STATUS and COMPOSITION objects from conforming rows, and commit them to a CDR (section 16)."""

from __future__ import annotations

import datetime as dt
import decimal
import json
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Iterator, Protocol

import httpx

from .compile import fixed_width, ism_step, math_function
from .model import Binding, Contract, Group, Table
from .opt import CObject
from .terms import rubric

RM_VERSION = "1.1.0"


# Reading rows --------------------------------------------------------------


class Source(Protocol):
    def rows(self, table: str, where: str | None = None, value: object = None,
             order: list[str] | str | None = None) -> list[dict]: ...


def _order(order: list[str] | str | None) -> list[str]:
    return [order] if isinstance(order, str) else list(order or [])


class IbisSource:
    """Rows read through an Ibis backend, from any engine that Ibis and the Data Contract CLI support."""

    def __init__(self, backend):
        self.backend = backend

    def rows(self, table, where=None, value=None, order=None):
        t = self.backend.table(table)
        if where:
            t = t.filter(t[where] == value)
        if order:
            t = t.order_by([t[o] for o in _order(order)])
        return t.to_pyarrow().to_pylist()


# Values ----------------------------------------------------------------------


def _plain(v):
    if isinstance(v, decimal.Decimal):
        return int(v) if v == v.to_integral_value() else float(v)
    return v


def _iso(v) -> str:
    if isinstance(v, dt.datetime) and v.tzinfo is not None:
        # Engines keep the instant of a timestamp, not the offset it was written with (section 16.3).
        return v.astimezone(dt.timezone.utc).isoformat()
    if isinstance(v, (dt.datetime, dt.date, dt.time)):
        return v.isoformat()
    return str(v)


def _text(value: str) -> dict:
    return {"_type": "DV_TEXT", "value": value}


def _code(terminology: str, code: str) -> dict:
    return {"terminology_id": {"value": terminology}, "code_string": code}


def _coded(text: str, terminology: str, code: str) -> dict:
    return {"_type": "DV_CODED_TEXT", "value": text, "defining_code": _code(terminology, str(code))}


def action_archetype_id(activity: CObject) -> str:
    """The pattern of the ACTIONs that carry out an activity: the template's, else any ACTION (section 9.11)."""
    for c in activity.children("action_archetype_id"):
        p = c.primitive or {}
        if p.get("pattern"):
            return f"/{p['pattern']}/"
        if p.get("list"):
            return f"/{p['list'][0]}/"
    return "/.*/"


def is_terminal(state) -> bool:
    """DV_STATE.is_terminal: the value the template fixes, else false (section 12.5)."""
    for c in (state.children("is_terminal") if state is not None else []):
        for v in c.children("value") or [c]:
            p = v.primitive or {}
            if p.get("type") == "C_BOOLEAN" and p.get("true_valid") != p.get("false_valid"):
                return bool(p.get("true_valid"))
    return False


def _value(g: Group, row: dict, prefix: str = "") -> dict | None:
    """The data value of one group of columns, or None when the group is empty."""
    c = {role[len(prefix):]: name for role, name in g.columns.items() if role.startswith(prefix)}
    fixed = g.fixed if not prefix else {}

    def get(role: str):
        """A column of the group, or the value that the template fixes for it (section 12.1)."""
        if role in c:
            return _plain(row.get(c[role]))
        return fixed.get(role)

    kind = g.rm_type if not prefix else g.inner
    first = get(next(iter(c)))
    if first is None and kind != "DV_IDENTIFIER":
        return None
    match kind:
        case "DV_TEXT":
            return _text(first)
        case "DV_CODED_TEXT":
            if g.codes is not None and not prefix:
                # A local code held by its text (sections 12.1 and 12.2). Text that is not a code of the list is a DV_TEXT,
                # which only an element that allows text as well can hold.
                code = g.codes.get(first)
                return _coded(first, "local", code) if code is not None else _text(first)
            if get("code_string") is None:
                return _text(get("value"))  # text that may be coded (section 12.2)
            return _coded(get("value"), get("terminology_id"), get("code_string"))
        case "DV_ORDINAL" | "DV_SCALE":
            symbol = get("symbol")
            code = g.codes[symbol] if g.codes is not None and not prefix else get("symbol_code_string")
            return {"_type": kind, "value": first,
                    "symbol": _coded(symbol, get("symbol_terminology_id"), code)}
        case "DV_QUANTITY":
            return {"_type": "DV_QUANTITY", "magnitude": float(first), "units": get("units")}
        case "DV_COUNT":
            return {"_type": "DV_COUNT", "magnitude": int(first)}
        case "DV_PROPORTION":
            from .compile import _proportion_types

            ptype = get("type") if "type" in c else (_proportion_types(g.constraint) or [0])[0]
            out = {"_type": "DV_PROPORTION", "numerator": float(first), "denominator": float(get("denominator")),
                   "type": int(ptype)}
            if int(ptype) in (3, 4):
                out["precision"] = 0
            return out
        case "DV_DATE" | "DV_DATE_TIME" | "DV_TIME" | "DV_DURATION":
            return {"_type": kind, "value": _iso(first)}
        case "DV_BOOLEAN":
            return {"_type": "DV_BOOLEAN", "value": bool(first)}
        case "DV_IDENTIFIER":
            if get("id") is None:
                return None
            out = {"_type": "DV_IDENTIFIER", "id": get("id")}
            for role in ("issuer", "assigner", "type"):
                if get(role) is not None:
                    out[role] = get(role)
            return out
        case "DV_URI" | "DV_EHR_URI":
            return {"_type": kind, "value": first}
        case "DV_PARSABLE":
            return {"_type": "DV_PARSABLE", "value": first, "formalism": get("formalism")}
        case "DV_MULTIMEDIA":
            out = {"_type": "DV_MULTIMEDIA", "uri": {"_type": "DV_URI", "value": first},
                   "media_type": _code("IANA_media-types", get("media_type_code_string")), "size": int(get("size"))}
            if get("alternate_text") is not None:
                out["alternate_text"] = get("alternate_text")
            return out
        case "DV_STATE":
            coded = _value(replace(g, rm_type="DV_CODED_TEXT", state=None), row, prefix)
            return {"_type": "DV_STATE", "value": coded, "is_terminal": is_terminal(g.state)}
        case "DV_INTERVAL":
            lower = _value(g, row, "lower_")
            upper = _value(g, row, "upper_")
            if lower is None and upper is None:
                return None
            # The generic parameter is not part of the type name in canonical JSON; FerroEHR refuses it.
            out = {"_type": "DV_INTERVAL"}
            if lower is not None:
                out["lower"] = lower
            if upper is not None:
                out["upper"] = upper
            out.update({"lower_included": lower is not None, "upper_included": upper is not None,
                        "lower_unbounded": lower is None, "upper_unbounded": upper is None})
            return out
    return None


# Building a composition -----------------------------------------------------


@dataclass
class Settings:
    language: str = "en"
    territory: str = "US"


@dataclass
class Builder:
    contract: Contract
    source: Source
    settings: Settings = field(default_factory=Settings)

    @property
    def template(self):
        return self.contract.template

    def _name(self, node: CObject, table: Table | None, row: dict | None) -> dict:
        """The node's name: a coded text when the template codes it, from the row when it is a choice (section 9.7)."""
        coded = node.name_codes()
        if coded is None:
            return _text(node.name)
        by_text, code = coded
        if code is None:
            column = table.name_columns.get(id(node)) if table is not None else None
            text = row.get(column) if column and row is not None else None
            code = by_text.get(text) if text is not None else next(iter(by_text.values()))
        return _coded(node.root_terms(code), "local", code)

    def _locatable(self, node: CObject, rm_type: str | None = None, table: Table | None = None,
                   row: dict | None = None) -> dict:
        out = {"_type": rm_type or node.rm_type, "name": self._name(node, table, row),
               "archetype_node_id": node.archetype_node_id}
        if node.archetype_id:
            out["archetype_details"] = {"archetype_id": {"value": node.archetype_id}, "rm_version": RM_VERSION}
        return out

    def _resolve(self, node: CObject) -> CObject | None:
        if node.kind == "ARCHETYPE_INTERNAL_REF":
            return self.template.resolve(node)
        return node

    def _children_rows(self, child: Table, row: dict) -> list[dict]:
        """The rows below a row: in the order of the position column, else of the time of an event, else of the key."""
        if child.position_column:
            order = [child.position_column]
        elif child.time_column and child.single_entry:
            order = [child.time_column, "id"]
        else:
            order = ["id"]
        return self.source.rows(child.name, child.parent_column, row["id"], order)

    def _items(self, node: CObject, table: Table, row: dict) -> list[dict]:
        items = []
        for attr in node.attributes:
            if attr.name not in ("items", "item"):
                continue
            for child in attr.children:
                if child.kind == "ARCHETYPE_SLOT":
                    continue
                child = self._resolve(child)
                if child is None:
                    continue
                items.extend(self._item(child, table, row))
        return items

    def _item(self, node: CObject, table: Table, row: dict) -> list[dict]:
        below = table.children.get(id(node))
        if below is not None:
            out = []
            for r in self._children_rows(below, row):
                if node.rm_type == "CLUSTER":
                    c = self._cluster(below.node, below, r)
                    if c:
                        out.append(c)
                else:
                    e = self._element(below.node, next(iter(below.bindings.values()), None), r, below)
                    if e:
                        out.append(e)
            return out
        if node.rm_type == "CLUSTER":
            c = self._cluster(node, table, row)
            return [c] if c else []
        if node.rm_type == "ELEMENT":
            e = self._element(node, table.bindings.get(id(node)), row, table)
            return [e] if e else []
        return []

    def _cluster(self, node: CObject, table: Table, row: dict) -> dict | None:
        items = self._items(node, table, row)
        if not items:
            return None
        out = self._locatable(node, table=table, row=row)
        out["items"] = items
        return out

    def _element(self, node: CObject, binding: Binding | None, row: dict, table: Table | None = None) -> dict | None:
        if binding is None:
            return None
        for g in binding.groups:
            value = _value(g, row)
            if value is not None:
                out = self._locatable(node, table=table, row=row)
                out["value"] = value
                return out
        return None

    def _structure(self, node: CObject, table: Table, row: dict, keep: bool) -> dict | None:
        items = self._items(node, table, row)
        if not items and not keep:
            return None
        out = self._locatable(node)
        if node.rm_type == "ITEM_SINGLE":
            if items:
                out["item"] = items[0]
        else:
            out["items"] = items
        return out

    def _entry_header(self, node: CObject) -> dict:
        out = self._locatable(node)
        out["language"] = _code("ISO_639-1", self.settings.language)
        out["encoding"] = _code("IANA_character-sets", "UTF-8")
        out["subject"] = {"_type": "PARTY_SELF"}
        return out

    def _observation(self, node: CObject, table: Table, rows: list[dict]) -> dict:
        out = self._entry_header(node)
        history = node.children("data")[0]
        events = [self._event(table, r) for r in rows]
        hist = self._locatable(history)
        hist["origin"] = min((e["time"] for e in events), key=lambda t: t["value"])
        hist["events"] = events
        out["data"] = hist
        return out

    def _event(self, table: Table, row: dict) -> dict:
        """One event from its row (section 9.9). An empty event column means the template's generic event."""
        index = 0
        if table.event_column:
            names = table.column(table.event_column).valid_values
            value = row[table.event_column]
            index = table.default_event if value is None else names.index(value)
        event = table.events[index]
        target = self._resolve(event)
        kind = target.rm_type if target.rm_type != "EVENT" else "POINT_EVENT"
        ev = self._locatable(target, kind)
        if event.kind == "ARCHETYPE_INTERNAL_REF":
            ev["name"] = _text(table.column(table.event_column).valid_values[index])
        time = {"_type": "DV_DATE_TIME", "value": _iso(row[table.time_column])}
        ev["time"] = time
        for attr in ("data", "state"):
            for s in target.children(attr):
                built = self._structure(s, table, row, keep=attr == "data")
                if built is not None:
                    ev[attr] = built
        if kind == "INTERVAL_EVENT":
            # The template fixes the math function, and the width unless the row has it (section 9.9).
            width = fixed_width(target) or row[table.width_column]
            ev["width"] = {"_type": "DV_DURATION", "value": width}
            code = math_function(target)
            ev["math_function"] = _coded(rubric(code), "openehr", code)
        return ev

    def _entry(self, node: CObject, table: Table, rows: list[dict]) -> dict:
        """One entry from its rows: one row, or for an observation the template allows once, all its events."""
        row = rows[0]
        if node.rm_type == "OBSERVATION":
            out = self._observation(node, table, rows)
        elif node.rm_type == "INSTRUCTION":
            out = self._instruction(node, table, row)
        elif node.rm_type == "ACTION":
            out = self._action(node, table, row)
        else:
            out = self._entry_header(node)
            for s in node.children("data"):
                out["data"] = self._structure(s, table, row, keep=True)
        for s in node.children("protocol"):
            built = self._structure(s, table, row, keep=False)
            if built is not None:
                out["protocol"] = built
        return out

    def _action(self, node: CObject, table: Table, row: dict) -> dict:
        """Section 9.13: an action that was carried out, at the time of its row, in the template's completed step."""
        out = self._entry_header(node)
        out["time"] = {"_type": "DV_DATE_TIME", "value": _iso(row[table.time_column])}
        state, _, careflow = ism_step(node)
        ism = {"_type": "ISM_TRANSITION"}  # PATHABLE, not LOCATABLE: no name and no node id
        ism["current_state"] = _coded(rubric(state), "openehr", state)
        if careflow:
            ism["careflow_step"] = _coded(node.root_terms(careflow), "local", careflow)
        out["ism_transition"] = ism
        for s in node.children("description"):
            out["description"] = self._structure(s, table, row, keep=True)
        return out

    def _instruction(self, node: CObject, table: Table, row: dict) -> dict:
        """Section 9.11: the narrative is the instruction's name, and the row holds at most one activity."""
        out = self._entry_header(node)
        out["narrative"] = _text(node.name)
        activity = table.activity
        if activity is not None:
            for s in activity.children("description"):
                built = self._structure(s, table, row, keep=activity.occurrences.min >= 1)
                if built is not None:
                    a = self._locatable(activity)
                    a["description"] = built
                    a["action_archetype_id"] = action_archetype_id(activity)
                    out["activities"] = [a]
        return out

    def _content(self, item: CObject, comp: Table, row: dict) -> list[dict]:
        if item.rm_type == "SECTION":
            items = []
            for child in item.children("items"):
                items.extend(self._content(child, comp, row))
            if not items:
                return []
            out = self._locatable(item)
            out["items"] = items
            return [out]
        table = comp.children.get(id(item))
        if table is None:
            return []
        rows = self._children_rows(table, row)
        if not rows:
            return []
        if table.single_entry and item.rm_type == "OBSERVATION":
            return [self._entry(item, table, rows)]
        return [self._entry(item, table, [r]) for r in rows]

    def _template_code(self, node: CObject | None, default: str) -> str:
        for dc in (node.children("defining_code") if node else []):
            if dc.codes:
                return dc.codes[0]
        return default

    def composition(self, row: dict) -> dict:
        root = self.template.definition
        comp = self.contract.table("composition")
        out = self._locatable(root)
        out["archetype_details"] = {"archetype_id": {"value": root.archetype_id},
                                    "template_id": {"value": self.template.template_id}, "rm_version": RM_VERSION}
        out["language"] = _code("ISO_639-1", self.settings.language)
        out["territory"] = _code("ISO_3166-1", self.settings.territory)
        category = self._template_code(next(iter(root.children("category")), None), "433")
        out["category"] = _coded(rubric(category), "openehr", category)
        out["composer"] = {"_type": "PARTY_IDENTIFIED", "name": row["composer_name"]}
        context_node = next(iter(root.children("context")), None)
        setting = self._template_code(next(iter(context_node.children("setting")), None) if context_node else None, "238")
        context = {"_type": "EVENT_CONTEXT", "start_time": {"_type": "DV_DATE_TIME", "value": _iso(row["start_time"])}}
        if row.get("end_time") is not None:
            context["end_time"] = {"_type": "DV_DATE_TIME", "value": _iso(row["end_time"])}
        context["setting"] = _coded(rubric(setting), "openehr", setting)
        for other in (context_node.children("other_context") if context_node else []):
            built = self._structure(other, comp, row, keep=False)
            if built is not None:
                context["other_context"] = built
        out["context"] = context
        content = []
        for item in root.children("content"):
            content.extend(self._content(item, comp, row))
        out["content"] = content
        return out


def ehr_status(row: dict) -> dict:
    """Section 16.2."""
    return {
        "_type": "EHR_STATUS",
        "archetype_node_id": "openEHR-EHR-EHR_STATUS.generic.v1",
        "archetype_details": {"archetype_id": {"value": "openEHR-EHR-EHR_STATUS.generic.v1"}, "rm_version": RM_VERSION},
        "name": _text("EHR status"),
        "subject": {
            "_type": "PARTY_SELF",
            "external_ref": {
                "_type": "PARTY_REF",
                "id": {"_type": "GENERIC_ID", "value": row["subject_id"], "scheme": row["subject_namespace"]},
                "namespace": row["subject_namespace"],
                "type": "PERSON",
            },
        },
        "is_queryable": True,
        "is_modifiable": True,
    }


# Committing -------------------------------------------------------------------


@dataclass
class Outcome:
    composition_id: str
    status: str  # committed, skipped or failed
    uid: str | None = None
    detail: str | None = None


class Ledger:
    """The compositions that were committed before, so that a later export skips them."""

    def __init__(self, path: str | Path | None):
        self.path = Path(path) if path else None
        self.entries: dict[str, str] = {}
        if self.path and self.path.exists():
            self.entries = json.loads(self.path.read_text())

    def record(self, composition_id: str, uid: str) -> None:
        self.entries[composition_id] = uid
        if self.path:
            self.path.write_text(json.dumps(self.entries, indent=2, sort_keys=True))


class Cdr:
    def __init__(self, url: str, username: str | None = None, password: str | None = None):
        auth = (username, password) if username else None
        self.http = httpx.Client(base_url=url.rstrip("/"), auth=auth, timeout=60)

    def upload_template(self, xml: bytes) -> None:
        r = self.http.post("/definition/template/adl1.4", content=xml, headers={"Content-Type": "application/xml"})
        if r.status_code not in (200, 201, 204, 409):
            raise RuntimeError(f"the CDR refused the template: {r.status_code} {r.text[:500]}")

    def ensure_ehr(self, row: dict) -> None:
        ehr_id = row["ehr_id"]
        r = self.http.put(f"/ehr/{ehr_id}", json=ehr_status(row),
                          headers={"Prefer": "return=minimal", "Content-Type": "application/json"})
        if r.status_code in (200, 201, 204):
            return
        if r.status_code != 409:
            raise RuntimeError(f"the CDR refused EHR {ehr_id}: {r.status_code} {r.text[:500]}")
        status = self.http.get(f"/ehr/{ehr_id}/ehr_status", headers={"Accept": "application/json"})
        status.raise_for_status()
        ref = status.json().get("subject", {}).get("external_ref") or {}
        if ref.get("id", {}).get("value") != row["subject_id"] or ref.get("namespace") != row["subject_namespace"]:
            raise RuntimeError(f"EHR {ehr_id} exists in the CDR with a different subject")

    def commit(self, ehr_id: str, composition: dict) -> str:
        r = self.http.post(f"/ehr/{ehr_id}/composition", json=composition,
                           headers={"Prefer": "return=minimal", "Content-Type": "application/json"})
        if r.status_code not in (200, 201, 204):
            raise RuntimeError(f"{r.status_code} {r.text[:2000]}")
        etag = r.headers.get("ETag", "").removeprefix("W/").strip('"')
        return etag or r.headers.get("Location", "").rsplit("/", 1)[-1]


def export(contract: Contract, source: Source, cdr: Cdr | None, ledger: Ledger, settings: Settings,
           dry_run: Path | None = None) -> Iterator[Outcome]:
    """Section 16.1: the template, then each EHR, then each composition, recorded in the ledger."""
    builder = Builder(contract, source, settings)
    if cdr is not None:
        cdr.upload_template(contract.template.xml)
    ehrs = {r["ehr_id"]: r for r in source.rows("ehr")}
    ready: dict[str, str | None] = {}
    for row in source.rows("composition", order="id"):
        cid = str(row["id"])
        if cid in ledger.entries:
            yield Outcome(cid, "skipped", ledger.entries[cid])
            continue
        try:
            composition = builder.composition(row)
        except Exception as e:  # noqa: BLE001
            yield Outcome(cid, "failed", detail=f"could not build the composition: {e}")
            continue
        if dry_run is not None:
            dry_run.mkdir(parents=True, exist_ok=True)
            (dry_run / f"{cid}.json").write_text(json.dumps(composition, indent=2, ensure_ascii=False))
            yield Outcome(cid, "built", detail=str(dry_run / f"{cid}.json"))
            continue
        ehr_id = row["ehr_id"]
        if ehr_id not in ready:
            try:
                cdr.ensure_ehr(ehrs[ehr_id])
                ready[ehr_id] = None
            except Exception as e:  # noqa: BLE001
                ready[ehr_id] = str(e)
        if ready[ehr_id]:
            yield Outcome(cid, "failed", detail=ready[ehr_id])
            continue
        try:
            uid = cdr.commit(ehr_id, composition)
        except Exception as e:  # noqa: BLE001
            yield Outcome(cid, "failed", detail=str(e))
            continue
        ledger.record(cid, uid)
        yield Outcome(cid, "committed", uid)
