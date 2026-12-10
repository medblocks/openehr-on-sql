# Working in this repository

This repository holds the openEHR on SQL specification (`docs/`, an Antora component laid out like the openEHR specifications, with its pages in `docs/modules/openehr_on_sql/pages/`) and its reference implementation (`src/openehr_on_sql/`, the `ehrsql` command line).

## The code and the specification change together

The implementation is the reference implementation of the specification. They must never disagree.

- Every change to the code that changes what it does (the tables and columns a template compiles to, the rules of a contract, how data is tested, how compositions are built or committed) MUST change the relevant section of the specification in the same change.
- Every change to the normative sections of the specification (8 to 17) MUST be implemented in the same change, or listed under "What is not supported yet" in `CLI.md`.
- When the code shows that the specification is wrong or incomplete, fix the specification, and say so in the change.
- A change that does not change behaviour, such as a refactoring or a test, needs no change to the specification.
- After a change to the compiler, regenerate the example contracts with `UPDATE_CONTRACTS=1 uv run pytest`, and check their diff against the specification.
- A change is done when the full run passes: both data sources (DuckDB, PostgreSQL) and both CDRs (EHRbase, FerroEHR). A CDR that refuses a composition the contract allowed means the contract or the export is wrong: fix it, and the specification with it.
- Section 17, the Reference Model mapping, is generated: edit `docs/rm-decisions.yaml` and run `uv run scripts/rm_mapping.py`.

## Commands

```sh
uv sync                         # install
uv run pytest                   # tests that need no services (DuckDB)
./tests/cdr/up.sh               # PostgreSQL, EHRbase and FerroEHR; prints the variables to export
REQUIRE_SERVICES=1 uv run pytest   # the full run: 2 data sources x 2 CDRs, nothing skipped
npx -y -p @antora/cli@3.1 -p @antora/site-generator@3.1 -p asciidoctor-kroki@0.18 antora antora-playbook.yml   # the specification as a site, in build/site
```

## Writing the specification

Plain, natural English. No marketing tone. Each decision says which principle of section 3.3 it follows.

The specification is AsciiDoc, a few numbered sections to a page, in the layout of the openEHR specifications on Antora (https://github.com/openEHR/antora-openehr). Each page starts with `include::partial$module_vars.adoc[]`. Section titles keep their numbers (`== 9.6 Treatments`), because the text refers to sections by number. Every "section N" in the text is a link. A link to another page names the id Asciidoctor gives the title: `xref:interface_and_tables.adoc#_9_6_treatments[section 9.6]`. A new page goes into `docs/modules/openehr_on_sql/nav.adoc` and the contents of its `index.adoc`. The site build fails on any warning, such as a broken link or an id that does not exist.
