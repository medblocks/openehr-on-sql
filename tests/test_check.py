"""Section 8.2: data is tested against its contract with the Data Contract CLI, in DuckDB and in PostgreSQL."""

import tempfile
from pathlib import Path

import duckdb
import pytest

from openehr_on_sql.check import run_test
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
    # A namespace has no "." or "=", which BASE allows but CDRs refuse (section 11).
    ("blood_pressure", "ehr", {"subject_namespace": "hospital.example"}, "subject_namespace"),
    ("medication_order", "medication_order_dosage", {"dose_units": None}, None),  # magnitude without units
    ("kds_diagnose", "diagnose", {"schweregrad_code": "255604002"}, None),  # not in the value set
    # The code system of a FHIR value set is its URI, not an openEHR terminology name (section 12.4).
    ("kds_diagnose", "diagnose", {"schweregrad_terminology": "SNOMED-CT"}, None),
    # A DV_EHR_URI has the scheme ehr (section 12.1); a CDR refuses any other.
    ("treat_registry", "adverse_reaction_risk_fhir_openehr", {"supporting_clinical_record_information": "https://example.org/x"},
     "supporting_clinical_record_information"),
    # A coded name that is a choice holds one of the template's names (section 9.7).
    ("treat_registry", "easi_score_redness", {"redness_name": "Itchiness"}, "redness_name"),
    # Personal name allows one of its items: a name type or a structured name, not both (section 9.2).
    ("ereferral", "referral_request_referred_to_personal_name_personal_name",
     {"structured_name_given_name": "Ann", "structured_name_family_name": "Lee"}, None),
    # A structured name, when present, has its family name (section 9.2).
    ("ereferral", "referral_request_referred_to_personal_name_personal_name",
     {"name_type": None, "structured_name_given_name": "Ann"}, None),
    # A date that the template keeps partial has no day (section 10.3).
    ("ereferral", "problem", {"date_clinically_recognised": "2019-03-01"}, "date_clinically_recognised"),
    # An interval's lower bound is not greater than its upper bound, and two quantities have the same units (section 10.4).
    ("international_patient_summary", "medication_statement_dosage",
     {"dose_amount_quantity": None, "dose_amount_interval_lower_magnitude": 10.0, "dose_amount_interval_lower_units": "mg",
      "dose_amount_interval_upper_magnitude": 5.0, "dose_amount_interval_upper_units": "mg"}, None),
    ("international_patient_summary", "medication_statement_dosage",
     {"dose_amount_quantity": None, "dose_amount_interval_lower_magnitude": 5.0, "dose_amount_interval_lower_units": "mg",
      "dose_amount_interval_upper_magnitude": 10.0, "dose_amount_interval_upper_units": "g"}, None),
    # A bound is set whole: a magnitude has its units (section 10.4).
    ("international_patient_summary", "medication_statement_dosage",
     {"dose_amount_quantity": None, "dose_amount_interval_upper_magnitude": 10.0}, None),
    # An interval with only its upper bound is a value of the element, so the quantity cannot be set too (section 12.3).
    ("international_patient_summary", "medication_statement_dosage",
     {"dose_amount_interval_lower_magnitude": None, "dose_amount_interval_lower_units": None,
      "dose_amount_interval_upper_magnitude": 10.0, "dose_amount_interval_upper_units": "mg"}, None),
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


# Section 12.4: the codes of the FHIR value sets are in the table value_set_member. When they are not, the rules
# fail: the test is the contract's rules alone, as any tool that runs an ODCS contract runs them.

LOADED = "Every value set of this contract has the number of codes of its pinned expansion."


def _failed(result) -> set[tuple[str, str]]:
    return {(c.table, c.name) for c in result.failed}


@pytest.mark.parametrize("source", SOURCES)
def test_a_value_set_that_is_not_loaded_fails(source, tmp_path):
    data = load("kds_diagnose", tmp_path, lambda rows: rows["value_set_member"].pop(), source=source)
    result = run_test(data.contract_path, data.connection)
    assert not result.passed
    assert ("value_set_member", LOADED) in _failed(result)


def test_a_missing_value_set_table_fails(tmp_path):
    data = load("kds_diagnose", tmp_path)
    con = duckdb.connect(str(tmp_path / "kds_diagnose.duckdb"))
    con.execute("DROP TABLE value_set_member")
    con.close()
    result = run_test(data.contract_path, data.connection)
    assert not result.passed
    failed = _failed(result)
    assert ("value_set_member", LOADED) in failed
    # Every rule that checks codes against a value set fails too, and names the missing table.
    assert any(c.table == "diagnose" and "value_set_member" in c.detail for c in result.failed), failed


@pytest.mark.parametrize("source", SOURCES)
def test_a_code_added_to_a_value_set_fails(source, tmp_path):
    def another_code(rows):
        rows["value_set_member"].append(dict(rows["value_set_member"][0], code="999999"))
    data = load("kds_diagnose", tmp_path, another_code, source=source)
    assert ("value_set_member", LOADED) in _failed(run_test(data.contract_path, data.connection))


@pytest.mark.parametrize("source", SOURCES)
def test_a_value_set_has_each_code_once(source, tmp_path):
    data = load("kds_diagnose", tmp_path,
                lambda rows: rows["value_set_member"].append(dict(rows["value_set_member"][0])), source=source)
    result = run_test(data.contract_path, data.connection)
    assert any(c.table == "value_set_member" and "once" in c.name for c in result.failed), \
        [(c.table, c.name) for c in result.failed]


def _given_name_repeats():
    """ereferral, with the mandatory Given name of the optional Structured name allowed to repeat: its value is then
    in a table of its own, below the row that holds Family name."""
    from lxml import etree
    from openehr_on_sql.compile import compile_template
    from openehr_on_sql.opt import read_template
    from support import template_xml
    ns = "{http://schemas.openehr.org/v1}"
    doc = etree.fromstring(template_xml("ereferral"))
    for root in doc.iter(f"{ns}children"):
        codes = {d.get("code") for d in root.findall(f"{ns}term_definitions")
                 if d.findtext(f"{ns}items[@id='text']") == "Given name"}
        for node in root.iter(f"{ns}children"):
            if node.findtext(f"{ns}rm_type_name") == "ELEMENT" and node.findtext(f"{ns}node_id") in codes:
                occ = node.find(f"{ns}occurrences")
                occ.find(f"{ns}upper_unbounded").text = "true"
                occ.remove(occ.find(f"{ns}upper"))
    path = Path(tempfile.mkdtemp()) / "ereferral.opt"
    path.write_bytes(etree.tostring(doc))
    return compile_template(read_template(str(path)))


@pytest.mark.parametrize("source", SOURCES)
@pytest.mark.parametrize("given_names", [True, False])
def test_a_mandatory_item_in_a_table_below_counts(given_names, source, tmp_path):
    """Section 9.2: a mandatory item of an optional cluster can have its value in rows of its own table."""
    contract = _given_name_repeats()
    tables = [t.name for t in contract.tables if t.name.endswith("_given_name")]
    assert tables

    def drop(rows):
        for t in tables:
            rows[t] = []
    data = load("ereferral", tmp_path, None if given_names else drop, source=source, contract=contract)
    result = run_test(data.contract_path, data.connection)
    if given_names:
        assert result.passed, [(c.table, c.column, c.name, c.detail) for c in result.failed]
    else:
        assert any("so do Given name" in c.name for c in result.failed), [(c.table, c.name) for c in result.failed]
