"""Generate section 17 of the specification, the Reference Model mapping.

The script reads the Reference Model (RM 1.1.0) and BASE (1.2.0) from their BMM
files, and the decision for each attribute from docs/rm-decisions.yaml. It writes
one AsciiDoc table for each class, between the two markers in its page.

The script fails when an attribute of a listed class has no decision.

Run: uv run scripts/rm_mapping.py
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "docs" / "modules" / "openehr_on_sql" / "pages" / "rm_mapping.adoc"
BEGIN = "// BEGIN GENERATED: uv run scripts/rm_mapping.py"
END = "// END GENERATED"

Class = dict[str, Any]
Decision = dict[str, Any]


def load_classes() -> dict[str, Class]:
    """The classes and primitive types of BASE and RM, RM last so that it wins."""
    classes: dict[str, Class] = {}
    for name in ("openehr_base_1.2.0", "openehr_rm_1.1.0"):
        bmm = json.loads((ROOT / "sources" / "openehr-bmm" / f"{name}.bmm.json").read_text("utf-8"))
        classes.update(bmm.get("primitive_types") or {})
        classes.update(bmm.get("class_definitions") or {})
    return classes


def plain(name: str) -> str:
    """A generic ancestor such as "Interval<T>" names the class "Interval"."""
    return re.sub(r"<.*$", "", name)


def lineage(classes: dict[str, Class], name: str) -> list[str]:
    """The class and its ancestors, nearest first."""
    order: list[str] = []
    queue = [name]
    while queue:
        current = plain(queue.pop(0))
        if current == "" or current in order:
            continue
        order.append(current)
        queue.extend(classes.get(current, {}).get("ancestors") or [])
    return order


def attributes(classes: dict[str, Class], name: str) -> dict[str, tuple[str, dict[str, Any]]]:
    """Every attribute of the class, its own first. A redefinition hides the inherited one."""
    found: dict[str, tuple[str, dict[str, Any]]] = {}
    for cls in lineage(classes, name):
        for attribute, prop in (classes.get(cls, {}).get("properties") or {}).items():
            found.setdefault(attribute, (cls, prop))
    return found


def decision_for(
    classes: dict[str, Class], decisions: dict[str, Any], name: str, attribute: str
) -> Decision | None:
    for cls in lineage(classes, name):
        entry = decisions.get(cls)
        if entry is None:
            continue
        own = (entry.get("attributes") or {}).get(attribute)
        if own is not None:
            return own
        if entry.get("all") is not None:
            return entry["all"]
    return None


def type_name(definition: Any) -> str:
    if isinstance(definition, str):
        return definition
    if isinstance(definition.get("root_type"), str):
        parameters = definition.get("generic_parameters") or []
        return f"{definition['root_type']}<{', '.join(type_name(p) for p in parameters)}>"
    inner = definition.get("type")
    if isinstance(definition.get("container_type"), str):
        return f"{definition['container_type']}<{type_name(inner if inner is not None else definition.get('type_def'))}>"
    return type_name(inner if inner is not None else "?")


def occurrences(prop: dict[str, Any]) -> str:
    if prop.get("_type") == "P_BMM_CONTAINER_PROPERTY":
        cardinality = prop.get("cardinality") or {}
        lower = cardinality.get("lower", 0)
        upper = "*" if cardinality.get("upper_unbounded") is True else cardinality.get("upper", "*")
        return f"{lower}..{upper}"
    return "1..1" if prop.get("is_mandatory") is True else "0..1"


def type_of(prop: dict[str, Any]) -> str:
    definition = prop.get("type_def")
    if definition is None:
        definition = prop.get("type", "?")
    return type_name(definition)


def cell(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "").replace("|", "\\|")).strip()


def code(text: str) -> str:
    """Monospace; literal when the text holds a character AsciiDoc would read, such as < or *."""
    if re.search(r"[<>*{}\[\]#^~+\\']|(?<!\w)_|_(?!\w)", text):
        return f"`+{text}+`"
    return f"`{text}`"


def star(text: str) -> str:
    """A * on its own could start bold text."""
    return text.replace("*", "++*++")


NUMBER = r"\d+(?:\.\d+)*"


def section_targets() -> dict[str, str]:
    """Each section number of the specification, as the target of an xref."""
    targets: dict[str, str] = {}
    for page in sorted(TARGET.parent.glob("*.adoc")):
        for line in page.read_text("utf-8").splitlines():
            match = re.match(rf"(=+) (({NUMBER})\.? .*)$", line)
            if match is None:
                continue
            title_id = "_" + re.sub(r"[ .\-]+", "_", re.sub(r"[^ \w\-.]+", "", match.group(2).lower())).rstrip("_")
            fragment = "" if len(match.group(1)) == 1 else f"#{title_id}"
            targets[match.group(3)] = f"{page.name}{fragment}"
    return targets


def link_sections(text: str, targets: dict[str, str]) -> str:
    """Turn "section 3.3" and "sections 9 to 12" into links to those sections."""

    def link(number: str, label: str) -> str:
        target = targets.get(number)
        return label if target is None else f"xref:{target}[{label}]"

    text = re.sub(
        rf"\b(sections )({NUMBER}(?:(?:, | and | or | to ){NUMBER})+)",
        lambda m: m.group(1) + re.sub(NUMBER, lambda n: link(n.group(0), n.group(0)), m.group(2)),
        text,
    )
    return re.sub(rf"\b(section ({NUMBER}))\b", lambda m: link(m.group(2), m.group(1)), text)


def summary(documentation: str | None) -> str:
    """The first paragraph of the class documentation, as one line."""
    first = re.split(r"\n\s*\n", documentation or "")[0]
    return re.sub(r"\s+", " ", first).strip()


def mapping(classes: dict[str, Class], decisions: dict[str, Any]) -> tuple[list[str], list[str]]:
    """The lines of the section, and the attributes that have no decision."""
    missing: list[str] = []
    lines: list[str] = []
    targets = section_targets()
    section = ""
    for name, entry in decisions.items():
        cls = classes.get(name)
        if cls is None:
            missing.append(f"{name}: not a class of RM 1.1.0 or BASE 1.2.0")
            continue
        if entry["section"] != section:
            section = entry["section"]
            lines += [f"== {section}", ""]
        ancestors = [a for a in cls.get("ancestors") or [] if a != "Any"]
        lines += [f"=== {name}{' (abstract)' if cls.get('is_abstract') is True else ''}", ""]
        text = summary(cls.get("documentation"))
        if text:
            lines += ["____", text, "____", ""]
        if ancestors:
            lines += [f"Inherits from {', '.join(code(a) for a in ancestors)}.", ""]
        found = attributes(classes, name)
        if not found:
            every = entry.get("all")
            lines += [
                "No attributes of its own."
                if every is None
                else f"No attributes. {every['treatment']}: {link_sections(cell(every.get('reason')), targets)}",
                "",
            ]
            continue
        lines += [
            '[%header%autowidth.stretch,cols="7*a"]',
            "|===",
            "|attribute |from |occurrences |type |treatment |columns |reason",
        ]
        for attribute, (declared_in, prop) in found.items():
            decision = decision_for(classes, decisions, name, attribute)
            if decision is None:
                missing.append(f"{name}.{attribute}")
                continue
            origin = "" if declared_in == name else declared_in
            columns = "" if decision.get("columns") is None else code(decision["columns"])
            lines.append(
                f"|{code(attribute)} |{origin} |{star(occurrences(prop))} |{code(cell(type_of(prop)))} "
                f"|{decision['treatment']} |{columns} |{link_sections(cell(decision.get('reason')), targets)}"
            )
        lines += ["|===", ""]
    return lines, missing


def main() -> int:
    classes = load_classes()
    decisions = yaml.safe_load((ROOT / "docs" / "rm-decisions.yaml").read_text("utf-8"))["classes"]
    lines, missing = mapping(classes, decisions)
    if missing:
        print("No decision for:\n  " + "\n  ".join(missing), file=sys.stderr)
        return 1

    document = TARGET.read_text("utf-8")
    start = document.find(BEGIN)
    stop = document.find(END)
    if start < 0 or stop < start:
        print(f"The document has no markers:\n  {BEGIN}\n  {END}", file=sys.stderr)
        return 1
    content = "\n".join(lines)
    TARGET.write_text(f"{document[: start + len(BEGIN)]}\n\n{content}\n{document[stop:]}", "utf-8")
    print(f"Wrote {len(decisions)} classes into {TARGET.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
