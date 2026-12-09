"""The command line."""

from typer.testing import CliRunner

from openehr_on_sql.cli import app
from support import TEMPLATES
from conftest_db import load

runner = CliRunner()


def test_compile(tmp_path):
    out = tmp_path / "c.yaml"
    r = runner.invoke(app, ["compile", str(TEMPLATES / "growth_chart.opt"), "-o", str(out)])
    assert r.exit_code == 0, r.output
    assert "name: body_weight" in out.read_text()


def test_compile_refuses_a_template_that_is_not_a_contract_template(tmp_path):
    out = tmp_path / "c.yaml"
    r = runner.invoke(app, ["compile", str(TEMPLATES / "molecular_pathology.opt"), "-o", str(out)])
    assert r.exit_code == 1
    assert "error: Molecular Pathology Report: the template cannot be compiled into a contract" in r.output
    assert "does not have the form" in r.output and not out.exists()


def test_test_and_export(tmp_path):
    data = load("growth_chart", tmp_path)
    contract, servers = data.contract_path, str(data.connection.servers)
    r = runner.invoke(app, ["test", str(contract), "--servers", servers])
    assert r.exit_code == 0, r.output
    assert r.output.strip().splitlines()[-1].startswith("passed")
    r = runner.invoke(app, ["export", str(contract), str(TEMPLATES / "growth_chart.opt"), "--servers", servers,
                            "--dry-run", str(tmp_path / "out")])
    assert r.exit_code == 0, r.output
    assert "2 built" in r.output


def test_test_fails_on_broken_data(tmp_path):
    data = load("growth_chart", tmp_path, lambda rows: rows["body_weight"][0].update(weight_units="stone"))
    contract, servers = data.contract_path, str(data.connection.servers)
    r = runner.invoke(app, ["test", str(contract), "--servers", servers])
    assert r.exit_code == 1
    assert "body_weight.weight_units" in r.output


def test_export_refuses_another_template(tmp_path):
    data = load("growth_chart", tmp_path)
    contract, servers = data.contract_path, str(data.connection.servers)
    r = runner.invoke(app, ["export", str(contract), str(TEMPLATES / "news2.opt"), "--servers", servers, "--dry-run",
                            str(tmp_path / "out")])
    assert r.exit_code == 2


def test_test_needs_a_server(tmp_path):
    data = load("growth_chart", tmp_path)
    r = runner.invoke(app, ["test", str(data.contract_path)])
    assert r.exit_code == 2
    assert "no server" in r.output
