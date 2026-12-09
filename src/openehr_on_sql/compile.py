"""Compile an operational template into the tables of a contract (sections 9 to 14)."""

from __future__ import annotations

import re

from .model import Binding, Column, Contract, Group, Rule, Table
from .names import Namer, finish, snake
from .opt import CObject, Interval, Template
from .rmdocs import class_doc, quote

ENTRY_TYPES = {"OBSERVATION", "EVALUATION", "ADMIN_ENTRY", "INSTRUCTION", "ACTION"}
SUPPORTED_ENTRIES = {"OBSERVATION", "EVALUATION", "ADMIN_ENTRY", "INSTRUCTION"}

# Section 12.3: the suffix of each type in an element that allows more than one type.
CHOICE_SUFFIX = {
    "DV_BOOLEAN": "boolean",
    "DV_CODED_TEXT": "coded_text",
    "DV_COUNT": "count",
    "DV_DATE": "date",
    "DV_DATE_TIME": "date_time",
    "DV_DURATION": "duration",
    "DV_EHR_URI": "ehr_uri",
    "DV_IDENTIFIER": "identifier",
    "DV_INTERVAL": "interval",
    "DV_MULTIMEDIA": "multimedia",
    "DV_ORDINAL": "ordinal",
    "DV_PARSABLE": "parsable",
    "DV_PROPORTION": "proportion",
    "DV_QUANTITY": "quantity",
    "DV_SCALE": "scale",
    "DV_TEXT": "text",
    "DV_TIME": "time",
    "DV_URI": "uri",
}

TZ = {"timezone": True}

# The sections of this specification that define the columns that are not in the Reference Model.
KEY = "The key of the row (openEHR on SQL, section 9.5)."

# Section 12.4: the codes of a FHIR value set, one table for every value set of the lake.
VALUE_SET_TABLE = "value_set_member"
FHIR_EXPAND = "terminology://fhir.hl7.org/ValueSet/$expand?url="


# Section 12.4: the canonical URL, with its version when it has one, is visible ASCII without "%" and "&".
CANONICAL = re.compile(r"[\x21-\x24\x27-\x7e]+")


def canonical_of(uri: str | None) -> str | None:
    """The canonical URL in a referenceSetUri of the form of section 12.4, or None when it has another form."""
    if uri is None or not uri.startswith(FHIR_EXPAND):
        return None
    canonical = uri[len(FHIR_EXPAND):]
    return canonical if CANONICAL.fullmatch(canonical) else None


def value_set_of(v: CObject) -> str | None:
    """The canonical URL of the FHIR value set that a DV_CODED_TEXT is bound to, from its referenceSetUri."""
    for dc in v.children("defining_code"):
        url = canonical_of(dc.reference_set) if dc.kind == "C_CODE_REFERENCE" else None
        if url:
            return url
    return None


def _reference_sets(v: CObject) -> list[str]:
    return [dc.reference_set for dc in v.children("defining_code") if dc.kind == "C_CODE_REFERENCE" and dc.reference_set]


def value_set_table(urls: list[str]) -> Table:
    """Section 12.4: the members of the FHIR value sets, in the shape of the value set relation of SQL on FHIR."""
    t = Table(VALUE_SET_TABLE, "", "The codes of each FHIR value set that a contract checks codes against, one row for "
              "each code of its expansion (openEHR on SQL, section 12.4).", "")
    sof = "(SQL on FHIR, Terminology in SQL)"
    t.columns = [
        Column("value_set", "string", "The canonical URL of the value set, as the template gives it, with its "
               "version when it has one (openEHR on SQL, section 12.4).", required=True),
        Column("system", "string", f"The code system of the code {sof}.", required=True),
        Column("version", "string", f"The version of the code system {sof}."),
        Column("code", "string", f"The code {sof}.", required=True),
        Column("display", "string", f"The display of the code {sof}."),
    ]
    t.rules = [
        Rule(f"{VALUE_SET_TABLE}_key", "A value set has each code of a code system version once.",
             "SELECT COUNT(*) FROM (SELECT value_set, system, version, code FROM {object} "
             "GROUP BY value_set, system, version, code HAVING COUNT(*) > 1) AS x"),
    ]
    t.rules.append(loaded_rule(urls))
    return t


def loaded_rule(urls: list[str], codes: dict[str, int] | None = None) -> Rule:
    """Section 12.4: every value set of the contract is in the table; once pinned, with exactly its codes.

    A compiled contract does not know the expansions yet, so its rule asks only that each value set has rows.
    `ehrsql value-sets expand` pins each expansion in the contract and writes this rule again with `codes`: the
    number of distinct (system, code) pairs of each value set. The rule is plain SQL, so any tool that runs the
    contract's rules checks it; the hash of the codes is checked by `ehrsql test` alone.
    """
    rule_id = f"{VALUE_SET_TABLE}_loaded"
    if codes is None:
        listed = " UNION ALL ".join(f"SELECT {_sql(u)} AS value_set" for u in urls)
        return Rule(rule_id, "Every value set of this contract has rows.",
                    f"SELECT COUNT(*) FROM ({listed}) AS needed WHERE NOT EXISTS "
                    "(SELECT 1 FROM {object} AS m WHERE m.value_set = needed.value_set)")
    listed = " UNION ALL ".join(f"SELECT {_sql(u)} AS value_set, {codes[u]} AS codes" for u in urls)
    return Rule(rule_id, "Every value set of this contract has exactly the codes of its pinned expansion, by number.",
                f"SELECT COUNT(*) FROM ({listed}) AS needed LEFT JOIN (SELECT value_set, COUNT(*) AS codes FROM "
                "(SELECT DISTINCT value_set, system, code FROM {object}) AS d GROUP BY value_set) AS found "
                "ON found.value_set = needed.value_set WHERE found.codes IS NULL OR found.codes <> needed.codes")


class TemplateError(ValueError):
    """The template has a choice that a contract template must close (section 5)."""


def _spec(rm_type: str, constraint: CObject | None) -> list[tuple[str, list[str], str, dict, bool]]:
    """Section 12.1: (role, name suffix, logical type, options, set together) for each column of a type."""
    match rm_type:
        case "DV_TEXT":
            return [("value", [], "string", {}, True)]
        case "DV_CODED_TEXT":
            return [
                ("value", [], "string", {}, True),
                ("code_string", ["code"], "string", {}, True),
                ("terminology_id", ["terminology"], "string", {}, True),
            ]
        case "DV_ORDINAL" | "DV_SCALE":
            return [
                ("value", [], "integer" if rm_type == "DV_ORDINAL" else "number", {}, True),
                ("symbol", ["symbol"], "string", {}, True),
                ("symbol_code_string", ["code"], "string", {}, True),
                ("symbol_terminology_id", ["terminology"], "string", {}, True),
            ]
        case "DV_QUANTITY":
            return [
                ("magnitude", ["magnitude"], "number", {}, True),
                ("units", ["units"], "string", {}, True),
            ]
        case "DV_COUNT":
            return [("magnitude", ["magnitude"], "integer", {"format": "i64"}, True)]
        case "DV_PROPORTION":
            cols = [
                ("numerator", ["numerator"], "number", {}, True),
                ("denominator", ["denominator"], "number", {}, True),
            ]
            if len(_proportion_types(constraint)) != 1:
                cols.append(("type", ["type"], "integer", {"format": "i32"}, True))
            return cols
        case "DV_DATE":
            return [("value", [], "date", {}, True)]
        case "DV_DATE_TIME":
            return [("value", [], "timestamp", dict(TZ), True)]
        case "DV_TIME":
            return [("value", [], "time", dict(TZ), True)]
        case "DV_DURATION":
            return [("value", [], "string", {"format": "iso8601-duration"}, True)]
        case "DV_BOOLEAN":
            return [("value", [], "boolean", {}, True)]
        case "DV_IDENTIFIER":
            return [
                ("id", ["id"], "string", {}, True),
                ("issuer", ["issuer"], "string", {}, False),
                ("assigner", ["assigner"], "string", {}, False),
                ("type", ["type"], "string", {}, False),
            ]
        case "DV_URI":
            return [("value", [], "string", {"format": "uri"}, True)]
        case "DV_EHR_URI":
            return [("value", [], "string", {"format": "uri", "pattern": "^ehr:"}, True)]
        case "DV_PARSABLE":
            return [("value", [], "string", {}, True), ("formalism", ["formalism"], "string", {}, True)]
        case "DV_MULTIMEDIA":
            return [
                ("uri", ["uri"], "string", {"format": "uri"}, True),
                ("media_type_code_string", ["media_type"], "string", {}, True),
                ("size", ["size"], "integer", {"format": "i32"}, True),
                ("alternate_text", ["alternate_text"], "string", {}, False),
            ]
    return []


def _source(kind: str, role: str) -> tuple[str, str]:
    """The Reference Model attribute that a column of a data value holds, for its description."""
    if role.endswith("code_string") and role != "media_type_code_string":
        return ("CODE_PHRASE", "code_string")
    if role.endswith("terminology_id"):
        return ("CODE_PHRASE", "terminology_id")
    if role == "media_type_code_string":
        return ("DV_MULTIMEDIA", "media_type")
    return (kind, role)


def _proportion_types(constraint: CObject | None) -> list[int]:
    if constraint is None:
        return []
    for t in constraint.children("type"):
        if t.primitive and t.primitive.get("list"):
            return [int(v) for v in t.primitive["list"]]
    return []


def _local_texts(node: CObject, codes: list[str]) -> dict[str, str] | None:
    """Section 12.1: text -> code for local codes, when every code has a text and no two texts are the same."""
    root = node if node.is_root else node.root
    texts = [(root.terms.get(c, {}).get("text") if root else None) for c in codes]
    if not codes or any(not t for t in texts) or len(set(texts)) < len(texts):
        return None
    return dict(zip(texts, codes))


def _sql(value) -> str:
    if isinstance(value, str):
        return "'" + value.replace("'", "''") + "'"
    return str(value)


def _outside(column: str, interval: Interval | None) -> str | None:
    """A condition that is true when the column is outside the interval."""
    if interval is None:
        return None
    parts = []
    if interval.lower is not None:
        parts.append(f"{column} {'<' if interval.lower_included else '<='} {interval.lower}")
    if interval.upper is not None:
        parts.append(f"{column} {'>' if interval.upper_included else '>='} {interval.upper}")
    return " OR ".join(parts) or None


def _set_together(columns: list[str]) -> str:
    nulls = " AND ".join(f"{c} IS NULL" for c in columns)
    sets = " AND ".join(f"{c} IS NOT NULL" for c in columns)
    return f"NOT (({nulls}) OR ({sets}))"


def math_function(event: CObject) -> str | None:
    """The code of the math function of an interval event, when the template fixes it to one code."""
    for mf in event.children("math_function"):
        for dc in mf.children("defining_code"):
            if len(dc.codes) == 1:
                return dc.codes[0]
    return None


def fixed_width(event: CObject) -> str | None:
    """The width of an interval event, when the template fixes it to one value."""
    for width in event.children("width"):
        for value in width.children("value"):
            rng = (value.primitive or {}).get("range")
            if rng is not None and rng.lower is not None and rng.lower == rng.upper:
                return str(rng.lower)
    return None


class Compiler:
    def __init__(self, template: Template):
        self.template = template
        self.tables: list[Table] = []
        self.namers: dict[str, Namer] = {}
        self.table_names = Namer()
        self.shared: dict[tuple[str, str], object] = {}  # (table, path relative to the event) -> binding or table
        self.warnings: list[str] = []

    # Tables -----------------------------------------------------------------

    def _describe(self, node: CObject, path: str) -> str:
        """The description of a node: the term description of the template (section 8.1)."""
        text = node.term("description")
        if not text or text.strip() in ("*", ""):
            self.warnings.append(f"{path}: the node has no description in the template; its name is used.")
            return node.name
        return text

    def _table(self, name: str, rm_type: str, description: str, path: str, node: CObject | None,
               parent: Table | None, ordered: bool = False, unique_parent: bool = False) -> Table:
        name = self.table_names.reserve(finish(name)) if name not in self.table_names.taken else self._unique_table(name, node)
        t = Table(name=name, rm_type=rm_type, description=description, path=path, node=node, parent=parent,
                  ordered=ordered, unique_parent=unique_parent)
        namer = Namer()
        if parent is not None:
            t.columns.append(Column("id", "string", KEY, required=True, primary_key=True, unique=True))
            fk = finish(f"{parent.name}_id") if parent.name != "ehr" else "ehr_id"
            target = f"{parent.name}.{'ehr_id' if parent.name == 'ehr' else 'id'}"
            t.parent_column = fk
            t.columns.append(Column(fk, "string",
                                    f"The {parent.name} row that this row belongs to (openEHR on SQL, section 9.3).",
                                    required=True, foreign_key=target, unique=unique_parent))
            namer.reserve("id")
            namer.reserve(fk)
            if ordered:
                t.position_column = namer.soft_reserve("position")
                t.columns.append(Column("position", "integer",
                                        f"The order of the row among the rows of one {parent.name}, from 0. The template "
                                        "keeps this order (openEHR on SQL, section 9.3).",
                                        required=True, options={"format": "i32", "minimum": 0}))
        self.namers[t.name] = namer
        self.tables.append(t)
        return t

    def _unique_table(self, name: str, node: CObject | None) -> str:
        candidate = finish(f"{name}_{snake(node.node_id)}" if node is not None and node.node_id else f"{name}_2")
        i = 2
        while candidate in self.table_names.taken:
            i += 1
            candidate = finish(f"{name}_{i}")
        return self.table_names.reserve(candidate)

    def _rename(self, t: Table) -> None:
        """Section 9.10: a column of the specification that a column of the template took is now oe_<name>."""
        for old, new in self.namers[t.name].take_renames().items():
            for c in t.columns:
                if c.name == old:
                    c.name = new
            for attr in ("position_column", "event_column", "time_column", "width_column"):
                if getattr(t, attr) == old:
                    setattr(t, attr, new)

    # The fixed tables -------------------------------------------------------

    def run(self) -> Contract:
        root = self.template.definition
        ehr = Table("ehr", "EHR", class_doc("EHR"), "", None)
        self.table_names.reserve("ehr")
        self.table_names.reserve(VALUE_SET_TABLE)
        ehr.columns = [
            Column("ehr_id", "string", quote(("EHR", "ehr_id")), required=True, primary_key=True, unique=True),
            Column("subject_id", "string", quote(("EHR_STATUS", "subject"), ("OBJECT_REF", "id")), required=True),
            Column("subject_namespace", "string", quote(("EHR_STATUS", "subject"), ("OBJECT_REF", "namespace")),
                   required=True, options={"pattern": r"^[a-zA-Z][a-zA-Z0-9_.:\/&?=+-]*$"}),
        ]
        ehr.rules.append(Rule("ehr_one_per_subject", "One subject of care has one EHR.",
                              duplicate_of=["subject_namespace", "subject_id"]))
        self.tables.append(ehr)

        comp = Table("composition", "COMPOSITION", self._describe(root, "/"), "", root)
        self.table_names.reserve("composition")
        comp.columns = [
            Column("id", "string", f"{KEY} The CDR gives the composition its own uid.", required=True,
                   primary_key=True, unique=True),
            Column("ehr_id", "string", quote(("VERSIONED_OBJECT", "owner_id")), required=True, foreign_key="ehr.ehr_id"),
            Column("start_time", "timestamp", quote(("EVENT_CONTEXT", "start_time")), required=True, options=dict(TZ)),
            Column("end_time", "timestamp", quote(("EVENT_CONTEXT", "end_time")), options=dict(TZ)),
            Column("composer_name", "string", quote(("COMPOSITION", "composer"), ("PARTY_IDENTIFIED", "name")),
                   required=True),
        ]
        comp.parent_column = "ehr_id"
        self.tables.append(comp)
        self.namers["composition"] = Namer([c.name for c in comp.columns])

        for context in root.children("context"):
            for other in context.children("other_context"):
                self._structure(other, comp, ["other_context"], context.occurrences.min >= 1,
                                f"/context/other_context[{other.node_id}]", "other_context")
        content = root.attribute("content")
        for item in (content.children if content else []):
            self._content(item, comp, "/content", content.ordered)
        for t in self.tables:
            if t.position_column:
                t.rules.append(Rule(f"{t.name}_position_unique", f"Each {t.parent.name} row has one row at each position.",
                                    duplicate_of=[t.parent_column, t.position_column]))
        contract = Contract(self.template, self.tables, self.warnings)
        if contract.value_sets:
            self.tables.append(value_set_table(contract.value_sets))
        return contract

    def _content(self, item: CObject, comp: Table, base: str, ordered: bool) -> None:
        path = f"{base}[{item.archetype_node_id}]"
        if item.rm_type == "SECTION":
            items = item.attribute("items")
            for child in (items.children if items else []):
                self._content(child, comp, f"{path}/items", items.ordered)
        elif item.rm_type in SUPPORTED_ENTRIES:
            self._entry(item, comp, path, ordered)
        elif item.rm_type in ENTRY_TYPES:
            self.warnings.append(f"{path}: {item.rm_type} is not supported yet; the entry has no table.")
        elif item.kind == "ARCHETYPE_SLOT":
            pass
        else:
            self.warnings.append(f"{path}: {item.rm_type} in content is not supported.")

    # Entries ----------------------------------------------------------------

    def _entry(self, entry: CObject, comp: Table, path: str, content_ordered: bool) -> None:
        single = entry.occurrences.max <= 1
        if entry.rm_type == "OBSERVATION" and single:
            # The rows of one composition are the events of one observation (section 9.9).
            history = entry.children("data")[0]
            ordered = history.attribute("events").ordered
        else:
            # Each row is an entry of its own; an entry that occurs once has one row per composition.
            ordered = content_ordered and not single
        t = self._table(snake(entry.name), entry.rm_type, self._describe(entry, path), path, entry, comp, ordered=ordered)
        comp.children[id(entry)] = t
        t.single_entry = single
        if entry.rm_type == "OBSERVATION":
            self._observation(entry, t, path)
        elif entry.rm_type == "INSTRUCTION":
            self._instruction(entry, t, path)
        else:
            for attr in ("data",):
                for s in entry.children(attr):
                    self._structure(s, t, [], entry.attribute(attr).required, f"{path}/{attr}[{s.node_id}]", attr)
        before = len(t.columns)
        for s in entry.children("protocol"):
            self._structure(s, t, [], entry.attribute("protocol").required, f"{path}/protocol[{s.node_id}]", "protocol")
        protocol = [c.name for c in t.columns[before:]]
        if entry.rm_type == "OBSERVATION":
            self._event_rules(t)
        if t.single_entry and entry.rm_type == "OBSERVATION":
            self._one_observation(entry, t, protocol)
        elif t.single_entry:
            t.rules.append(Rule(f"{t.name}_once", f"The template allows {entry.name} once in a composition.",
                                f"SELECT COUNT(*) FROM (SELECT composition_id FROM {{object}} GROUP BY composition_id HAVING COUNT(*) > 1) AS x"))

    def _instruction(self, entry: CObject, t: Table, path: str) -> None:
        """Section 9.11: an instruction has at most one activity, and the activity's description merges into its row."""
        for attr in ("narrative", "expiry_time", "wf_definition"):
            a = entry.attribute(attr)
            if a is not None and a.required:
                raise TemplateError(f"{path}: the template requires {attr}, which a contract leaves out (section 9.11).")
        a = entry.attribute("activities")
        activities = [self._event_target(x) for x in (a.children if a else []) if x.kind != "ARCHETYPE_SLOT"]
        if len(activities) > 1:
            raise TemplateError(
                f"{path}: the instruction has {len(activities)} kinds of activity. A contract template must keep one, "
                "because a row of an instruction holds one activity (section 9.11).")
        if not activities:
            return
        activity = activities[0]
        timing = activity.attribute("timing")
        if timing is not None and timing.required:
            raise TemplateError(f"{path}: the template requires the timing of the activity, which a contract leaves "
                                "out (section 9.11).")
        t.activity = activity
        required = a.required and activity.occurrences.min >= 1
        for s in activity.children("description"):
            self._structure(s, t, [], required, f"{path}/activities[{activity.node_id}]/description[{s.node_id}]",
                            f"activities[{activity.node_id}]/description[{s.node_id}]")

    def _event_is(self, t: Table, i: int) -> str:
        """A condition that is true on the rows of the event i."""
        name = _sql(self._event_name(t.events[i]))
        if i == t.default_event:
            return f"({t.event_column} IS NULL OR {t.event_column} = {name})"
        return f"{t.event_column} = {name}"

    def _one_observation(self, entry: CObject, t: Table, protocol: list[str]) -> None:
        """Section 9.9: the rows of one composition are the events of one observation."""
        if protocol:
            distinct = " OR ".join(f"COUNT(DISTINCT {c}) > 1" for c in protocol)
            t.rules.append(Rule(f"{t.name}_one_protocol", f"The rows of one {entry.name} have the same protocol.",
                                f"SELECT COUNT(*) FROM (SELECT composition_id FROM {{object}} GROUP BY composition_id HAVING {distinct}) AS x"))
        if t.event_column:
            for i, ev in enumerate(t.events):
                upper = self._event_target(ev).occurrences.upper if ev.kind != "ARCHETYPE_INTERNAL_REF" else ev.occurrences.upper
                if upper is not None:
                    name = self._event_name(ev)
                    t.rules.append(Rule(f"{t.name}_{snake(name)}_occurrences",
                                        f"An observation has at most {upper} {name} event(s).",
                                        f"SELECT COUNT(*) FROM (SELECT composition_id FROM {{object}} WHERE {self._event_is(t, i)} GROUP BY composition_id HAVING COUNT(*) > {upper}) AS x"))
        elif t.events and t.events[0].occurrences.upper is not None:
            upper = t.events[0].occurrences.upper
            t.rules.append(Rule(f"{t.name}_events", f"An observation has at most {upper} event(s).",
                                f"SELECT COUNT(*) FROM (SELECT composition_id FROM {{object}} GROUP BY composition_id HAVING COUNT(*) > {upper}) AS x"))

    def _observation(self, obs: CObject, t: Table, path: str) -> None:
        history = obs.children("data")[0]
        events = []
        for ev in history.children("events"):
            if ev.kind == "ARCHETYPE_INTERNAL_REF" and self.template.resolve(ev) is None:
                self.warnings.append(f"{path}: an event refers to {ev.target_path}, which is not found.")
                continue
            events.append(ev)
        t.events = events
        namer = self.namers[t.name]
        targets = [self._event_target(ev) for ev in events]
        names = [self._event_name(ev) for ev in events]
        if len(events) > 1:
            generic = [i for i, target in enumerate(targets) if target.rm_type == "EVENT"]
            t.default_event = generic[0] if len(generic) == 1 else None
            t.event_column = namer.soft_reserve("event_type")
            about = "Which event of the template the row holds, by its name (openEHR on SQL, section 9.9)."
            if t.default_event is not None:
                about += f" Empty means {names[t.default_event]}."
            t.columns.append(Column("event_type", "string", about, required=t.default_event is None,
                                    valid_values=names))
        t.time_column = namer.soft_reserve("time")
        t.columns.append(Column("time", "timestamp", quote(("EVENT", "time")), required=True, options=dict(TZ)))
        open_width = False
        for target, name in zip(targets, names):
            if target.rm_type != "INTERVAL_EVENT":
                continue
            if math_function(target) is None:
                raise TemplateError(
                    f"{path}: the interval event {name} does not fix its math function to one code. "
                    "A contract template must fix it, with one event for each function (section 9.9).")
            open_width = open_width or fixed_width(target) is None
        if open_width:
            t.width_column = namer.soft_reserve("width")
            t.columns.append(Column("width", "string", quote(("INTERVAL_EVENT", "width")), required=len(events) == 1,
                                    options={"format": "iso8601-duration"}))
        for ev in events:
            target = self._event_target(ev)
            for attr in ("data", "state"):
                a = target.attribute(attr)
                for s in target.children(attr):
                    self._structure(s, t, [], a.required, f"{path}/data[{history.node_id}]/events[{target.node_id}]/{attr}[{s.node_id}]",
                                    f"{attr}[{s.node_id}]")

    def _event_rules(self, t: Table) -> None:
        """Section 9.9: the width is set on the rows of the interval events whose width the template leaves open."""
        if not t.width_column or not t.event_column:
            return
        need, others = [], []
        for i, ev in enumerate(t.events):
            target = self._event_target(ev)
            open_width = target.rm_type == "INTERVAL_EVENT" and fixed_width(target) is None
            (need if open_width else others).append(i)
        w = t.width_column
        bad = [f"({self._event_is(t, i)} AND {w} IS NULL)" for i in need]
        bad += [f"({self._event_is(t, i)} AND {w} IS NOT NULL)" for i in others]
        names = ", ".join(self._event_name(t.events[i]) for i in need)
        t.rules.append(Rule(f"{t.name}_width", f"{w} is set on the rows of {names}, and on no other rows.",
                            f"SELECT COUNT(*) FROM {{object}} WHERE {' OR '.join(bad)}"))

    def _event_target(self, ev: CObject) -> CObject:
        if ev.kind == "ARCHETYPE_INTERNAL_REF":
            return self.template.resolve(ev) or ev
        return ev

    def _event_name(self, ev: CObject) -> str:
        return ev.name if ev.kind != "ARCHETYPE_INTERNAL_REF" else self._event_target(ev).name

    # Structures, clusters and elements -------------------------------------

    def _structure(self, node: CObject, t: Table, parts: list[str], required: bool, path: str, rel: str) -> None:
        for attr in node.attributes:
            if attr.name not in ("items", "item", "rows"):
                continue
            for child in attr.children:
                # The existence of `items` is 0..1 in the RM; an element's own occurrences say whether it is required.
                self._item(child, t, parts, required, f"{path}/{attr.name}", rel, attr.ordered)

    def _item(self, node: CObject, t: Table, parts: list[str], required: bool, base: str, rel: str,
              ordered: bool) -> None:
        if node.kind == "ARCHETYPE_SLOT":
            return  # an unfilled slot has no columns
        if node.kind == "ARCHETYPE_INTERNAL_REF":
            target = self.template.resolve(node)
            if target is None:
                self.warnings.append(f"{base}: a reference to {node.target_path} is not found.")
                return
            node = target
        path = f"{base}[{node.archetype_node_id}]"
        key = f"{rel}/{node.archetype_node_id}"
        shared = self.shared.get((t.name, key))
        if shared is not None:
            if isinstance(shared, Table):
                t.children[id(node)] = shared
            else:
                t.bindings[id(node)] = shared
            return
        name = snake(node.name)
        if node.rm_type == "CLUSTER":
            if node.is_root or node.occurrences.max > 1:
                many = node.occurrences.max > 1
                child = self._table(f"{t.name}_{name}", "CLUSTER", self._describe(node, path), path, node, t,
                                    ordered=many and ordered, unique_parent=not many)
                t.children[id(node)] = child
                self.shared[(t.name, key)] = child
                self._structure(node, child, [], True, path, key)
            else:
                self._structure(node, t, parts + [name], required and node.occurrences.min >= 1, path, key)
        elif node.rm_type == "ELEMENT":
            if node.occurrences.max > 1:
                child = self._table(f"{t.name}_{name}", "ELEMENT", self._describe(node, path), path, node, t,
                                    ordered=ordered)
                t.children[id(node)] = child
                self.shared[(t.name, key)] = child
                b = self._element(node, child, [name], True, path)
                if b:
                    child.bindings[id(node)] = b
            else:
                b = self._element(node, t, parts + [name], required and node.occurrences.min >= 1, path)
                if b:
                    t.bindings[id(node)] = b
                    self.shared[(t.name, key)] = b
        else:
            self.warnings.append(f"{path}: {node.rm_type} inside a structure is not supported.")

    def _element(self, el: CObject, t: Table, parts: list[str], required: bool, path: str) -> Binding | None:
        values = [v for v in el.children("value") if v.rm_type]
        types = []
        for v in values:
            base = v.rm_type.split("<")[0]
            if base not in [x.rm_type.split("<")[0] for x in types]:
                types.append(v)
        if not types:
            self.warnings.append(f"{path}: the element allows any data type; the template must choose one. It has no columns.")
            return None
        kinds = [v.rm_type.split("<")[0] for v in types]
        loose = set(kinds) == {"DV_TEXT", "DV_CODED_TEXT"}
        if loose:
            types = [v for v in types if v.rm_type == "DV_CODED_TEXT"]
        node_index = len(parts) - 1
        groups = []
        supported = [v for v in types if _spec(v.rm_type.split("<")[0], v) or v.rm_type.startswith("DV_INTERVAL")]
        for v in types:
            if v not in supported:
                self.warnings.append(f"{path}: {v.rm_type} is not supported; the element has no columns for it.")
        choice = len(supported) > 1
        for v in supported:
            kind = v.rm_type.split("<")[0]
            gparts = parts + ([CHOICE_SUFFIX[kind]] if choice else [])
            g = self._group(el, v, t, gparts, node_index, required and not choice, f"{path}/value", loose)
            if g:
                groups.append(g)
        if not groups:
            return None
        if choice:
            firsts = [next(iter(g.columns.values())) for g in groups]
            count = " + ".join(f"CASE WHEN {c} IS NOT NULL THEN 1 ELSE 0 END" for c in firsts)
            label = "_".join(parts)
            if required:
                t.rules.append(Rule(f"{label}_one_type", f"{el.name}: exactly one of its types has a value.",
                                    f"SELECT COUNT(*) FROM {{object}} WHERE ({count}) <> 1"))
            else:
                t.rules.append(Rule(f"{label}_one_type", f"{el.name}: at most one of its types has a value.",
                                    f"SELECT COUNT(*) FROM {{object}} WHERE ({count}) > 1"))
        return Binding(el, groups, loose)

    def _layout(self, kind: str, v: CObject) -> tuple[list, dict[str, str], dict[str, str] | None, str]:
        """The columns of one data value, after what the template fixes is taken out (sections 12.1 and 12.2).

        Returns the column specs, the fixed values, the local codes by their text, and a note for the description.
        """
        spec = _spec(kind, v)
        if kind == "DV_QUANTITY" and len(v.quantity) == 1 and v.quantity[0].units:
            # One allowed unit: the unit is not a column (section 12.1).
            units = v.quantity[0].units
            return [("magnitude", [], "number", {}, True)], {"units": units}, None, f", in {units}"
        if kind == "DV_CODED_TEXT":
            phrases = [dc for dc in v.children("defining_code") if dc.kind == "C_CODE_PHRASE"]
            if len(phrases) == 1 and phrases[0].terminology == "local":
                codes = _local_texts(v, phrases[0].codes)
                if codes:
                    return spec[:1], {"terminology_id": "local"}, codes, ""
        if kind in ("DV_ORDINAL", "DV_SCALE") and v.ordinals and {o.terminology for o in v.ordinals} == {"local"}:
            codes = _local_texts(v, [o.code for o in v.ordinals])
            if codes:
                return spec[:2], {"symbol_terminology_id": "local"}, codes, ""
        return spec, {}, None, ""

    def _group(self, el: CObject, v: CObject, t: Table, parts: list[str], node_index: int, required: bool,
               path: str, loose: bool) -> Group | None:
        kind = v.rm_type.split("<")[0]
        namer = self.namers[t.name]
        inner = None
        fixed, codes, note = {}, None, ""
        if kind == "DV_INTERVAL":
            bounds = v.children("lower") or v.children("upper")
            inner = bounds[0].rm_type if bounds else (v.rm_type[len("DV_INTERVAL<"):-1] if "<" in v.rm_type else None)
            spec_inner = _spec(inner, bounds[0] if bounds else None) if inner else []
            if not spec_inner:
                self.warnings.append(f"{path}: {v.rm_type} is not supported; the element has no columns for it.")
                return None
            spec = [(f"{b}_{r}", [b] + s, lt, o, False) for b in ("lower", "upper") for (r, s, lt, o, _m) in spec_inner]
        else:
            spec, fixed, codes, note = self._layout(kind, v)
        names = namer.group(parts, node_index, el.node_id, {role: suffix for role, suffix, *_ in spec})
        self._rename(t)
        g = Group(v.rm_type if kind != "DV_INTERVAL" else "DV_INTERVAL", names, v, inner, fixed, codes)
        if kind == "DV_CODED_TEXT" and codes is None:
            g.value_set = value_set_of(v)
            for uri in _reference_sets(v) if g.value_set is None else []:
                self.warnings.append(f"{path}: the referenceSetUri {uri!r} does not have the form {FHIR_EXPAND}<canonical url> "
                                     "(section 12.4); its codes are not checked.")
        desc = self._describe(el, path.removesuffix("/value"))
        together = []
        for n, (role, _suffix, ltype, opts, mandatory) in enumerate(spec):
            if n == 0:
                about = f"{el.name}{note}: {desc}"
            elif kind == "DV_INTERVAL":
                bound, _, inner_role = role.partition("_")
                about = f"{el.name}, the {bound} bound"
                if inner_role != spec_inner[0][0]:
                    about += f". {quote(_source(inner, inner_role))}"
            else:
                about = f"{el.name}. {quote(_source(kind, role))}"
            col = Column(names[role], ltype, about, options=dict(opts))
            if role == "code_string" and g.value_set:
                col.value_set = g.value_set
            col.required = required and mandatory and not (loose and role != "value")
            if mandatory:
                together.append(col.name)
            t.columns.append(col)
        self._constraints(el, v, kind, g, t, required, loose, together)
        return g

    def _code_rule(self, el: CObject, v: CObject, cols: dict[str, str], t: Table, label: str) -> None:
        """Section 12.1: a code is checked as one value, its terminology and its code together, and for a
        local code its text."""
        code, term, text = cols["code_string"], cols["terminology_id"], cols["value"]
        root = v if v.is_root else v.root
        pairs = []
        for dc in v.children("defining_code"):
            if dc.kind != "C_CODE_PHRASE" or not dc.terminology:
                continue
            if not dc.codes:
                pairs.append(f"({term} = {_sql(dc.terminology)})")
            for c in dc.codes:
                words = [f"{term} = {_sql(dc.terminology)}", f"{code} = {_sql(c)}"]
                local = root.terms.get(c, {}).get("text") if dc.terminology == "local" and root else None
                if local:
                    words.append(f"{text} = {_sql(local)}")
                pairs.append(f"({' AND '.join(words)})")
        if pairs:
            t.rules.append(Rule(f"{label}_code", f"{el.name}: the code is one that the template allows, with its "
                                                 "terminology, and for a local code its text.",
                                f"SELECT COUNT(*) FROM {{object}} WHERE {code} IS NOT NULL AND NOT ({' OR '.join(pairs)})"))

    def _value_set_rule(self, el: CObject, url: str, cols: dict[str, str], t: Table, label: str) -> None:
        """Section 12.4: a code of a FHIR value set is a member of it, with its code system."""
        code, term = cols["code_string"], cols["terminology_id"]
        t.rules.append(Rule(
            f"{label}_value_set", f"{el.name}: the code is a member of the value set {url}, with its code system.",
            f"SELECT COUNT(*) FROM {{object}} AS r WHERE r.{code} IS NOT NULL AND NOT EXISTS (SELECT 1 FROM "
            f"{VALUE_SET_TABLE} AS m WHERE m.value_set = {_sql(url)} AND m.system = r.{term} AND m.code = r.{code})"))

    def _constraints(self, el: CObject, v: CObject, kind: str, g: Group, t: Table, required: bool, loose: bool,
                     together: list[str]) -> None:
        cols = g.columns
        col = t.column
        label = next(iter(cols.values()))
        if loose and "code_string" in cols:
            code, term, text = cols["code_string"], cols["terminology_id"], cols["value"]
            t.rules.append(Rule(f"{label}_coded", f"{el.name}: a code has its terminology and its text.",
                                f"SELECT COUNT(*) FROM {{object}} WHERE (({code} IS NULL) <> ({term} IS NULL)) OR ({code} IS NOT NULL AND {text} IS NULL)"))
        elif kind == "DV_IDENTIFIER":
            others = " OR ".join(f"{cols[r]} IS NOT NULL" for r in ("issuer", "assigner", "type"))
            t.rules.append(Rule(f"{label}_id", f"{el.name}: the id is set when any other part is.",
                                f"SELECT COUNT(*) FROM {{object}} WHERE {cols['id']} IS NULL AND ({others})"))
        elif len(together) > 1 and not required:
            t.rules.append(Rule(f"{label}_set_together", f"{el.name}: its columns are all set, or all null.",
                                f"SELECT COUNT(*) FROM {{object}} WHERE {_set_together(together)}"))

        if kind == "DV_CODED_TEXT":
            if g.codes is not None:
                if not loose:
                    col(cols["value"]).valid_values = list(g.codes)
            else:
                self._code_rule(el, v, cols, t, label)
                if g.value_set:
                    self._value_set_rule(el, g.value_set, cols, t, label)
        elif kind in ("DV_ORDINAL", "DV_SCALE") and v.ordinals:
            col(cols["value"]).valid_values = sorted({o.value for o in v.ordinals})
            root = v if v.is_root else v.root
            if g.codes is not None:
                text_of = {code: text for text, code in g.codes.items()}
                col(cols["symbol"]).valid_values = list(g.codes)
                pairs = " OR ".join(f"({cols['value']} = {o.value} AND {cols['symbol']} = {_sql(text_of[o.code])})"
                                    for o in v.ordinals)
                about = f"{el.name}: each value goes with its own symbol."
            else:
                words = []
                for o in v.ordinals:
                    w = [f"{cols['value']} = {o.value}", f"{cols['symbol_code_string']} = {_sql(o.code)}",
                         f"{cols['symbol_terminology_id']} = {_sql(o.terminology)}"]
                    local = root.terms.get(o.code, {}).get("text") if o.terminology == "local" and root else None
                    if local:
                        w.append(f"{cols['symbol']} = {_sql(local)}")
                    words.append(f"({' AND '.join(w)})")
                pairs = " OR ".join(words)
                about = f"{el.name}: each value goes with its own symbol, its terminology and its text."
            t.rules.append(Rule(f"{label}_pairs", about,
                                f"SELECT COUNT(*) FROM {{object}} WHERE {cols['value']} IS NOT NULL AND NOT ({pairs})"))
        elif kind == "DV_QUANTITY" and v.quantity:
            if "units" in cols:
                units = [q.units for q in v.quantity if q.units]
                if units:
                    col(cols["units"]).valid_values = units
            ranges = []
            for q in v.quantity:
                out = _outside(cols["magnitude"], q.magnitude)
                if out:
                    ranges.append(f"({cols['units']} = {_sql(q.units)} AND ({out}))" if q.units and "units" in cols
                                  else f"({out})")
            if ranges:
                t.rules.append(Rule(f"{label}_range", f"{el.name}: the magnitude is in the range of its units.",
                                    f"SELECT COUNT(*) FROM {{object}} WHERE {' OR '.join(ranges)}"))
        elif kind == "DV_COUNT":
            for m in v.children("magnitude"):
                rng = (m.primitive or {}).get("range")
                if rng:
                    out = _outside(cols["magnitude"], rng)
                    if out:
                        t.rules.append(Rule(f"{label}_range", f"{el.name}: the count is in its range.",
                                            f"SELECT COUNT(*) FROM {{object}} WHERE {out}"))
        elif kind == "DV_TEXT":
            for val in v.children("value"):
                p = val.primitive or {}
                if p.get("list"):
                    col(cols["value"]).valid_values = list(p["list"])
                elif p.get("pattern"):
                    col(cols["value"]).options["pattern"] = p["pattern"]
        elif kind == "DV_PROPORTION":
            types = _proportion_types(v)
            if "type" in cols and types:
                col(cols["type"]).valid_values = types
            t.rules.append(Rule(f"{label}_denominator", f"{el.name}: the denominator is not zero.",
                                f"SELECT COUNT(*) FROM {{object}} WHERE {cols['denominator']} = 0"))


def compile_template(template: Template) -> Contract:
    return Compiler(template).run()
