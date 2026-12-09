"""Where the data is, and how it is tested against a contract (sections 8.2 and 8.3).

The data is described as the Data Contract CLI describes it: a server of an ODCS
`servers` section, from the contract itself or from a separate servers file, with its
credentials in the CLI's `DATACONTRACT_*` environment variables. The test and the
export connect through the same Ibis connection that the CLI builds for that server,
so every server type that the CLI supports can be tested and exported from.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass
class Connection:
    """A server of the contract's `servers` section, or of a servers file that is added to it."""

    servers: str | Path | None = None  # a YAML file with an ODCS `servers` list
    server: str | None = None  # the name of the server; needed when there is more than one

    def contract(self, contract_path: str | Path) -> tuple[dict, str]:
        """The contract with the servers of the file added, and the name of the chosen server."""
        contract = yaml.safe_load(Path(contract_path).read_text())
        return self._with_servers(contract)

    def bare(self) -> tuple[dict, str]:
        """A contract with no schema, only the servers: for loading value sets, which need no contract (section 8.4)."""
        return self._with_servers({"apiVersion": "v3.2.0", "kind": "DataContract", "id": "openehr-on-sql:servers",
                                   "version": "0.1.0", "status": "draft"})

    def _with_servers(self, contract: dict) -> tuple[dict, str]:
        servers = list(contract.get("servers") or [])
        if self.servers:
            extra = yaml.safe_load(Path(self.servers).read_text())
            extra = extra.get("servers", []) if isinstance(extra, dict) else extra or []
            names = {s.get("server") for s in extra}
            servers = [s for s in servers if s.get("server") not in names] + list(extra)
        if not servers:
            raise ValueError("no server: add a servers section to the contract, or give a servers file")
        if self.server:
            if not any(s.get("server") == self.server for s in servers):
                raise ValueError(f"there is no server named {self.server}")
            name = self.server
        elif len(servers) == 1:
            name = servers[0]["server"]
        else:
            raise ValueError(f"name one of the servers: {', '.join(s.get('server', '?') for s in servers)}")
        contract["servers"] = servers
        return contract, name


@dataclass
class Check:
    table: str | None
    column: str | None
    name: str
    passed: bool
    detail: str


@dataclass
class Result:
    passed: bool
    checks: list[Check]

    @property
    def failed(self) -> list[Check]:
        return [c for c in self.checks if not c.passed]


def run_test(contract_path: str | Path, connection: Connection) -> Result:
    """Run every rule of the contract on the data. The data conforms when every rule passes.

    A contract that checks codes against FHIR value sets needs them in the data system first (section 12.4):
    without them the test stops with a TerminologyError, before any rule runs.
    """
    from datacontract.data_contract import DataContract

    from .terminology import check_loaded, value_sets

    contract, name = connection.contract(contract_path)
    if value_sets(contract):
        check_loaded(contract, connect(contract_path, connection))
    text = yaml.safe_dump(contract, sort_keys=False, allow_unicode=True)
    run = DataContract(data_contract_str=text, server=name).test()
    checks = [
        Check(c.model, c.field, c.name or c.type or "", str(c.result).endswith("passed"), c.reason or "")
        for c in run.checks
    ]
    return Result(str(run.result).endswith("passed"), checks)


def connect(contract_path: str | Path | None, connection: Connection, writable: bool = False):
    """An Ibis backend for the chosen server, built by the Data Contract CLI as for its test.

    The test and the export only read. Loading value sets writes (section 8.4): then `writable` opens a DuckDB
    database for writing, which the Data Contract CLI opens read-only. Every other server type is opened as the
    CLI opens it, and whether it can be written to is up to the credentials.
    """
    import contextlib
    from unittest import mock

    import ibis
    from datacontract.engines.ibis.connections.connect import connect_ibis
    from datacontract.model.run import Run
    from open_data_contract_standard.model import OpenDataContractStandard

    contract, name = connection.contract(contract_path) if contract_path else connection.bare()
    odcs = OpenDataContractStandard.model_validate(contract)
    server = next(s for s in odcs.servers if s.server == name)
    run = Run.create_run()
    opened = contextlib.nullcontext()
    if writable:
        duckdb_connect = ibis.duckdb.connect
        opened = mock.patch.object(ibis.duckdb, "connect",
                                   lambda *a, **k: duckdb_connect(*a, **{**k, "read_only": False}))
    with opened:
        backend = connect_ibis(run, odcs, server)
    if backend is None:
        raise ValueError(f"cannot read from the server {name}: " + "; ".join(c.reason or "" for c in run.checks))
    return backend
