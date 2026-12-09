"""Write a compiled contract as an ODCS v3.2.0 data contract (section 8.1)."""

from __future__ import annotations

import yaml

from . import __version__
from .model import Column, Contract, Table


def _property(c: Column) -> dict:
    p: dict = {"name": c.name, "logicalType": c.logical_type}
    if c.options:
        p["logicalTypeOptions"] = dict(c.options)
    if c.description:
        p["description"] = c.description
    p["required"] = c.required
    if c.primary_key:
        p["primaryKey"] = True
        p["primaryKeyPosition"] = 1
    if c.unique:
        p["unique"] = True
    if c.value_set:
        p["authoritativeDefinitions"] = [{"type": "valueSet", "url": c.value_set}]
    if c.foreign_key:
        p["relationships"] = [{"type": "foreignKey", "to": c.foreign_key}]
    if c.valid_values:
        p["quality"] = [{
            "id": f"{c.name}_valid_values",
            "description": f"{c.name} is one of the values that the template allows.",
            "metric": "invalidValues",
            "arguments": {"validValues": list(c.valid_values)},
            "mustBe": 0,
        }]
    return p


def _schema(t: Table) -> dict:
    s: dict = {"name": t.name, "logicalType": "object", "description": t.description}
    s["properties"] = [_property(c) for c in t.columns]
    quality = []
    for r in t.rules:
        if r.duplicate_of:
            quality.append({"id": r.id, "description": r.description, "metric": "duplicateValues",
                            "arguments": {"properties": list(r.duplicate_of)}, "mustBe": 0})
        else:
            quality.append({"id": r.id, "description": r.description, "type": "sql", "query": r.query, "mustBe": 0})
    if quality:
        s["quality"] = quality
    return s


def to_odcs(contract: Contract) -> dict:
    t = contract.template
    return {
        "apiVersion": "v3.2.0",
        "kind": "DataContract",
        "id": contract.id,
        "name": t.concept or t.template_id,
        "version": "0.1.0",
        "status": "draft",
        "description": {
            "purpose": f"The tables or views of the openEHR template {t.template_id}, compiled by openehr-on-sql {__version__}.",
        },
        "schema": [_schema(table) for table in contract.tables],
    }


class _Dumper(yaml.SafeDumper):
    pass


def _str(dumper, data: str):
    style = "|" if "\n" in data else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", data, style=style)


_Dumper.add_representer(str, _str)


def dump(contract: Contract) -> str:
    return dump_dict(to_odcs(contract))


def dump_dict(contract: dict) -> str:
    return yaml.dump(contract, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=120)
