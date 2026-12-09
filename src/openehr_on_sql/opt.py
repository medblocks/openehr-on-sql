"""Read an operational template (ADL 1.4 OPT, XML) into a tree of constraint objects."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from lxml import etree

NS = "http://schemas.openehr.org/v1"
XSI = "http://www.w3.org/2001/XMLSchema-instance"


@dataclass
class Interval:
    lower: float | int | str | None = None
    upper: float | int | str | None = None
    lower_included: bool = True
    upper_included: bool = True

    @property
    def max(self) -> float:
        return float("inf") if self.upper is None else float(self.upper)

    @property
    def min(self) -> float:
        return 0 if self.lower is None else float(self.lower)


@dataclass
class QuantityItem:
    units: str
    magnitude: Interval | None = None
    precision: Interval | None = None


@dataclass
class OrdinalItem:
    value: int | float
    terminology: str
    code: str


@dataclass
class CAttribute:
    name: str
    multiple: bool
    existence: Interval
    cardinality: Interval | None
    children: list[CObject] = field(default_factory=list)
    ordered: bool = True  # the cardinality's is_ordered; ADL's default is ordered

    @property
    def required(self) -> bool:
        return self.existence.min >= 1


@dataclass
class CObject:
    """One constraint object: C_COMPLEX_OBJECT, C_ARCHETYPE_ROOT, a primitive, a slot, a reference."""

    kind: str
    rm_type: str
    node_id: str
    occurrences: Interval
    attributes: list[CAttribute] = field(default_factory=list)
    archetype_id: str | None = None
    terms: dict[str, dict[str, str]] = field(default_factory=dict)
    # Constraints of the specialised kinds.
    terminology: str | None = None  # C_CODE_PHRASE
    codes: list[str] = field(default_factory=list)  # C_CODE_PHRASE
    reference_set: str | None = None  # C_CODE_REFERENCE
    quantity: list[QuantityItem] = field(default_factory=list)  # C_DV_QUANTITY
    quantity_property: str | None = None  # C_DV_QUANTITY: the openEHR code of the physical property
    ordinals: list[OrdinalItem] = field(default_factory=list)  # C_DV_ORDINAL
    primitive: dict | None = None  # C_PRIMITIVE_OBJECT: {"type", "list", "range", "pattern"}
    target_path: str | None = None  # ARCHETYPE_INTERNAL_REF
    parent: CObject | None = field(default=None, repr=False)
    root: CObject | None = field(default=None, repr=False)  # the archetype root that owns the node

    def attribute(self, name: str) -> CAttribute | None:
        for a in self.attributes:
            if a.name == name:
                return a
        return None

    def children(self, name: str) -> list[CObject]:
        a = self.attribute(name)
        return a.children if a else []

    @property
    def is_root(self) -> bool:
        return self.kind == "C_ARCHETYPE_ROOT" or self.archetype_id is not None

    @property
    def archetype_node_id(self) -> str:
        return self.archetype_id or self.node_id

    def term(self, key: str = "text") -> str | None:
        root = self if self.is_root else self.root
        if root is None:
            return None
        # An archetype root has the archetype's concept code: at0000, or another code in some older archetypes.
        code = (self.node_id if self.node_id in root.terms else "at0000") if self.is_root else self.node_id
        return root.terms.get(code, {}).get(key)

    def root_terms(self, code: str) -> str:
        """The text of a local code of the archetype that owns this node."""
        root = self if self.is_root else self.root
        return (root.terms.get(code, {}).get("text") if root else None) or code

    @property
    def name(self) -> str:
        """The node's name: the template's name constraint when it has one, else the term text."""
        for name_obj in self.children("name"):
            for value in name_obj.children("value"):
                if value.primitive and value.primitive.get("list"):
                    return value.primitive["list"][0]
            for code in name_obj.children("defining_code"):
                if code.codes and code.terminology == "local":
                    text = (self if self.is_root else self.root).terms.get(code.codes[0], {}).get("text")
                    if text:
                        return text
        return self.term() or self.rm_type.lower()

    def name_codes(self) -> tuple[dict[str, str], str | None] | None:
        """A name that the template constrains to local codes (section 9.7): the codes by their text, and the
        code the template fixes, or None when the name is a choice between the codes."""
        for name_obj in self.children("name"):
            if name_obj.rm_type != "DV_CODED_TEXT":
                continue
            codes = [c for dc in name_obj.children("defining_code") if dc.terminology == "local" for c in dc.codes]
            if not codes:
                continue
            by_text = {self.root_terms(c): c for c in codes}
            fixed = [v.primitive["list"] for v in name_obj.children("value") if v.primitive and v.primitive.get("list")]
            if len(codes) == 1:
                return by_text, codes[0]
            if fixed and len(fixed[0]) == 1 and fixed[0][0] in by_text:
                return by_text, by_text[fixed[0][0]]
            return by_text, None
        return None


@dataclass
class Template:
    template_id: str
    concept: str
    language: str
    definition: CObject
    xml: bytes

    def resolve(self, ref: CObject) -> CObject | None:
        """Find the target of an ARCHETYPE_INTERNAL_REF inside the archetype root that owns it."""
        root = ref.root
        if root is None or not ref.target_path:
            return None
        node = root
        for step in [s for s in ref.target_path.split("/") if s]:
            attr, _, pred = step.partition("[")
            pred = pred.rstrip("]")
            found = None
            for child in node.children(attr):
                if not pred or child.node_id == pred or child.archetype_id == pred:
                    found = child
                    break
            if found is None:
                return None
            node = found
        return node


def _t(el, name: str) -> str | None:
    child = el.find(f"{{{NS}}}{name}")
    return child.text if child is not None else None


def _number(text: str | None):
    if text is None:
        return None
    try:
        return int(text)
    except ValueError:
        try:
            return float(text)
        except ValueError:
            return text


def _interval(el) -> Interval | None:
    if el is None:
        return None
    lower_unbounded = _t(el, "lower_unbounded") == "true"
    upper_unbounded = _t(el, "upper_unbounded") == "true"
    return Interval(
        lower=None if lower_unbounded else _number(_t(el, "lower")),
        upper=None if upper_unbounded else _number(_t(el, "upper")),
        lower_included=_t(el, "lower_included") != "false",
        upper_included=_t(el, "upper_included") != "false",
    )


def _xsi_type(el) -> str:
    return (el.get(f"{{{XSI}}}type") or "").split(":")[-1]


def _primitive(item) -> dict:
    kind = _xsi_type(item)
    out: dict = {"type": kind}
    lst = [li.text for li in item.findall(f"{{{NS}}}list")]
    if lst:
        out["list"] = [_number(v) if kind in ("C_INTEGER", "C_REAL") else v for v in lst]
    rng = _interval(item.find(f"{{{NS}}}range"))
    if rng:
        out["range"] = rng
    pattern = _t(item, "pattern")
    if pattern:
        out["pattern"] = pattern
    if kind == "C_BOOLEAN":
        out["true_valid"] = _t(item, "true_valid") != "false"
        out["false_valid"] = _t(item, "false_valid") != "false"
    return out


def _object(el, parent: CObject | None, root: CObject | None) -> CObject:
    kind = _xsi_type(el) or "C_COMPLEX_OBJECT"
    obj = CObject(
        kind=kind,
        rm_type=_t(el, "rm_type_name") or "",
        node_id=_t(el, "node_id") or "",
        occurrences=_interval(el.find(f"{{{NS}}}occurrences")) or Interval(1, 1),
        parent=parent,
        root=root,
    )
    aid = el.find(f"{{{NS}}}archetype_id")
    if aid is not None:
        obj.archetype_id = _t(aid, "value")
        for td in el.findall(f"{{{NS}}}term_definitions"):
            obj.terms[td.get("code")] = {i.get("id"): (i.text or "") for i in td.findall(f"{{{NS}}}items")}
    owner = obj if obj.archetype_id else root

    if kind == "C_CODE_PHRASE":
        tid = el.find(f"{{{NS}}}terminology_id")
        obj.terminology = _t(tid, "value") if tid is not None else None
        obj.codes = [c.text for c in el.findall(f"{{{NS}}}code_list")]
    elif kind == "C_CODE_REFERENCE":
        obj.reference_set = _t(el, "referenceSetUri")
    elif kind == "C_DV_QUANTITY":
        prop = el.find(f"{{{NS}}}property")
        obj.quantity_property = _t(prop, "code_string") if prop is not None else None
        for li in el.findall(f"{{{NS}}}list"):
            obj.quantity.append(
                QuantityItem(
                    units=_t(li, "units") or "",
                    magnitude=_interval(li.find(f"{{{NS}}}magnitude")),
                    precision=_interval(li.find(f"{{{NS}}}precision")),
                )
            )
    elif kind == "C_DV_ORDINAL":
        for li in el.findall(f"{{{NS}}}list"):
            code = li.find(f"{{{NS}}}symbol/{{{NS}}}defining_code")
            obj.ordinals.append(
                OrdinalItem(
                    value=_number(_t(li, "value")),
                    terminology=_t(code.find(f"{{{NS}}}terminology_id"), "value"),
                    code=_t(code, "code_string"),
                )
            )
    elif kind == "C_PRIMITIVE_OBJECT":
        item = el.find(f"{{{NS}}}item")
        obj.primitive = _primitive(item) if item is not None else {"type": "any"}
    elif kind == "ARCHETYPE_INTERNAL_REF":
        obj.target_path = _t(el, "target_path")

    for a in el.findall(f"{{{NS}}}attributes"):
        attr = CAttribute(
            name=_t(a, "rm_attribute_name") or "",
            multiple=_xsi_type(a) == "C_MULTIPLE_ATTRIBUTE",
            existence=_interval(a.find(f"{{{NS}}}existence")) or Interval(1, 1),
            cardinality=_interval(a.find(f"{{{NS}}}cardinality/{{{NS}}}interval")),
            ordered=_t(a.find(f"{{{NS}}}cardinality"), "is_ordered") != "false"
            if a.find(f"{{{NS}}}cardinality") is not None else True,
        )
        attr.children = [_object(c, obj, owner) for c in a.findall(f"{{{NS}}}children")]
        obj.attributes.append(attr)
    return obj


def read_template(path: str | Path) -> Template:
    xml = Path(path).read_bytes()
    doc = etree.fromstring(xml)
    lang = doc.find(f"{{{NS}}}language")
    definition = doc.find(f"{{{NS}}}definition")
    return Template(
        template_id=_t(doc.find(f"{{{NS}}}template_id"), "value"),
        concept=_t(doc, "concept") or "",
        language=_t(lang, "code_string") if lang is not None else "en",
        definition=_object(definition, None, None),
        xml=xml,
    )
