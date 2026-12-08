# openEHR on SQL

openEHR on SQL turns an openEHR operational template into a data contract: tables with typed columns, keys and rules, written in the Open Data Contract Standard (ODCS). Data that meets the contract can be checked with ordinary data tools and exported to any openEHR CDR as valid compositions.

Status: working draft 0.1.

## Contents

| path | what it is |
| --- | --- |
| [`docs/specification.md`](docs/specification.md) | The specification. Sections 1 to 7 are informative; sections 8 to 16 and Appendix A are normative. |
| [`docs/rm-decisions.yaml`](docs/rm-decisions.yaml) | The treatment of every Reference Model attribute, with its reason. Appendix A is generated from it. |
| [`scripts/rm-appendix.ts`](scripts/rm-appendix.ts) | Writes Appendix A from the decisions and the BMM files. |
| [`sources/openehr-bmm/`](sources/openehr-bmm/) | The computable definitions of RM 1.1.0 and BASE 1.2.0, from [openEHR/specifications-ITS-BMM](https://github.com/openEHR/specifications-ITS-BMM). |

## Regenerating Appendix A

Edit `docs/rm-decisions.yaml`, never the appendix itself. Then:

```sh
pnpm install
pnpm appendix
```

The script fails if any attribute of a class in the decisions has no treatment.

## Licence

The code in this repository is licensed under the [Apache License 2.0](LICENSE). The specification documents in [`docs/`](docs/) are licensed under [CC BY-ND 3.0](docs/LICENSE), the licence of the openEHR specification documents. The BMM files in [`sources/openehr-bmm/`](sources/openehr-bmm/) are copies of openEHR's files and keep openEHR's licence.
