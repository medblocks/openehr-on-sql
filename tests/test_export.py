"""Section 8.3: conforming rows become compositions that every CDR accepts, from every data source."""

import json

import pytest

from openehr_on_sql.export import Ledger, Settings, export
from support import NAMES
from conftest_db import cdr, load

SOURCES = ["duckdb", "postgres"]
CDRS = ["ehrbase", "ferroehr"]


@pytest.mark.parametrize("source", SOURCES)
@pytest.mark.parametrize("name", NAMES)
def test_compositions_are_built(name, source, tmp_path):
    data = load(name, tmp_path, source=source)
    outcomes = list(export(data.contract, data.open_source(), None, Ledger(None), Settings(), tmp_path / "out"))
    assert outcomes and all(o.status == "built" for o in outcomes)
    comp = json.loads((tmp_path / "out" / f"{outcomes[0].composition_id}.json").read_text())
    assert comp["_type"] == "COMPOSITION"
    assert comp["archetype_details"]["template_id"]["value"] == data.contract.template.template_id
    assert comp["composer"]["name"] == "Dr. Example"
    assert comp["content"]


def test_both_sources_build_the_same_compositions(tmp_path):
    built = {}
    for source in SOURCES:
        folder = tmp_path / source
        folder.mkdir()
        data = load("growth_chart", folder, source=source)
        out = folder / "out"
        list(export(data.contract, data.open_source(), None, Ledger(None), Settings(), out))
        built[source] = {p.name: json.loads(p.read_text()) for p in sorted(out.iterdir())}
    assert built["duckdb"] == built["postgres"]


def test_one_observation_holds_both_events(tmp_path):
    data = load("growth_chart", tmp_path)
    [o, *_] = export(data.contract, data.open_source(), None, Ledger(None), Settings(), tmp_path / "out")
    comp = json.loads((tmp_path / "out" / f"{o.composition_id}.json").read_text())
    weights = [c for c in comp["content"] if c["archetype_node_id"] == "openEHR-EHR-OBSERVATION.body_weight.v2"]
    assert len(weights) == 1
    events = weights[0]["data"]["events"]
    assert [e["name"]["value"] for e in events] == ["Any event", "Birth"]
    weight = events[0]["data"]["items"][0]
    assert weight["archetype_node_id"] == "at0004" and weight["value"]["_type"] == "DV_QUANTITY"
    factors = [i for i in events[0]["state"]["items"] if i["archetype_node_id"] == "at0025"]
    assert len(factors) == 2  # two rows of body_weight_confounding_factors


# Templates whose compositions a CDR still refuses, and why. Each is listed under "What is not
# supported yet" in README.md. The marks are strict: when the export is fixed, the test fails
# until its mark is taken away.
CODED_NAME = "an element whose name the template constrains to DV_CODED_TEXT gets a DV_TEXT name"
REFUSED = {
    ("ccta_report", "ehrbase"): CODED_NAME,
    ("ccta_report", "ferroehr"): CODED_NAME,
    ("treat_registry", "ehrbase"): CODED_NAME,
    ("treat_registry", "ferroehr"): CODED_NAME,
    ("international_patient_summary", "ehrbase"): CODED_NAME,
    ("international_patient_summary", "ferroehr"): CODED_NAME,
    ("covid19_infection_report", "ehrbase"): "a coded text with an external code fixed by the template needs the template's text",
    ("covid19_infection_report", "ferroehr"): "a coded text with an external code fixed by the template needs the template's text",
    ("ereferral", "ehrbase"): "a slot cluster in a protocol is written twice where the template allows it 0..1",
    ("ereferral", "ferroehr"): "a slot cluster in a protocol is written twice where the template allows it 0..1",
    ("molecular_pathology", "ehrbase"): "a slot cluster nested in another slot cluster loses its archetype id",
}


def _cases():
    for name in NAMES:
        for source in SOURCES:
            for target in CDRS:
                reason = REFUSED.get((name, target))
                marks = [pytest.mark.xfail(reason=reason, strict=True)] if reason else []
                yield pytest.param(name, source, target, marks=marks, id=f"{name}-{source}-{target}")


@pytest.mark.parametrize("name, source, target", list(_cases()))
def test_the_cdr_accepts_the_compositions(name, source, target, tmp_path):
    client = cdr(target)
    data = load(name, tmp_path, source=source)
    ledger = Ledger(tmp_path / "ledger.json")
    first = list(export(data.contract, data.open_source(), client, ledger, Settings()))
    assert first and all(o.status == "committed" for o in first), [o.detail for o in first if o.status != "committed"]
    again = list(export(data.contract, data.open_source(), client, Ledger(tmp_path / "ledger.json"), Settings()))
    assert all(o.status == "skipped" for o in again)
    ehr_id = data.open_source().rows("ehr")[0]["ehr_id"]
    stored = client.http.get(f"/ehr/{ehr_id}/composition/{first[0].uid}", headers={"Accept": "application/json"})
    assert stored.status_code == 200, stored.text[:500]
    assert stored.json()["archetype_details"]["template_id"]["value"] == data.contract.template.template_id
