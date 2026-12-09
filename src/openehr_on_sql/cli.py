"""The command line: compile, value-sets, test and export (section 8)."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Annotated, Optional

import typer
import yaml

from . import __version__
from .check import Connection, run_test
from .compile import VALUE_SET_TABLE, TemplateError, compile_template
from .odcs import dump
from .opt import read_template

app = typer.Typer(add_completion=False, no_args_is_help=True,
                  help="openEHR on SQL: compile a template into an ODCS data contract, test data against it, and export it to an openEHR CDR.")

Servers = Annotated[Optional[Path], typer.Option(
    help="A YAML file with an ODCS servers section, added to the contract's own servers. "
         "Credentials are read from the Data Contract CLI's DATACONTRACT_* environment variables.",
    exists=True, dir_okay=False)]
Server = Annotated[Optional[str], typer.Option(help="The name of the server, when there is more than one.")]


def _connection(servers, server) -> Connection:
    return Connection(servers=servers, server=server)


@app.command()
def version() -> None:
    """Print the version."""
    typer.echo(__version__)


@app.command("compile")
def compile_(
    template: Annotated[Path, typer.Argument(help="An operational template (ADL 1.4, .opt).", exists=True, dir_okay=False)],
    output: Annotated[Optional[Path], typer.Option("-o", "--output", help="Where to write the contract. Default: standard output.")] = None,
) -> None:
    """Compile an operational template into an ODCS data contract (section 8.1)."""
    try:
        contract = compile_template(read_template(template))
    except TemplateError as e:
        typer.echo(f"error: {e}", err=True)
        raise typer.Exit(1)
    text = dump(contract)
    for w in contract.warnings:
        typer.echo(f"warning: {w}", err=True)
    if output:
        output.write_text(text)
        typer.echo(f"{output}: {len(contract.tables)} tables", err=True)
    else:
        sys.stdout.write(text)


value_sets_app = typer.Typer(no_args_is_help=True, help="The codes of the FHIR value sets that contracts check codes "
                                                         "against, in the table value_set_member (section 8.4).")
app.add_typer(value_sets_app, name="value-sets")


@value_sets_app.command("expand")
def value_sets_expand(
    contracts: Annotated[list[Path], typer.Argument(help="One or more ODCS contracts compiled by this tool.",
                                                    exists=True, dir_okay=False)],
    tx: Annotated[str, typer.Option(help="The base URL of a FHIR terminology server, such as https://tx.fhir.org/r4.")],
    output: Annotated[Path, typer.Option("-o", "--output", help="The CSV file to write.")] = Path("value_set_member.csv"),
) -> None:
    """Expand the FHIR value sets of the contracts into a CSV file for the table value_set_member."""
    import yaml

    from .odcs import dump_dict
    from .terminology import TerminologyError, TerminologyServer, expand_all, pin, read_value_sets, write_csv

    urls = read_value_sets(contracts)
    if not urls:
        typer.echo("the contracts check no codes against a FHIR value set; nothing to write", err=True)
        raise typer.Exit(0)
    try:
        members = expand_all(TerminologyServer(tx), urls)
    except TerminologyError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1)
    write_csv(members, output)
    typer.echo(f"{output}: {len(members)} codes of {len(urls)} value sets", err=True)
    for path in contracts:
        document = yaml.safe_load(path.read_text())
        pinned = pin(document, members)
        if pinned:
            path.write_text(dump_dict(document))
            typer.echo(f"{path}: the codes of {len(pinned)} value sets pinned", err=True)


@value_sets_app.command("load")
def value_sets_load(
    file: Annotated[Path, typer.Argument(help="A CSV file written by `value-sets expand`.", exists=True, dir_okay=False)],
    servers: Servers = None,
    server: Server = None,
) -> None:
    """Load a CSV file into the table value_set_member. Each value set in the file replaces its rows; others stay."""
    from .check import connect
    from .terminology import TerminologyError, index_hint, load, read_csv

    try:
        rows = read_csv(file)
        backend = connect(None, _connection(servers, server), writable=True)
        urls = load(backend, rows)
    except (TerminologyError, ValueError) as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(2)
    except Exception as e:  # noqa: BLE001  the database refused: no table, no permission
        typer.echo(f"cannot load {file}: {e}", err=True)
        raise typer.Exit(1)
    typer.echo(f"value_set_member: {rows.num_rows} codes of {len(urls)} value sets loaded", err=True)
    hint = index_hint(backend)
    if hint:
        typer.echo(hint, err=True)


@app.command()
def test(
    contract: Annotated[Path, typer.Argument(help="An ODCS contract compiled by this tool.", exists=True, dir_okay=False)],
    servers: Servers = None,
    server: Server = None,
    output: Annotated[str, typer.Option(help="text or json")] = "text",
) -> None:
    """Test data against a contract with the Data Contract CLI (section 8.2). Exits with 1 when a rule fails."""
    try:
        result = run_test(contract, _connection(servers, server))
    except ValueError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(2)
    if output == "json":
        typer.echo(json.dumps({"passed": result.passed, "checks": [c.__dict__ for c in result.checks]}, indent=2))
    else:
        for c in result.checks:
            if not c.passed:
                where = ".".join(x for x in (c.table, c.column) if x)
                typer.echo(f"failed  {where}: {c.name}  ({c.detail})")
        if any(c.table == VALUE_SET_TABLE and c.name.startswith("Every value set") for c in result.failed):
            typer.echo(f"the codes of the value sets are not all in the table {VALUE_SET_TABLE}: expand them with "
                       "`ehrsql value-sets expand` and load the file with `ehrsql value-sets load` (section 8.4)")
        passed = sum(c.passed for c in result.checks)
        typer.echo(f"{'passed' if result.passed else 'failed'}: {passed} of {len(result.checks)} checks passed")
    raise typer.Exit(0 if result.passed else 1)


@app.command()
def export(
    contract: Annotated[Path, typer.Argument(help="The ODCS contract.", exists=True, dir_okay=False)],
    template: Annotated[Path, typer.Argument(help="The template the contract was compiled from.", exists=True, dir_okay=False)],
    servers: Servers = None,
    server: Server = None,
    cdr: Annotated[Optional[str], typer.Option(help="The base URL of the openEHR REST API. Default: $OPENEHR_CDR_URL.")] = None,
    cdr_user: Annotated[Optional[str], typer.Option(help="Default: $OPENEHR_CDR_USER.")] = None,
    ledger: Annotated[Path, typer.Option(help="The file that records committed compositions.")] = Path("openehr-ledger.json"),
    language: Annotated[str, typer.Option(help="The language of the compositions (ISO 639-1).")] = "en",
    territory: Annotated[str, typer.Option(help="The territory of the compositions (ISO 3166-1).")] = "US",
    dry_run: Annotated[Optional[Path], typer.Option(help="Write the compositions to this folder; do not commit.")] = None,
    skip_test: Annotated[bool, typer.Option(help="Export without testing the data first.")] = False,
) -> None:
    """Export conforming rows to an openEHR CDR as compositions (section 8.3)."""
    from .check import connect
    from .export import Cdr, IbisSource, Ledger, Settings
    from .export import export as run_export

    compiled = compile_template(read_template(template))
    declared = yaml.safe_load(contract.read_text()).get("id")
    if declared != compiled.id:
        typer.echo(f"the contract {declared} was not compiled from this template ({compiled.id})", err=True)
        raise typer.Exit(2)

    conn = _connection(servers, server)
    if not skip_test:
        try:
            result = run_test(contract, conn)
        except ValueError as e:
            typer.echo(str(e), err=True)
            raise typer.Exit(2)
        if not result.passed:
            typer.echo(f"the data does not conform: {len(result.failed)} checks failed. Run `test` for details.", err=True)
            raise typer.Exit(1)

    try:
        source = IbisSource(connect(contract, conn))
    except Exception as e:  # noqa: BLE001
        typer.echo(f"cannot read the data: {e}", err=True)
        raise typer.Exit(2)

    target = None
    if dry_run is None:
        url = cdr or os.environ.get("OPENEHR_CDR_URL")
        if not url:
            typer.echo("give --cdr or set OPENEHR_CDR_URL, or use --dry-run", err=True)
            raise typer.Exit(2)
        target = Cdr(url, cdr_user or os.environ.get("OPENEHR_CDR_USER"), os.environ.get("OPENEHR_CDR_PASSWORD"))

    counts: dict[str, int] = {}
    for o in run_export(compiled, source, target, Ledger(None if dry_run else ledger), Settings(language, territory), dry_run):
        counts[o.status] = counts.get(o.status, 0) + 1
        line = f"{o.status:9} {o.composition_id}"
        if o.uid:
            line += f"  {o.uid}"
        if o.detail:
            line += f"  {o.detail}"
        typer.echo(line)
    typer.echo(", ".join(f"{n} {s}" for s, n in sorted(counts.items())) or "no compositions")
    raise typer.Exit(1 if counts.get("failed") else 0)


if __name__ == "__main__":
    app()
