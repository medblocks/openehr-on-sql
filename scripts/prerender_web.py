"""Pre-render the static parts of the web page and the Antora specification into one directory.

The output directory is synced to GCS (gs://medblocks-openehr-on-sql-static) and served through
medblocks.com on Cloudflare with edge caching, so the page shell, the specification (/spec/),
/api/meta, and all /api/examples/* never wait on a Cloud Run cold start.

Usage:
    uv run --group web python scripts/prerender_web.py [--out build/static-site] [--spec build/site]
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from web.app import EXAMPLES, STATIC, TEMPLATES, _compile_example, meta  # noqa: E402


def prerender(out: Path, spec: Path) -> None:
    if not (spec / "index.html").is_file():
        raise SystemExit(
            f"Antora site not found at {spec}. Build it first with:\n"
            "  npx -y -p @antora/cli@3.1 -p @antora/site-generator@3.1 -p asciidoctor-kroki@0.18 "
            "antora antora-playbook.yml"
        )

    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    # 1. Web UI static files (index.html, app.js, style.css, fonts/, logo.webp, favicon.svg)
    shutil.copytree(STATIC, out, dirs_exist_ok=True)

    # 2. The Antora specification at /spec/
    shutil.copytree(spec, out / "spec")

    # 3. Pre-rendered /api/meta and /api/examples/*
    api_dir = out / "api"
    examples_dir = api_dir / "examples"
    examples_dir.mkdir(parents=True)

    (api_dir / "meta.json").write_text(
        json.dumps(meta(), ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )

    for key in EXAMPLES:
        compiled = _compile_example(key)
        if not compiled.get("ok"):
            raise SystemExit(f"Example {key} failed to compile: {compiled}")
        (examples_dir / f"{key}.json").write_text(
            json.dumps(compiled, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        shutil.copy2(TEMPLATES / f"{key}.opt", examples_dir / f"{key}.opt")

    print(f"Pre-rendered {len(EXAMPLES)} examples, static UI, and spec into {out}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "static-site")
    parser.add_argument("--spec", type=Path, default=ROOT / "build" / "site")
    args = parser.parse_args()
    prerender(args.out, args.spec)


if __name__ == "__main__":
    main()
