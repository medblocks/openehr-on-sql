"""The compiled contract: tables, columns, rules, and how each column binds to the template."""

from __future__ import annotations

from dataclasses import dataclass, field

from .opt import CObject, Template


@dataclass
class Column:
    name: str
    logical_type: str
    description: str = ""
    required: bool = False
    options: dict = field(default_factory=dict)
    valid_values: list | None = None
    primary_key: bool = False
    unique: bool = False
    foreign_key: str | None = None
    value_set: str | None = None  # the canonical URL of the FHIR value set the column's codes come from (section 12.4)


@dataclass
class Group:
    """The columns of one data value type of an element."""

    rm_type: str
    columns: dict[str, str]  # role -> column name, such as {"magnitude": "weight_magnitude"}
    constraint: CObject | None = None
    inner: str | None = None  # the type of the bounds of a DV_INTERVAL
    fixed: dict[str, str] = field(default_factory=dict)  # role -> the value the template fixes, such as {"units": "mm[Hg]"}
    codes: dict[str, str] | None = None  # local codes held by their text (section 12.1): text -> code
    value_set: str | None = None  # the canonical URL of a FHIR value set that the codes come from (section 12.4)
    state: CObject | None = None  # DV_STATE: the template's constraint, for is_terminal (section 12.5)
    bounds: dict[str, CObject] = field(default_factory=dict)  # DV_INTERVAL: the constraint on each bound (section 10.4)


@dataclass
class Binding:
    """How one ELEMENT of the template maps to columns of its table."""

    element: CObject
    groups: list[Group]
    loose_coded: bool = False  # DV_TEXT or DV_CODED_TEXT in one group (section 12.2)


@dataclass
class Rule:
    id: str
    description: str
    query: str | None = None  # an SQL rule, with {object} for the table
    duplicate_of: list[str] | None = None  # a duplicateValues rule over these columns


@dataclass
class Table:
    name: str
    rm_type: str
    description: str
    path: str  # the node's path in the template, for messages
    node: CObject | None = None
    parent: Table | None = None
    parent_column: str | None = None
    ordered: bool = False  # has a position column
    unique_parent: bool = False  # a slot that does not repeat
    columns: list[Column] = field(default_factory=list)
    rules: list[Rule] = field(default_factory=list)
    bindings: dict[int, Binding] = field(default_factory=dict)  # id(ELEMENT) -> binding
    children: dict[int, Table] = field(default_factory=dict)  # id(node) -> table below this one
    # Section 9.2: at most n of these objects have a value; each is its columns and the tables below it.
    exclusive: list[tuple[int, list[tuple[list[str], list[str]]]]] = field(default_factory=list)
    name_columns: dict[int, str] = field(default_factory=dict)  # id(node) -> the column of its coded name (section 9.7)
    events: list[CObject] = field(default_factory=list)  # OBSERVATION: the events of the template
    default_event: int | None = None  # the event that an empty event column means (section 9.9)
    # The columns that the specification defines. Each is named `oe_<name>` when a column of the template
    # takes its name (section 9.10).
    position_column: str | None = None
    event_column: str | None = None
    time_column: str | None = None
    width_column: str | None = None
    activity: CObject | None = None  # INSTRUCTION: the one activity of the template, merged into the row (section 9.11)
    single_entry: bool = False  # the template allows the entry once: the rows of one composition are one entry

    def column(self, name: str) -> Column | None:
        for c in self.columns:
            if c.name == name:
                return c
        return None


@dataclass
class Contract:
    template: Template
    tables: list[Table]
    warnings: list[str] = field(default_factory=list)

    @property
    def id(self) -> str:
        return f"openehr-on-sql:{self.template.template_id}"

    def table(self, name: str) -> Table:
        for t in self.tables:
            if t.name == name:
                return t
        raise KeyError(name)

    @property
    def value_sets(self) -> list[str]:
        """The canonical URLs of the FHIR value sets that the contract checks codes against, in order (section 12.4)."""
        out: list[str] = []
        for t in self.tables:
            for c in t.columns:
                if c.value_set and c.value_set not in out:
                    out.append(c.value_set)
        return out

    def children_of(self, table: Table) -> list[Table]:
        return [t for t in self.tables if t.parent is table]
