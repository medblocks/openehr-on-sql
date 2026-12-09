"""Section 8.4: the FHIR value sets of a contract are expanded into a CSV file for the table value_set_member."""

import csv
import json
import socketserver
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

import pytest
import yaml
from typer.testing import CliRunner

from openehr_on_sql.cli import app
from openehr_on_sql.odcs import dump
from openehr_on_sql.terminology import COLUMNS
from conftest_db import load
from support import contract_for

runner = CliRunner()

SNOMED = "http://snomed.info/sct"


def _entries(url: str) -> list[dict]:
    """The expansion of each value set the fake server knows: a hierarchy with an abstract parent and an inactive code."""
    return [
        {"system": SNOMED, "code": "255604002", "display": "Mild"},
        {"system": SNOMED, "abstract": True, "code": "group", "display": "Group",
         "contains": [{"system": SNOMED, "code": "6736007", "display": "Moderate"},
                      {"system": SNOMED, "code": "24484000", "display": "Severe", "inactive": True}]},
        {"system": SNOMED, "code": "255604002", "display": "Mild"},  # listed twice: one member
    ]


class FakeTerminologyServer(BaseHTTPRequestHandler):
    """Answers ValueSet/$expand a page of `count` top-level entries at a time, as a server does."""

    unknown = "http://example.org/ValueSet/unknown"
    without_total = "http://terminology.hl7.org/ValueSet/condition-clinical"  # as tx.fhir.org answers a large expansion

    def do_GET(self):  # noqa: N802
        q = parse_qs(urlparse(self.path).query)
        url, offset, count = q["url"][0], int(q.get("offset", ["0"])[0]), int(q.get("count", ["1000"])[0])
        if not urlparse(self.path).path.endswith("/ValueSet/$expand") or url == self.unknown:
            body, status = {"resourceType": "OperationOutcome",
                            "issue": [{"severity": "error", "code": "not-found", "diagnostics": f"{url} is not known"}]}, 404
        else:
            entries = _entries(url)
            expansion = {"offset": offset, "contains": entries[offset:offset + count]}
            if url != self.without_total:
                expansion["total"] = len(entries)
            body, status = {"resourceType": "ValueSet", "url": url, "version": "4.0.1", "expansion": expansion}, 200
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/fhir+json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class LocalServer(HTTPServer):
    def server_bind(self):
        # HTTPServer looks its host name up, which can take seconds; a local test server needs no name.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "127.0.0.1", self.server_address[1]


@pytest.fixture
def tx():
    server = LocalServer(("127.0.0.1", 0), FakeTerminologyServer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/fhir"
    server.shutdown()


def test_value_sets_are_written_as_csv(tx, tmp_path, monkeypatch):
    monkeypatch.setattr("openehr_on_sql.terminology.PAGE", 2)  # so that every expansion takes two pages
    contract = tmp_path / "kds.yaml"
    contract.write_text(dump(contract_for("kds_diagnose")))
    out = tmp_path / "value_set_member.csv"
    r = runner.invoke(app, ["value-sets", "expand", str(contract), "--tx", tx, "-o", str(out)])
    assert r.exit_code == 0, r.output
    rows = list(csv.DictReader(out.open()))
    assert list(rows[0]) == COLUMNS
    severity = [row for row in rows if row["value_set"] == "http://hl7.org/fhir/ValueSet/condition-severity"]
    # Every page, every depth; no abstract entry; a code listed twice is one member; an inactive code is a member.
    assert [row["code"] for row in severity] == ["255604002", "6736007", "24484000"]
    # An expansion with no total is read until a page comes back shorter than asked.
    clinical = [row for row in rows if row["value_set"] == FakeTerminologyServer.without_total]
    assert len(clinical) == 3
    assert len({row["value_set"] for row in rows}) == 6
    assert "18 codes of 6 value sets" in r.output


def test_a_value_set_that_cannot_be_expanded_fails(tx, tmp_path):
    doc = dump(contract_for("kds_diagnose")).replace("http://hl7.org/fhir/ValueSet/body-site",
                                                     FakeTerminologyServer.unknown)
    contract = tmp_path / "kds.yaml"
    contract.write_text(doc)
    out = tmp_path / "value_set_member.csv"
    r = runner.invoke(app, ["value-sets", "expand", str(contract), "--tx", tx, "-o", str(out)])
    assert r.exit_code == 1
    assert f"{FakeTerminologyServer.unknown}: the terminology server answered 404" in r.output
    assert not out.exists()


def test_a_contract_without_value_sets_writes_nothing(tx, tmp_path):
    contract = tmp_path / "bp.yaml"
    contract.write_text(dump(contract_for("blood_pressure")))
    r = runner.invoke(app, ["value-sets", "expand", str(contract), "--tx", tx, "-o", str(tmp_path / "x.csv")])
    assert r.exit_code == 0
    assert not (tmp_path / "x.csv").exists()


def test_test_stops_when_the_value_sets_are_not_loaded(tmp_path):
    data = load("kds_diagnose", tmp_path, lambda rows: rows["value_set_member"].clear())
    r = runner.invoke(app, ["test", str(data.contract_path), "--servers", str(data.connection.servers)])
    assert r.exit_code == 2
    assert "ehrsql value-sets load" in r.output


SOURCES = ["duckdb", "postgres"]


def _expand(tx, data, tmp_path):
    out = tmp_path / "value_set_member.csv"
    r = runner.invoke(app, ["value-sets", "expand", str(data.contract_path), "--tx", tx, "-o", str(out)])
    assert r.exit_code == 0, r.output
    return out


def _load(path, data):
    return runner.invoke(app, ["value-sets", "load", str(path), "--servers", str(data.connection.servers)])


def _members(data):
    from openehr_on_sql.check import connect

    return connect(data.contract_path, data.connection).table("value_set_member").to_pyarrow().to_pylist()


@pytest.mark.parametrize("source", SOURCES)
def test_the_csv_loads_and_the_data_passes(tx, tmp_path, source):
    """The file loads into the data, and the sample codes are in the fake expansion, so the test passes."""
    from openehr_on_sql.check import run_test

    data = load("kds_diagnose", tmp_path, lambda rows: rows["value_set_member"].clear(), source=source)
    r = _load(_expand(tx, data, tmp_path), data)
    assert r.exit_code == 0, r.output
    assert "18 codes of 6 value sets loaded" in r.output
    result = run_test(data.contract_path, data.connection)
    assert result.passed, [(c.table, c.name, c.detail) for c in result.failed]
    # Expanding pins the codes of each value set in the contract, and the count rule says how many there are.
    document = yaml.safe_load(data.contract_path.read_text())
    table = next(o for o in document["schema"] if o["name"] == "value_set_member")
    pinned = {e["url"]: e["codes"] for e in table["customProperties"][0]["value"]}
    assert sum(pinned.values()) == 18 and len(pinned) == 6
    rule = next(q for q in table["quality"] if q["id"] == "value_set_member_loaded")
    assert "exactly the codes of its pinned expansion" in rule["description"]
    severe = [m for m in _members(data) if m["code"] == "24484000"]
    assert len(severe) == 6 and {m["display"] for m in severe} == {"Severe"}  # once in each value set


@pytest.mark.parametrize("source", SOURCES)
def test_loading_creates_the_table(tx, tmp_path, source):
    from openehr_on_sql.check import connect, run_test

    data = load("kds_diagnose", tmp_path, source=source)
    connect(data.contract_path, data.connection, writable=True).drop_table("value_set_member")
    assert _load(_expand(tx, data, tmp_path), data).exit_code == 0
    assert run_test(data.contract_path, data.connection).passed


@pytest.mark.parametrize("source", SOURCES)
def test_loading_replaces_only_the_value_sets_of_the_file(tx, tmp_path, source):
    other = "http://example.org/ValueSet/of-another-contract"
    severity = "http://hl7.org/fhir/ValueSet/condition-severity"

    def seed(rows):
        rows["value_set_member"] = [
            {"value_set": other, "system": SNOMED, "code": "1", "display": "One"},
            {"value_set": severity, "system": SNOMED, "code": "old", "display": "Gone after the load"},
        ]
    data = load("kds_diagnose", tmp_path, seed, source=source)
    assert _load(_expand(tx, data, tmp_path), data).exit_code == 0
    members = _members(data)
    assert [m["code"] for m in members if m["value_set"] == other] == ["1"]
    assert sorted(m["code"] for m in members if m["value_set"] == severity) == ["24484000", "255604002", "6736007"]


def test_a_file_of_another_shape_is_refused(tmp_path):
    data = load("kds_diagnose", tmp_path)
    bad = tmp_path / "bad.csv"
    bad.write_text("value_set,code\nhttp://x,1\n")
    r = _load(bad, data)
    assert r.exit_code == 2
    assert "the columns must be" in r.output


def test_a_row_without_a_code_is_refused(tmp_path):
    data = load("kds_diagnose", tmp_path)
    bad = tmp_path / "bad.csv"
    bad.write_text(",".join(COLUMNS) + "\nhttp://x," + SNOMED + ",,\n")
    r = _load(bad, data)
    assert r.exit_code == 2
    assert "1 rows have no code" in r.output


@pytest.mark.parametrize("source", SOURCES)
def test_loading_says_how_to_index_the_table(tx, tmp_path, source):
    from openehr_on_sql.check import connect
    from openehr_on_sql.terminology import INDEX_HINTS

    data = load("kds_diagnose", tmp_path, lambda rows: rows["value_set_member"].clear(), source=source)
    r = _load(_expand(tx, data, tmp_path), data)
    assert r.exit_code == 0, r.output
    if source == "duckdb":
        assert "CREATE INDEX" not in r.output
    else:
        assert INDEX_HINTS["postgres"] in r.output
        # The statement runs as it is, and twice: it says IF NOT EXISTS.
        backend = connect(data.contract_path, data.connection, writable=True)
        backend.raw_sql(INDEX_HINTS["postgres"])
        backend.raw_sql(INDEX_HINTS["postgres"])


def test_the_fingerprint_is_the_sha256_of_the_sorted_codes():
    """Section 12.4: one `system TAB code LF` line per distinct pair, sorted, in UTF-8."""
    import hashlib

    from openehr_on_sql.terminology import fingerprint

    pairs = [("http://snomed.info/sct", "24484000"), ("http://loinc.org", "LA6752-5"), ("http://snomed.info/sct", "24484000")]
    expected = hashlib.sha256(b"http://loinc.org\tLA6752-5\nhttp://snomed.info/sct\t24484000\n").hexdigest()
    assert fingerprint(pairs) == (2, expected)
    assert fingerprint(reversed(pairs)) == (2, expected)


def test_the_pinned_contract_matches_the_committed_one(tx, tmp_path):
    """tests/contracts/kds_diagnose.pinned.yaml shows a contract as it is published: after `value-sets expand` pinned
    its value sets (section 12.4). The codes come from the fake server above. UPDATE_CONTRACTS=1 rewrites it."""
    import os
    from pathlib import Path

    contract = tmp_path / "kds_diagnose.yaml"
    contract.write_text(dump(contract_for("kds_diagnose")))
    r = runner.invoke(app, ["value-sets", "expand", str(contract), "--tx", tx, "-o", str(tmp_path / "x.csv")])
    assert r.exit_code == 0, r.output
    path = Path(__file__).parent / "contracts" / "kds_diagnose.pinned.yaml"
    if os.environ.get("UPDATE_CONTRACTS") or not path.exists():
        path.write_text(contract.read_text())
    assert contract.read_text() == path.read_text()
