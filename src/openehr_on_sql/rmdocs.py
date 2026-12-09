"""openEHR's own text for the classes and attributes of the Reference Model (section 8.1).

The text comes from the BMM files of RM 1.1.0 and BASE 1.2.0, copied into rm_docs.json
by scripts/rm_docs.py.
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path


@cache
def _classes() -> dict[str, dict]:
    return json.loads((Path(__file__).parent / "rm_docs.json").read_text("utf-8"))


def class_doc(cls: str) -> str:
    return _classes()[cls]["doc"]


def attribute_doc(cls: str, attr: str) -> str:
    """The documentation of an attribute, from the class or the nearest ancestor that documents it.

    Empty when no class documents it, as for DV_COUNT.magnitude.
    """
    queue, seen = [cls], set()
    while queue:
        name = queue.pop(0)
        if name in seen or name not in _classes():
            continue
        seen.add(name)
        doc = _classes()[name]["attributes"].get(attr)
        if doc:
            return doc
        queue.extend(_classes()[name]["ancestors"])
    return ""


def quote(*path: tuple[str, str]) -> str:
    """The documentation of each attribute of a path, joined by spaces.

    An attribute that openEHR does not document is described by the documentation of its class.
    """
    return " ".join(attribute_doc(cls, attr) or class_doc(cls) for cls, attr in path)
