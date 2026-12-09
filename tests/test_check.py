"""Section 8.2: data is tested against its contract with the Data Contract CLI, in DuckDB and in PostgreSQL."""

import duckdb
import pytest

from openehr_on_sql.check import run_test
from openehr_on_sql.terminology import TerminologyError
from support import NAMES
from conftest_db import load

SOURCES = ["duckdb", "postgres"]


@pytest.mark.parametrize("source", SOURCES)
@pytest.mark.parametrize("name", NAMES)
def test_conforming_data_passes(name, source, tmp_path):
    data = load(name, tmp_path, source=source)
    result = run_test(data.contract_path, data.connection)
    assert result.passed, [(c.table, c.column, c.name, c.detail) for c in result.failed]


BREAKS = [
    ("growth_chart", "body_weight", {"weight_units": "stone"}, "weight_units"),
    ("growth_chart", "body_weight", {"weight_magnitude": None, "weight_units": None}, "weight_magnitude"),
    ("growth_chart", "body_weight", {"weight_units": None}, "weight_units"),
    ("growth_chart", "body_weight", {"state_of_dress": "Wearing a coat"}, "state_of_dress"),
    ("growth_chart", "body_weight", {"event_type": "Daily"}, "event_type"),
    ("growth_chart", "body_weight", {"weight_magnitude": -4.0}, None),
    ("growth_chart", "body_weight", {"composition_id": "no-such-composition"}, "composition_id"),
    ("news2", "national_early_warning_score_2_news2", {"respiration_rate": 2}, None),
    ("news2", "national_early_warning_score_2_news2", {"respiration_rate_symbol": "21-24"}, None),  # 21-24 scores 2, not 3
    ("news2", "pulse_heart_beat", {"width": "PT1H"}, None),  # the first row is the generic event
    ("blood_pressure", "blood_pressure", {"systolic": 2000.0}, None),
    ("blood_pressure", "blood_pressure", {"position": "Sitting down"}, "position"),
    ("medication_order", "medication_order_dosage", {"dose_units": None}, None),  # magnitude without units
    ("kds_diagnose", "diagnose", {"schweregrad_code": "255604002"}, None),  # not in the value set
    # The code system of a FHIR value set is its URI, not an openEHR terminology name (section 12.4).
    ("kds_diagnose", "diagnose", {"schweregrad_terminology": "SNOMED-CT"}, None),
    # A DV_EHR_URI has the scheme ehr (section 12.1); a CDR refuses any other.
    ("treat_registry", "adverse_reaction_risk_fhir_openehr", {"supporting_clinical_record_information": "https://example.org/x"},
     "supporting_clinical_record_information"),
]


@pytest.mark.parametrize("source", SOURCES)
@pytest.mark.parametrize("name, table, change, column", BREAKS)
def test_broken_data_fails(name, table, change, column, source, tmp_path):
    data = load(name, tmp_path, lambda rows: rows[table][0].update(change), source=source)
    result = run_test(data.contract_path, data.connection)
    assert not result.passed
    if column:
        assert any(c.table == table and c.column == column for c in result.failed), \
            [(c.table, c.column, c.name) for c in result.failed]
    else:
        assert any(c.table == table for c in result.failed)


@pytest.mark.parametrize("source", SOURCES)
def test_an_interval_event_with_an_open_width_needs_one(source, tmp_path):
    def drop(rows):
        row = next(r for r in rows["pulse_heart_beat"] if r.get("event_type") == "Maximum")
        row["width"] = None
    data = load("news2", tmp_path, drop, source=source)
    result = run_test(data.contract_path, data.connection)
    assert any(c.table == "pulse_heart_beat" for c in result.failed)


@pytest.mark.parametrize("source", SOURCES)
def test_one_ehr_per_subject(source, tmp_path):
    data = load("growth_chart", tmp_path, lambda rows: rows["ehr"].append(dict(rows["ehr"][0], ehr_id="another")),
                source=source)
    result = run_test(data.contract_path, data.connection)
    assert any(c.table == "ehr" and "duplicate" in c.name.lower() for c in result.failed)


# Section 12.4: the codes of the FHIR value sets are in the table value_set_member.

@pytest.mark.parametrize("source", SOURCES)
def test_a_contract_with_value_sets_needs_them_loaded(source, tmp_path):
    data = load("kds_diagnose", tmp_path, lambda rows: rows["value_set_member"].pop(), source=source)
    with pytest.raises(TerminologyError, match="has no codes of these value sets: http://terminology.hl7.org"):
        run_test(data.contract_path, data.connection)


def test_a_contract_with_value_sets_needs_their_table(tmp_path):
    data = load("kds_diagnose", tmp_path)
    con = duckdb.connect(str(tmp_path / "kds_diagnose.duckdb"))
    con.execute("DROP TABLE value_set_member")
    con.close()
    with pytest.raises(TerminologyError, match="there is no table value_set_member"):
        run_test(data.contract_path, data.connection)


def _rules_only(data):
    """The contract's rules, run by the Data Contract CLI alone, as any ODCS tool runs them: no pin is checked."""
    import yaml
    from datacontract.data_contract import DataContract

    contract, name = data.connection.contract(data.contract_path)
    run = DataContract(data_contract_str=yaml.safe_dump(contract, sort_keys=False), server=name).test()
    return {c.name: str(c.result).endswith("passed") for c in run.checks if c.model == "value_set_member"}


LOADED = "Every value set of this contract has exactly the codes of its pinned expansion, by number."


def _another_code(rows):
    """A producer adds a code of its own to a value set."""
    rows["value_set_member"].append(dict(rows["value_set_member"][0], code="999999"))


def _a_swapped_code(rows):
    """A producer replaces a code of a value set with another: the number of codes stays the same."""
    rows["value_set_member"][0]["code"] = "999999"


@pytest.mark.parametrize("source", SOURCES)
def test_a_code_added_to_a_value_set_is_caught(source, tmp_path):
    data = load("kds_diagnose", tmp_path, _another_code, source=source)
    with pytest.raises(TerminologyError, match=r"does not hold the codes that the contract pins .*\(2 codes; the contract pins 1\)"):
        run_test(data.contract_path, data.connection)
    # The count rule is plain SQL: a tool that knows nothing of the pins still sees it.
    assert _rules_only(data)[LOADED] is False


@pytest.mark.parametrize("source", SOURCES)
def test_a_swapped_code_is_caught_by_the_pin_alone(source, tmp_path):
    data = load("kds_diagnose", tmp_path, _a_swapped_code, source=source)
    with pytest.raises(TerminologyError, match=r"\(1 codes; the contract pins 1\)"):
        run_test(data.contract_path, data.connection)
    assert _rules_only(data)[LOADED] is True  # the count is the same; only the hash sees the change


def test_a_contract_that_does_not_pin_its_value_sets_is_refused(tmp_path):
    import yaml

    data = load("kds_diagnose", tmp_path)
    document = yaml.safe_load(data.contract_path.read_text())
    table = next(o for o in document["schema"] if o["name"] == "value_set_member")
    del table["customProperties"]
    data.contract_path.write_text(yaml.safe_dump(document, sort_keys=False))
    with pytest.raises(TerminologyError, match="does not pin the codes of these value sets"):
        run_test(data.contract_path, data.connection)


@pytest.mark.parametrize("source", SOURCES)
def test_a_value_set_has_each_code_once(source, tmp_path):
    data = load("kds_diagnose", tmp_path,
                lambda rows: rows["value_set_member"].append(dict(rows["value_set_member"][0])), source=source)
    result = run_test(data.contract_path, data.connection)
    assert any(c.table == "value_set_member" and "once" in c.name for c in result.failed), \
        [(c.table, c.name) for c in result.failed]
