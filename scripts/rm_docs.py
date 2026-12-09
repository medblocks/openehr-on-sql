"""Extract the documentation of the Reference Model for the compiler.

The compiler describes the tables and columns that come from the Reference Model
with openEHR's own text (section 8.1). That text is the documentation of each class
and attribute in the BMM files of RM 1.1.0 and BASE 1.2.0. This script copies it,
with the ancestors of each class, into src/openehr_on_sql/rm_docs.json, so that the
installed package does not need the BMM files.

Run: uv run scripts/rm_docs.py
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "sources" / "openehr-bmm"
TARGET = ROOT / "src" / "openehr_on_sql" / "rm_docs.json"


def clean(text: str | None) -> str:
    """The first paragraph, on one line, without Markdown marks.

    A first paragraph that ends by introducing a list ("Legal values are:") loses that
    last sentence, because the list is not quoted.
    """
    if not text:
        return ""
    first = re.split(r"\n\s*\n", text.strip())[0]
    first = re.sub(r"\s+", " ", first).strip()
    first = re.sub(r"`_?([^`]+?)_?`", r"\1", first)
    first = re.sub(r"(?<!\w)_([A-Za-z][\w ]*?)_(?!\w)", r"\1", first)
    first = re.sub(r"https?://\S+\[([^\]]*)\]", r"\1", first)
    if first.endswith(":"):
        sentences = re.split(r"(?<=\.)\s+", first)
        first = " ".join(sentences[:-1]) if len(sentences) > 1 else first
    return first.strip()


def main() -> None:
    out: dict[str, dict] = {}
    for name in ("openehr_base_1.2.0", "openehr_rm_1.1.0"):
        bmm = json.loads((SOURCES / f"{name}.bmm.json").read_text("utf-8"))
        for cls, d in (bmm.get("class_definitions") or {}).items():
            out[cls] = {
                "doc": clean(d.get("documentation")),
                "ancestors": [re.sub(r"<.*$", "", a) for a in d.get("ancestors") or []],
                "attributes": {p: clean(v.get("documentation")) for p, v in (d.get("properties") or {}).items()},
            }
    TARGET.write_text(json.dumps(out, indent=1, sort_keys=True, ensure_ascii=False) + "\n", "utf-8")
    print(f"wrote {TARGET.relative_to(ROOT)}: {len(out)} classes")


if __name__ == "__main__":
    main()
