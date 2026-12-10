"""An entity-relationship diagram of a contract, in Mermaid.

The Data Contract CLI's Mermaid export marks keys with emoji and writes each attribute as name then type, which
Mermaid draws the wrong way round. This writes Mermaid's own form: type, name, then PK or FK.
"""

from __future__ import annotations

import re


def _id(name: str) -> str:
    return re.sub(r"\W", "_", name)


def to_mermaid(contract: dict) -> str:
    lines = ["erDiagram"]
    joins = []
    for s in contract.get("schema") or []:
        table = _id(s["name"])
        lines.append(f"    {table} {{")
        for p in s.get("properties") or []:
            keys = []
            if p.get("primaryKey"):
                keys.append("PK")
            for r in p.get("relationships") or []:
                if r.get("type") == "foreignKey" and "." in str(r.get("to", "")):
                    keys.append("FK")
                    joins.append((_id(r["to"].rsplit(".", 1)[0]), table, p["name"]))
            key = " " + ", ".join(dict.fromkeys(keys)) if keys else ""
            lines.append(f"        {_id(p.get('logicalType') or 'string')} {_id(p['name'])}{key}")
        lines.append("    }")
    for parent, child, column in joins:
        lines.append(f'    {parent} ||--o{{ {child} : "{column}"')
    return "\n".join(lines) + "\n"
