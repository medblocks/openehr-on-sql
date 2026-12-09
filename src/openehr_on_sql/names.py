"""Names from the template (section 9.7) and names that collide (section 9.10)."""

from __future__ import annotations

import hashlib
import re
import unicodedata

SYMBOLS = {
    "≥": " gte ",
    "≤": " lte ",
    "≠": " ne ",
    ">": " gt ",
    "<": " lt ",
    "%": " pct ",
    "±": " plus_minus ",
}
DIGITS = str.maketrans("₀₁₂₃₄₅₆₇₈₉⁰¹²³⁴⁵⁶⁷⁸⁹", "01234567890123456789")

RESERVED = set(
    """all and any as asc between both by case cast check collate column constraint create cross
    current_date current_time current_timestamp current_user default deferrable delete desc distinct do
    drop else end except exists false fetch for foreign from full grant group having in initially inner
    insert intersect into is join lateral leading left like limit localtime localtimestamp natural not
    null offset on only or order outer overlaps placing primary references returning right select
    session_user some symmetric table then to trailing true union unique update user using values when
    where window with""".split()
)

MAX_BYTES = 63


def snake(text: str) -> str:
    """The template's text as snake case, without the checks on the whole name."""
    s = text.translate(DIGITS)
    for symbol, word in SYMBOLS.items():
        s = s.replace(symbol, word)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("ß", "ss").lower()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s or "unnamed"


def finish(name: str) -> str:
    """The checks on a whole name: a leading digit, a reserved word, the length."""
    if name[0].isdigit():
        name = "_" + name
    if name in RESERVED:
        name = name + "_"
    if len(name.encode()) > MAX_BYTES:
        digest = hashlib.sha1(name.encode()).hexdigest()[:6]
        name = name[: MAX_BYTES - 7].rstrip("_") + "_" + digest
    return name


PREFIX = "oe_"


class Namer:
    """The column names of one table, in the order the template gives them.

    A key keeps its name against any column of the template. The other columns that the
    specification defines, such as `position` and `time`, give their name up: the column
    of the template keeps it, and the specification's column becomes `oe_<name>` (section 9.10).
    """

    def __init__(self, fixed: list[str] | None = None):
        self.taken: set[str] = set(fixed or [])
        self.soft: set[str] = set()
        self.renamed: dict[str, str] = {}  # renames not yet applied to the table

    def reserve(self, name: str) -> str:
        self.taken.add(name)
        return name

    def soft_reserve(self, name: str) -> str:
        """A name of the specification that a column of the template can take."""
        self.taken.add(name)
        self.soft.add(name)
        return name

    def take_renames(self) -> dict[str, str]:
        out, self.renamed = self.renamed, {}
        return out

    def _blocked(self, name: str) -> bool:
        return name in self.taken and name not in self.soft

    def group(self, parts: list[str], node_index: int, node_id: str, suffixes: dict[str, list[str]]) -> dict[str, str]:
        """Names for the columns of one node. On a clash, a number goes after the node's name: 2, then 3 and so on,
        the first that clashes with nothing (section 9.10)."""
        base = parts[node_index]
        for n in range(1, 1000):
            if n > 1:
                parts = parts.copy()
                parts[node_index] = f"{base}_{n}"
            names = {role: finish("_".join(p for p in parts + suffix if p)) for role, suffix in suffixes.items()}
            clash = any(self._blocked(x) for x in names.values()) or len(set(names.values())) < len(names)
            if not clash:
                break
        if any(self._blocked(n) for n in names.values()):
            raise ValueError(f"column names collide: {sorted(names.values())}")
        for n in names.values():
            if n in self.soft:
                new = finish(PREFIX + n)
                if new in self.taken:
                    raise ValueError(f"column names collide: {n} and {new}")
                self.soft.discard(n)
                self.taken.add(new)
                self.renamed[n] = new
        self.taken.update(names.values())
        return names
