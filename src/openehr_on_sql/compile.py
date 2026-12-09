"""Compile an operational template into the tables of a contract (sections 9 to 14)."""

from __future__ import annotations

import re
from urllib.parse import unquote

from .model import Binding, Column, Contract, Group, Rule, Table
from .names import Namer, finish, snake
from .terms import rubric
from .opt import CObject, Interval, Template
from .rmdocs import class_doc, quote

SUPPORTED_ENTRIES = {"OBSERVATION", "EVALUATION", "ADMIN_ENTRY", "INSTRUCTION", "ACTION"}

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
    "DV_STATE": "state",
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


# Section 12.4: the value of url is visible ASCII without "&", where "%" only starts a percent-encoded octet.
CANONICAL = re.compile(r"(?:[\x21-\x24\x27-\x7e]|%[0-9A-Fa-f]{2})+")


def canonical_of(uri: str | None) -> str | None:
    """The canonical URL in a referenceSetUri of the form of section 12.4, or None when it has another form.

    The value of url is decoded once, as a URI query is: an ECL expression with spaces is written with %20."""
    if uri is None or not uri.startswith(FHIR_EXPAND):
        return None
    value = uri[len(FHIR_EXPAND):]
    if not CANONICAL.fullmatch(value):
        return None
    try:
        canonical = unquote(value, errors="strict")
    except UnicodeDecodeError:
        return None
    if not canonical.strip() or any(ord(ch) < 0x20 or ord(ch) == 0x7f for ch in canonical):
        return None
    return canonical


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
        Column("code", "string", f"The code {sof}.", required=True),
        Column("display", "string", f"The display of the code {sof}."),
    ]
    t.rules = [
        Rule(f"{VALUE_SET_TABLE}_key", "A value set has each code of a code system once.",
             "SELECT COUNT(*) FROM (SELECT value_set, system, code FROM {object} "
             "GROUP BY value_set, system, code HAVING COUNT(*) > 1) AS x"),
    ]
    t.rules.append(loaded_rule(urls))
    return t


def loaded_rule(urls: list[str], codes: dict[str, int] | None = None) -> Rule:
    """Section 12.4: every value set of the contract is in the table; once pinned, with exactly its number of codes.

    A compiled contract does not know the expansions yet, so its rule asks only that each value set has rows.
    `ehrsql value-sets expand` writes this rule again with `codes`: the number of distinct (system, code) pairs of
    each value set. The rule is plain SQL, so any tool that runs the contract's rules checks it.
    """
    rule_id = f"{VALUE_SET_TABLE}_loaded"
    if codes is None:
        listed = " UNION ALL ".join(f"SELECT {_sql(u)} AS value_set" for u in urls)
        return Rule(rule_id, "Every value set of this contract has codes in the table.",
                    f"SELECT COUNT(*) FROM ({listed}) AS needed WHERE NOT EXISTS "
                    "(SELECT 1 FROM {object} AS m WHERE m.value_set = needed.value_set)")
    listed = " UNION ALL ".join(f"SELECT {_sql(u)} AS value_set, {codes[u]} AS codes" for u in urls)
    return Rule(rule_id, "Every value set of this contract has the number of codes of its pinned expansion.",
                f"SELECT COUNT(*) FROM ({listed}) AS needed LEFT JOIN (SELECT value_set, COUNT(*) AS codes FROM "
                "(SELECT DISTINCT value_set, system, code FROM {object}) AS d GROUP BY value_set) AS found "
                "ON found.value_set = needed.value_set WHERE found.codes IS NULL OR found.codes <> needed.codes")


class TemplateError(ValueError):
    """The template cannot be compiled into a contract: it leaves a choice open that a contract template must close
    (section 5), or it holds what the specification does not (section 8.1)."""


def _has_value(g: Group) -> str:
    """SQL that is true when a group has a value. An interval has a value when either bound has one."""
    if g.rm_type == "DV_INTERVAL":
        role = next(iter(g.columns)).removeprefix("lower_")
        return f"({g.columns[f'lower_{role}']} IS NOT NULL OR {g.columns[f'upper_{role}']} IS NOT NULL)"
    return f"{next(iter(g.columns.values()))} IS NOT NULL"


# The types that DV_INTERVAL<T> can hold: the subtypes of DV_ORDERED that have columns.
ORDERED = {"DV_QUANTITY", "DV_COUNT", "DV_PROPORTION", "DV_ORDINAL", "DV_SCALE",
           "DV_DATE", "DV_DATE_TIME", "DV_TIME", "DV_DURATION"}


def _bound_of_bare_interval(types: list[CObject]) -> CObject | None:
    """Section 10.4: an element that allows a value or an interval, where the template writes a bare DV_INTERVAL,
    means an interval of that value. The other type is returned when there is exactly one, and it is ordered."""
    bare = [v for v in types if v.rm_type == "DV_INTERVAL" and not (v.children("lower") or v.children("upper"))]
    others = [v for v in types if v.rm_type.split("<")[0] != "DV_INTERVAL"]
    if len(bare) == 1 and len(others) == 1 and others[0].rm_type in ORDERED:
        return others[0]
    return None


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


def duration_regex(pattern: str) -> str:
    """Section 10.3: the ISO 8601 durations that an ADL duration pattern, such as PYMWD or PTHMS, allows."""
    date, _, time = pattern.split("/")[0].upper().removeprefix("P").partition("T")
    fields = "".join(rf"(\d+{f})?" for f in "YMWD" if f in date)
    clock = "".join(r"(\d+(\.\d+)?S)?" if f == "S" else rf"(\d+{f})?" for f in "HMS" if f in time)
    return "^-?P" + fields + (f"(T{clock})?" if clock else "") + "$"


def partial_date(constraint: CObject) -> str | None:
    """The pattern of a date or time that the template does not let be complete (XX: not allowed), else None."""
    for val in constraint.children("value"):
        pattern = (val.primitive or {}).get("pattern")
        if pattern and "XX" in pattern.upper():
            return pattern
    return None


OFFSET = r"(Z|[+-]\d{2}(:?\d{2})?)"


def partial_regex(pattern: str) -> str:
    """Section 10.3: the values that a date or time pattern with XX allows, as a regular expression.

    A field in letters is required, ?? is optional and XX is not allowed; a field that is optional or not allowed
    ends the value there. A value with a time has an offset, as every time of a contract does.
    """
    date, t, time = pattern.partition("T")
    if not t and ":" in date:
        date, time = "", date
    fields = [("-" if i else "", f) for i, f in enumerate(date.split("-") if date else [])]
    fields += [((":" if i else ("T" if date else "")), f) for i, f in enumerate(time.split(":") if time else [])]
    first_time = len(fields) - len(time.split(":")) if time else None
    tail = ""
    for i in range(len(fields) - 1, -1, -1):
        sep, f = fields[i]
        if f.upper() == "XX":
            tail = ""
            continue
        part = sep + (r"\d{4}" if len(f) == 4 else r"\d{2}")
        if time and i == len(fields) - 1:
            part += r"(\.\d+)?"  # the fraction of a second
        part += tail
        if i == first_time:
            part += OFFSET
        tail = f"({part})?" if f == "??" else part
    return f"^{tail}$"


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


COMPLETED = "532"


def ism_step(action: CObject, path: str = "") -> tuple[str, list[CObject], str | None]:
    """Section 9.13: the ISM_TRANSITION an action is exported with, as (current_state code, the template's
    ISM_TRANSITION nodes it can match, careflow_step code or None).

    A row of an action means the action was carried out, so the state is completed, in the template's careflow
    step whose state is completed. When the template keeps more than one completed step, the row cannot say which,
    so no careflow step is written, which the template must allow. When it keeps one step only, it fixes the step.
    """
    steps = action.children("ism_transition")
    if not steps:
        return COMPLETED, [], None

    def states(step: CObject) -> list[str]:
        return [c for cs in step.children("current_state") for dc in cs.children("defining_code") for c in dc.codes]

    def careflow(step: CObject) -> str | None:
        codes = [c for cf in step.children("careflow_step") for dc in cf.children("defining_code") for c in dc.codes]
        return codes[0] if len(codes) == 1 else None

    def name(step: CObject) -> str:
        code = careflow(step)
        return action.root_terms(code) if code else rubric((states(step) or ["?"])[0])

    completed = [s for s in steps if not states(s) or COMPLETED in states(s)]
    if len(completed) == 1:
        return COMPLETED, completed, careflow(completed[0])
    if len(completed) > 1:
        required = [name(s) for s in completed if (s.attribute("careflow_step") or None) and s.attribute("careflow_step").required]
        if required:
            raise TemplateError(f"{path}: more than one careflow step is completed ({', '.join(name(s) for s in completed)}), "
                                "and the template requires a careflow step. A contract template must keep one completed "
                                "step (section 9.13).")
        return COMPLETED, completed, None
    if len(steps) == 1:
        codes = states(steps[0])
        if len(codes) != 1:
            raise TemplateError(f"{path}: the only careflow step allows more than one state; a contract template must "
                                "fix it (section 9.13).")
        return codes[0], steps, careflow(steps[0])
    raise TemplateError(f"{path}: no careflow step is completed ({', '.join(name(s) for s in steps)}). A row of an "
                        "action means the action was carried out, so a contract template must keep a completed step, "
                        "or one step only (section 9.13).")


class Compiler:
    def __init__(self, template: Template):
        self.template = template
        self.tables: list[Table] = []
        self.namers: dict[str, Namer] = {}
        self.table_names = Namer()
        self.shared: dict[tuple[str, str], object] = {}  # (table, path relative to the event) -> binding or table
        self.warnings: list[str] = []
        self.errors: list[str] = []  # section 8.1: what the template leaves open or the specification cannot hold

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
        # Section 9.10: the first number from 2 that gives a name of its own.
        candidate = finish(f"{name}_2")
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
        if self.errors:
            problems = list(dict.fromkeys(self.errors))
            raise TemplateError(f"{self.template.template_id}: the template cannot be compiled into a contract "
                                f"(section 8.1):\n" + "\n".join(f"- {p}" for p in problems))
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
        elif item.kind == "ARCHETYPE_SLOT":
            pass
        else:
            self.errors.append(f"{path}: {item.rm_type} in content is not supported (section 9.1).")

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
        elif entry.rm_type == "ACTION":
            self._action(entry, t, path)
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

    def _action(self, entry: CObject, t: Table, path: str) -> None:
        """Section 9.13: one row is one action that was carried out, with its time and its description."""
        a = entry.attribute("instruction_details")
        if a is not None and a.required:
            raise TemplateError(f"{path}: the template requires instruction_details, which a contract leaves out "
                                "(section 9.13).")
        _, steps, _ = ism_step(entry, path)
        for attr in ("transition", "reason"):
            if any(st.attribute(attr) is not None and st.attribute(attr).required for st in steps):
                raise TemplateError(f"{path}: the template requires the {attr} of the ISM transition, which a "
                                    "contract leaves out (section 9.13).")
        t.time_column = self.namers[t.name].soft_reserve("time")
        t.columns.append(Column("time", "timestamp", quote(("ACTION", "time")), required=True, options=dict(TZ)))
        for s in entry.children("description"):
            self._structure(s, t, [], entry.attribute("description").required,
                            f"{path}/description[{s.node_id}]", "description")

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
                self.errors.append(f"{path}: an event refers to {ev.target_path}, which the template does not have (section 9.9).")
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

    def _structure(self, node: CObject, t: Table, parts: list[str], required: bool, path: str,
                   rel: str) -> list[tuple[CObject, list[str], list[Table]]]:
        """The items of a structure or cluster; returns each item that has a value in the row, or in tables
        below it, with its columns and those tables."""
        merged = []
        for attr in node.attributes:
            if attr.name not in ("items", "item", "rows"):
                continue
            children = []
            for child in attr.children:
                # The existence of `items` is 0..1 in the RM; an element's own occurrences say whether it is required.
                start, tables = len(t.columns), set(t.children)
                self._item(child, t, parts, required, f"{path}/{attr.name}", rel, attr.ordered)
                cols = [c.name for c in t.columns[start:]]
                new = [c for k, c in t.children.items() if k not in tables]
                if cols:
                    children.append((cols, [c.name for c in new]))
                if cols or new:
                    merged.append((child, cols, new))
            self._cardinality(node, attr, t, children)
        return merged

    def _mandatory(self, node: CObject, t: Table, own: list[str],
                   merged: list[tuple[CObject, list[str], list[Table]]], below: list[Table]) -> None:
        """Section 9.2: an optional cluster merged into its parent has its mandatory items whenever it has a
        value, in its own columns or in rows of the tables below it. A mandatory item has its value in its
        columns, or in rows of its own tables."""
        needed = [(child, cols, tables) for child, cols, tables in merged if child.occurrences.min >= 1]
        if not needed or not (own or below):
            return

        def absent(cols: list[str], tables: list[Table]) -> str:
            words = [f"p.{c} IS NULL" for c in cols]
            words += [f"NOT EXISTS (SELECT 1 FROM {b.name} AS b WHERE b.{b.parent_column} = p.id)" for b in tables]
            return f"({' AND '.join(words)})"

        missing = " OR ".join(absent(cols, tables) for _child, cols, tables in needed)
        names = ", ".join(child.name for child, _cols, _tables in needed)
        if own:
            label = finish(f"{'_'.join([t.name, snake(node.name)])}_mandatory")
            t.rules.append(Rule(label, f"{node.name}: when it has a value, so do {names}.",
                                f"SELECT COUNT(*) FROM {{object}} AS p WHERE ({' OR '.join(f'p.{c} IS NOT NULL' for c in own)}) "
                                f"AND ({missing})"))
        for child in below:
            rows_missing = missing
            child.rules.append(Rule(finish(f"{child.name}_parent_mandatory"),
                                    f"A row of {child.name} gives {node.name} a value, so its parent row has {names}.",
                                    f"SELECT COUNT(*) FROM {{object}} AS c JOIN {t.name} AS p ON c.{child.parent_column} = p.id "
                                    f"WHERE {rows_missing}"))

    def _cardinality(self, node: CObject, attr, t: Table, children: list[tuple[list[str], list[str]]]) -> None:
        """Section 9.2: when the template lists more objects than the attribute's cardinality allows, at most
        that many of those merged into the row have a value."""
        upper = attr.cardinality.upper if attr.multiple and attr.cardinality else None
        if upper is None or len(children) <= upper:
            return
        count = " + ".join(f"CASE WHEN {' OR '.join(f'{c} IS NOT NULL' for c in cols)} THEN 1 ELSE 0 END"
                           for cols, _below in children)
        label = "_".join([t.name, snake(node.name), attr.name])
        t.rules.append(Rule(finish(f"{label}_cardinality"),
                            f"{node.name}: at most {upper} of its {attr.name} have a value.",
                            f"SELECT COUNT(*) FROM {{object}} WHERE ({count}) > {upper}"))
        t.exclusive.append((upper, children))

    def _item(self, node: CObject, t: Table, parts: list[str], required: bool, base: str, rel: str,
              ordered: bool) -> None:
        if node.kind == "ARCHETYPE_SLOT":
            return  # an unfilled slot has no columns
        if node.kind == "ARCHETYPE_INTERNAL_REF":
            target = self.template.resolve(node)
            if target is None:
                self.errors.append(f"{base}: a reference to {node.target_path}, which the template does not have (section 9.2).")
                return
            node = target
        path = f"{base}[{node.archetype_node_id}]"
        # The path within the event, with the name: siblings that share a node id or an archetype id are
        # different nodes when the template names them apart, as in an openEHR path (section 9.9).
        key = f"{rel}/{node.archetype_node_id}[{node.name}]"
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
                self._coded_name(node, child, [name], True)
                self._structure(node, child, [], True, path, key)
            else:
                start, tables = len(t.columns), set(t.children)
                column = self._coded_name(node, t, parts + [name], False)
                present = required and node.occurrences.min >= 1
                merged = self._structure(node, t, parts + [name], present, path, key)
                self._name_set_with(node, t, column, t.columns[start + 1:])
                if not present:
                    below = [c for k, c in t.children.items() if k not in tables]
                    self._mandatory(node, t, [c.name for c in t.columns[start:]], merged, below)
        elif node.rm_type == "ELEMENT":
            if node.occurrences.max > 1:
                child = self._table(f"{t.name}_{name}", "ELEMENT", self._describe(node, path), path, node, t,
                                    ordered=ordered)
                t.children[id(node)] = child
                self.shared[(t.name, key)] = child
                self._coded_name(node, child, [name], True)
                b = self._element(node, child, [name], True, path)
                if b:
                    child.bindings[id(node)] = b
            else:
                start = len(t.columns)
                column = self._coded_name(node, t, parts + [name], False)
                b = self._element(node, t, parts + [name], required and node.occurrences.min >= 1, path)
                if b:
                    t.bindings[id(node)] = b
                    self.shared[(t.name, key)] = b
                self._name_set_with(node, t, column, t.columns[start + 1:])
        else:
            self.errors.append(f"{path}: {node.rm_type} inside a structure is not supported (section 9.8).")

    def _coded_name(self, node: CObject, t: Table, parts: list[str], required: bool) -> Column | None:
        """Section 9.7: a name that the template lets be one of several codes is a column of the node."""
        coded = node.name_codes()
        if coded is None or coded[1] is not None:
            return None
        names = self.namers[t.name].group(parts, len(parts) - 1, node.node_id, {"name": ["name"]})
        column = Column(names["name"], "string",
                        f"The name of this {node.name}, one of the names the template allows for it "
                        "(openEHR on SQL, section 9.7).", required=required, valid_values=list(coded[0]))
        t.columns.append(column)
        t.name_columns[id(node)] = column.name
        return column

    def _name_set_with(self, node: CObject, t: Table, column: Column | None, others: list[Column]) -> None:
        """The coded name of a node merged into its parent is set when the node has a value, and only then."""
        if column is None:
            return
        if not others:
            t.columns.remove(column)
            del t.name_columns[id(node)]
            return
        empty = " AND ".join(f"{c.name} IS NULL" for c in others)
        t.rules.append(Rule(f"{column.name}_set", f"{column.name} is set when {node.name} has a value, and only then.",
                            f"SELECT COUNT(*) FROM {{object}} WHERE ({column.name} IS NULL) <> ({empty})"))

    def _element(self, el: CObject, t: Table, parts: list[str], required: bool, path: str) -> Binding | None:
        values = [v for v in el.children("value") if v.rm_type]
        types = []
        for v in values:
            base = v.rm_type.split("<")[0]
            if base not in [x.rm_type.split("<")[0] for x in types]:
                types.append(v)
        if not types:
            self.errors.append(f"{path}: the element allows any data type; the template must say which (section 12.1).")
            return None
        kinds = [v.rm_type.split("<")[0] for v in types]
        loose = set(kinds) == {"DV_TEXT", "DV_CODED_TEXT"}
        if loose:
            types = [v for v in types if v.rm_type == "DV_CODED_TEXT"]
        node_index = len(parts) - 1
        groups = []
        supported = [v for v in types if _spec(v.rm_type.split("<")[0], v) or v.rm_type.startswith("DV_INTERVAL")
                     or v.rm_type == "DV_STATE"]
        for v in types:
            if v not in supported and v.rm_type == "DV_PARAGRAPH":
                self.errors.append(f"{path}: DV_PARAGRAPH is deprecated in the Reference Model; use DV_TEXT formatted "
                                     "as Markdown (section 12.1).")
            elif v not in supported:
                self.errors.append(f"{path}: {v.rm_type} is not supported (section 12.1).")
        choice = len(supported) > 1
        bound = _bound_of_bare_interval(supported)
        for v in supported:
            kind = v.rm_type.split("<")[0]
            gparts = parts + ([CHOICE_SUFFIX[kind]] if choice else [])
            g = self._group(el, v, t, gparts, node_index, required and not choice, f"{path}/value", loose,
                            bound if v.rm_type == "DV_INTERVAL" else None)
            if g:
                groups.append(g)
        if not groups:
            return None
        if choice:
            count = " + ".join(f"CASE WHEN {_has_value(g)} THEN 1 ELSE 0 END" for g in groups)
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
        if kind in ("DV_DATE", "DV_DATE_TIME", "DV_TIME") and partial_date(v):
            # Section 10.3: a value the template keeps partial is text in the form the template allows.
            pattern = partial_date(v)
            return [("value", [], "string", {"pattern": partial_regex(pattern)}, True)], {}, None, f", partial ({pattern})"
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
               path: str, loose: bool, bound: CObject | None = None) -> Group | None:
        kind = v.rm_type.split("<")[0]
        if kind == "DV_STATE":
            # Section 12.5: a state is its coded text. is_terminal is written from the template, never a column.
            coded = next(iter(v.children("value")), None) or CObject(
                "C_COMPLEX_OBJECT", "DV_CODED_TEXT", "", Interval(1, 1), parent=v, root=v.root)
            g = self._group(el, coded, t, parts, node_index, required, path, loose)
            if g is not None:
                g.rm_type, g.state = "DV_STATE", v
            return g
        namer = self.namers[t.name]
        inner = None
        fixed, codes, note = {}, None, ""
        if kind == "DV_INTERVAL":
            # Section 10.4: the bounds are constrained, or the parameter is given, or the one other type of the
            # element says what they hold.
            bounds = v.children("lower") or v.children("upper") or ([bound] if bound is not None else [])
            inner = bounds[0].rm_type if bounds else (v.rm_type[len("DV_INTERVAL<"):-1] if "<" in v.rm_type else None)
            spec_inner = _spec(inner, bounds[0] if bounds else None) if inner else []
            if inner is None:
                self.errors.append(f"{path}: the template does not say the type of the bounds of DV_INTERVAL "
                                     "(section 10.4).")
                return None
            if not spec_inner:
                self.errors.append(f"{path}: {v.rm_type} is not supported (section 12.1).")
                return None
            spec = [(f"{b}_{r}", [b] + s, lt, o, False) for b in ("lower", "upper") for (r, s, lt, o, _m) in spec_inner]
        else:
            spec, fixed, codes, note = self._layout(kind, v)
        names = namer.group(parts, node_index, el.node_id, {role: suffix for role, suffix, *_ in spec})
        self._rename(t)
        g = Group(v.rm_type if kind != "DV_INTERVAL" else "DV_INTERVAL", names, v, inner, fixed, codes)
        if kind == "DV_INTERVAL":
            explicit = {b: v.children(b)[0] for b in ("lower", "upper") if v.children(b)}
            g.bounds = explicit or ({"lower": bound, "upper": bound} if bound is not None else {})
        if kind == "DV_CODED_TEXT" and codes is None:
            g.value_set = value_set_of(v)
            for uri in _reference_sets(v) if g.value_set is None else []:
                self.errors.append(f"{path}: the referenceSetUri {uri!r} does not have the form {FHIR_EXPAND}<canonical url> "
                                     "(section 12.4). Only FHIR value sets are supported.")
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
                # The text of a local code, or of an external code the template gives a text for (section 12.1).
                key = c if dc.terminology == "local" else f"{dc.terminology}::{c}"
                local = root.terms.get(key, {}).get("text") if root else None
                if local:
                    words.append(f"{text} = {_sql(local)}")
                pairs.append(f"({' AND '.join(words)})")
        if pairs:
            t.rules.append(Rule(f"{label}_code", f"{el.name}: the code is one that the template allows, with its "
                                                 "terminology, and its text when the template gives one.",
                                f"SELECT COUNT(*) FROM {{object}} WHERE {code} IS NOT NULL AND NOT ({' OR '.join(pairs)})"))

    def _value_set_rule(self, el: CObject, url: str, cols: dict[str, str], t: Table, label: str) -> None:
        """Section 12.4: a code of a FHIR value set is a member of it, with its code system."""
        code, term = cols["code_string"], cols["terminology_id"]
        t.rules.append(Rule(
            f"{label}_value_set", f"{el.name}: the code is a member of the value set {url}, with its code system.",
            f"SELECT COUNT(*) FROM {{object}} AS r WHERE r.{code} IS NOT NULL AND NOT EXISTS (SELECT 1 FROM "
            f"{VALUE_SET_TABLE} AS m WHERE m.value_set = {_sql(url)} AND m.system = r.{term} AND m.code = r.{code})"))

    def _interval_rules(self, el: CObject, g: Group, t: Table) -> None:
        """Section 10.4: each bound is set whole, the lower bound is not greater than the upper, and two
        quantities have the same units."""
        cols = g.columns
        base = cols[next(iter(cols))].rsplit("_lower", 1)[0]
        for b in ("lower", "upper"):
            bound = [name for role, name in cols.items() if role.startswith(f"{b}_")]
            if b in g.bounds:
                # What the template says of the bound applies to its columns as to a value of its type.
                sub = Group(g.inner, {role[len(b) + 1:]: name for role, name in cols.items() if role.startswith(f"{b}_")},
                            g.bounds[b])
                self._constraints(el, g.bounds[b], g.inner, sub, t, False, False, [])
            if len(bound) > 1:
                t.rules.append(Rule(f"{base}_{b}_set_together", f"{el.name}: the columns of its {b} bound are all "
                                    "set, or all null.", f"SELECT COUNT(*) FROM {{object}} WHERE {_set_together(bound)}"))
        key = {"DV_QUANTITY": "magnitude", "DV_COUNT": "magnitude", "DV_ORDINAL": "value", "DV_SCALE": "value",
               "DV_DATE": "value", "DV_DATE_TIME": "value", "DV_TIME": "value"}.get(g.inner)
        if key:
            lower, upper = cols[f"lower_{key}"], cols[f"upper_{key}"]
        elif g.inner == "DV_PROPORTION":
            lower, upper = (f"{cols[f'{b}_numerator']} * 1.0 / NULLIF({cols[f'{b}_denominator']}, 0)"
                            for b in ("lower", "upper"))
        else:
            lower = upper = None  # A duration is an ISO 8601 string, which SQL cannot order (section 10.4).
        if lower:
            t.rules.append(Rule(f"{base}_order", f"{el.name}: the lower bound is not greater than the upper bound.",
                                f"SELECT COUNT(*) FROM {{object}} WHERE {lower} > {upper}"))
        if g.inner == "DV_QUANTITY":
            t.rules.append(Rule(f"{base}_same_units", f"{el.name}: both bounds have the same units.",
                                f"SELECT COUNT(*) FROM {{object}} WHERE {cols['lower_units']} <> {cols['upper_units']}"))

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

        if kind == "DV_INTERVAL":
            self._interval_rules(el, g, t)
        elif kind == "DV_CODED_TEXT":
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
        elif kind == "DV_MULTIMEDIA":
            # Section 12.1: the media types the template allows are the valid values of the column.
            media = [c for m in v.children("media_type") for c in m.codes]
            if media:
                col(cols["media_type_code_string"]).valid_values = media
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
        elif kind == "DV_DURATION":
            for val in v.children("value"):
                pattern = (val.primitive or {}).get("pattern")
                if pattern:
                    col(cols["value"]).options["pattern"] = duration_regex(pattern)
        elif kind == "DV_PROPORTION":
            types = _proportion_types(v)
            if "type" in cols and types:
                col(cols["type"]).valid_values = types
            t.rules.append(Rule(f"{label}_denominator", f"{el.name}: the denominator is not zero.",
                                f"SELECT COUNT(*) FROM {{object}} WHERE {cols['denominator']} = 0"))


def compile_template(template: Template) -> Contract:
    return Compiler(template).run()
