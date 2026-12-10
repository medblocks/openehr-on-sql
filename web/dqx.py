"""DQX checks for one table of a contract compiled by openehr-on-sql.

The Data Contract CLI's DQX export passes on only the rules already written as DQX checks (engine: dqx); a compiled
contract has none, so it writes an empty list. This module writes the checks from the contract's own rules instead:

    required                    is_not_null
    unique, primaryKey          is_unique
    a foreignKey relationship   foreign_key
    invalidValues               is_in_list
    logicalTypeOptions pattern  regex_match
    logicalTypeOptions minimum  is_not_less_than
    duplicateValues             is_unique on the columns together
    an SQL rule on one row      sql_expression, with negate: the rule's condition is what a row must not meet
    an SQL rule that a group    is_unique on the grouped columns, with the rule's filter
      appears at most once

A rule of any other shape is listed in a comment at the top, so nothing is dropped silently.
"""

from __future__ import annotations

import re

import yaml

ROW_RULE = re.compile(r"^SELECT COUNT\(\*\) FROM \{object\} WHERE (?P<cond>.+)$", re.S)
ONCE_RULE = re.compile(
    r"^SELECT COUNT\(\*\) FROM \(SELECT (?P<cols>[\w, ]+) FROM \{object\}(?: WHERE (?P<filter>.+?))? "
    r"GROUP BY (?P=cols) HAVING COUNT\(\*\) > 1\) AS \w+$", re.S)
SUBQUERY = re.compile(r"\b(SELECT|FROM|JOIN)\b", re.I)


class _Dumper(yaml.SafeDumper):
    def ignore_aliases(self, data):
        return True


def _check(name: str, function: str, arguments: dict, msg: str | None = None, filter: str | None = None) -> dict:
    check: dict = {"name": name, "criticality": "error"}
    if filter:
        check["filter"] = filter
    check["check"] = {"function": function, "arguments": arguments}
    if msg:
        check["user_metadata"] = {"description": msg}
    return check


def to_dqx(contract: dict, table: str) -> str:
    schema = next(s for s in contract.get("schema") or [] if s["name"] == table)
    checks: list[dict] = []
    skipped: list[str] = []

    for p in schema.get("properties") or []:
        col = p["name"]
        if p.get("required"):
            checks.append(_check(f"{col}_not_null", "is_not_null", {"column": col}))
        if p.get("unique") or p.get("primaryKey"):
            checks.append(_check(f"{col}_unique", "is_unique", {"columns": [col]}))
        for rel in p.get("relationships") or []:
            if rel.get("type") == "foreignKey" and "." in str(rel.get("to", "")):
                ref_table, ref_col = rel["to"].rsplit(".", 1)
                checks.append(_check(f"{col}_foreign_key", "foreign_key",
                                     {"columns": [col], "ref_columns": [ref_col], "ref_table": ref_table}))
        opts = p.get("logicalTypeOptions") or {}
        if opts.get("pattern"):
            checks.append(_check(f"{col}_pattern", "regex_match", {"column": col, "regex": opts["pattern"]}))
        if opts.get("minimum") is not None:
            checks.append(_check(f"{col}_minimum", "is_not_less_than", {"column": col, "limit": opts["minimum"]}))
        for q in p.get("quality") or []:
            values = (q.get("arguments") or {}).get("validValues")
            if q.get("metric") == "invalidValues" and values is not None:
                checks.append(_check(q.get("id", f"{col}_valid_values"), "is_in_list",
                                     {"column": col, "allowed": values}, q.get("description")))
            else:
                skipped.append(f"{col}: {q.get('id') or q.get('description')}")

    for q in schema.get("quality") or []:
        name, desc = q.get("id", "rule"), q.get("description")
        query = " ".join(str(q.get("query") or "").split())
        if q.get("metric") == "duplicateValues" and (q.get("arguments") or {}).get("properties"):
            checks.append(_check(name, "is_unique", {"columns": q["arguments"]["properties"]}, desc))
        elif q.get("type") == "sql" and q.get("mustBe", 0) == 0 and (m := ROW_RULE.match(query)) \
                and not SUBQUERY.search(m["cond"]):
            checks.append(_check(name, "sql_expression",
                                 {"expression": m["cond"], "negate": True, "msg": desc or name}, desc))
        elif q.get("type") == "sql" and q.get("mustBe", 0) == 0 and (m := ONCE_RULE.match(query)) \
                and not (m["filter"] and SUBQUERY.search(m["filter"])):
            cols = [c.strip() for c in m["cols"].split(",")]
            checks.append(_check(name, "is_unique", {"columns": cols}, desc, m["filter"]))
        else:
            skipped.append(f"{name}: {desc}")

    head = [f"# DQX checks for the table {table}, written from the rules of the contract {contract.get('id')}.",
            "# foreign_key names the referenced table as the contract does: qualify it with your catalog and schema."]
    if skipped:
        head.append("# Rules with no DQX check here; run them with the contract's SQL (`ehrsql test`):")
        head += [f"#   - {s}" for s in skipped]
    body = yaml.dump(checks, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=120) if checks else "[]\n"
    return "\n".join(head) + "\n" + body
