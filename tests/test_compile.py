"""Section 8.1: a template compiles into an ODCS contract."""

import copy
import os
from pathlib import Path

import pytest
import yaml

from lxml import etree

from openehr_on_sql.compile import TemplateError, compile_template
from openehr_on_sql.odcs import dump
from openehr_on_sql.opt import read_template
from support import NAMES, REFUSED, TEMPLATES, compile_xml, contract_for, template_xml

CONTRACTS = Path(__file__).parent / "contracts"


@pytest.mark.parametrize("name", NAMES)
def test_contract_matches_the_committed_one(name):
    """The committed contracts show what each template compiles to. UPDATE_CONTRACTS=1 rewrites them."""
    text = dump(contract_for(name))
    path = CONTRACTS / f"{name}.yaml"
    if os.environ.get("UPDATE_CONTRACTS") or not path.exists():
        CONTRACTS.mkdir(exist_ok=True)
        path.write_text(text)
    assert text == path.read_text()


@pytest.mark.parametrize("name", sorted(REFUSED))
def test_a_template_that_is_not_a_contract_template_is_refused(name):
    """Section 8.1: the compiler refuses the template, and names each thing it refuses, once."""
    with pytest.raises(TemplateError) as refused:
        compile_template(read_template(TEMPLATES / f"{name}.opt"))
    problems = [line for line in str(refused.value).splitlines() if line.startswith("- ")]
    assert len(problems) == len(REFUSED[name])
    for expected in REFUSED[name]:
        assert sum(expected in p for p in problems) == 1, expected


def test_an_element_that_allows_any_data_type_is_refused():
    """Section 12.1: the template must say which data type an element holds."""
    with pytest.raises(TemplateError, match=r"items\[at0078\]: the element allows any data type; the template must say which"):
        compile_template(read_template(TEMPLATES / "ereferral.opt"))


@pytest.mark.parametrize("name", NAMES)
def test_compiling_is_a_pure_function(name):
    assert dump(contract_for(name)) == dump(contract_for(name))


@pytest.mark.parametrize("name", NAMES)
def test_every_contract_has_ehr_and_composition(name):
    doc = yaml.safe_load(dump(contract_for(name)))
    assert doc["apiVersion"] == "v3.2.0"
    tables = {s["name"]: s for s in doc["schema"]}
    assert [p["name"] for p in tables["ehr"]["properties"]] == ["ehr_id", "subject_id", "subject_namespace"]
    assert [p["name"] for p in tables["composition"]["properties"]][:5] == [
        "id", "ehr_id", "start_time", "end_time", "composer_name"]
    assert "customProperties" not in dump(contract_for(name))


def test_growth_chart_tables():
    c = contract_for("growth_chart")
    assert [t.name for t in c.tables] == [
        "ehr", "composition", "body_weight", "body_weight_confounding_factors", "height_length",
        "body_mass_index", "head_circumference", "head_circumference_confounding_factors"]
    bw = c.table("body_weight")
    # HISTORY.events is not ordered in the template, so there is no position (section 9.3).
    assert [col.name for col in bw.columns] == [
        "id", "composition_id", "event_type", "time", "weight_magnitude", "weight_units", "comment", "state_of_dress"]
    assert bw.column("event_type").valid_values == ["Any event", "Birth"]
    assert bw.column("weight_magnitude").required
    assert bw.column("weight_units").valid_values == ["kg", "[lb_av]", "g"]
    assert bw.single_entry


def test_position_only_where_the_template_orders():
    c = contract_for("growth_chart")
    assert c.table("body_weight_confounding_factors").position_column == "position"  # ITEM_TREE items ordered
    assert c.table("head_circumference_confounding_factors").position_column is None  # not ordered
    assert c.table("body_weight").position_column is None
    assert all(t.position_column is None for t in contract_for("blood_pressure").tables)


def test_an_element_named_position_keeps_its_name():
    hl = contract_for("growth_chart").table("height_length")
    assert "position" in [c.name for c in hl.columns]
    assert hl.position_column is None


def test_a_column_of_the_specification_gives_its_name_to_the_template():
    """Section 9.10: an element named Time takes `time`, and the event's time becomes `oe_time`."""
    xml = _edit("blood_pressure", lambda doc: _rename_term(doc, "at0033", "Time"))  # "Comment"
    bp = _compile(xml).table("blood_pressure")
    assert bp.time_column == "oe_time"
    names = [c.name for c in bp.columns]
    assert "oe_time" in names and "time" in names


def test_local_codes_are_held_by_their_text():
    bp = contract_for("blood_pressure").table("blood_pressure")
    position = bp.column("position")
    assert position.valid_values == ["Standing", "Sitting", "Reclining", "Lying", "Lying with tilt to left"]
    assert bp.column("position_code") is None and bp.column("position_terminology") is None


def test_one_unit_is_not_a_column():
    bp = contract_for("blood_pressure").table("blood_pressure")
    assert bp.column("systolic").logical_type == "number"
    assert bp.column("systolic").description.startswith("Systolic, in mm[Hg]: ")
    assert bp.column("systolic_units") is None
    binding = next(b for b in bp.bindings.values() if b.element.name == "Systolic")
    assert binding.groups[0].fixed == {"units": "mm[Hg]"}


def test_interval_events_take_width_and_math_function_from_the_template():
    bp = contract_for("blood_pressure").table("blood_pressure")
    names = [c.name for c in bp.columns]
    assert "width" not in names and not any(n.startswith("math_function") for n in names)  # PT24H and mean are fixed
    pulse = contract_for("news2").table("pulse_heart_beat")
    assert pulse.width_column == "width" and not pulse.column("width").required  # Maximum leaves the width open
    rule = next(r for r in pulse.rules if r.id == "pulse_heart_beat_width")
    assert "(event_type = 'Maximum' AND width IS NULL)" in rule.query


def test_the_generic_event_is_the_default():
    bp = contract_for("blood_pressure").table("blood_pressure")
    assert bp.default_event == 0 and not bp.column("event_type").required
    assert contract_for("growth_chart").table("body_weight").default_event == 0


def test_an_open_math_function_is_refused():
    def drop_codes(doc):
        for attr in doc.iter(f"{{{NS}}}attributes"):
            if attr.findtext(f"{{{NS}}}rm_attribute_name") == "math_function":
                for code in attr.iter(f"{{{NS}}}code_list"):
                    code.getparent().remove(code)
    with pytest.raises(TemplateError, match="math function"):
        _compile(_edit("blood_pressure", drop_codes))


def test_codes_of_other_terminologies_are_checked_as_pairs():
    xml = _edit("blood_pressure", lambda doc: _set_terminology(doc, "at1001", "SNOMED-CT"))  # Position
    bp = _compile(xml).table("blood_pressure")
    assert bp.column("position_code") is not None
    rule = next(r for r in bp.rules if r.id == "position_code")
    assert "(position_terminology = 'SNOMED-CT' AND position_code = 'at1001')" in rule.query


def test_ordinals_have_their_pairs():
    news2 = contract_for("news2").table("national_early_warning_score_2_news2")
    rule = next(r for r in news2.rules if r.id == "respiration_rate_pairs")
    assert "(respiration_rate = 3 AND respiration_rate_symbol = '≥25')" in rule.query
    assert news2.column("respiration_rate_code") is None


def test_descriptions_come_from_openehr():
    c = contract_for("blood_pressure")
    assert c.table("ehr").description.startswith("The EHR object is the root object and access point of an EHR")
    assert c.table("composition").column("start_time").description.startswith("Start time of the clinical session")
    assert c.table("blood_pressure").column("time").description.startswith("Time of this event.")


def test_codes_of_a_fhir_value_set_are_checked_against_it():
    c = contract_for("kds_diagnose")
    diagnose = c.table("diagnose")
    url = "http://hl7.org/fhir/ValueSet/condition-severity"
    assert diagnose.column("schweregrad_code").value_set == url
    rule = next(r for r in diagnose.rules if r.id == "schweregrad_value_set")
    assert f"m.value_set = '{url}' AND m.system = r.schweregrad_terminology" in rule.query
    assert "FROM value_set_member AS m" in rule.query
    # lebensphase-de binds two elements; the contract names it once.
    assert len(c.value_sets) == 6 and c.value_sets[0] == url
    members = c.tables[-1]
    assert members.name == "value_set_member"
    assert [col.name for col in members.columns] == [
        "value_set", "system", "code", "display"]
    assert [r.id for r in members.rules] == ["value_set_member_key", "value_set_member_loaded"]
    doc = yaml.safe_load(dump(c))
    prop = next(p for s in doc["schema"] if s["name"] == "diagnose" for p in s["properties"]
                if p["name"] == "schweregrad_code")
    assert prop["authoritativeDefinitions"] == [{"type": "valueSet", "url": url}]


def test_a_contract_without_value_sets_has_no_value_set_table():
    assert "value_set_member" not in [t.name for t in contract_for("blood_pressure").tables]


def test_a_template_table_gives_up_the_name_of_the_value_set_table():
    xml = _edit("blood_pressure", lambda doc: _rename_term(doc, "at0000", "Value set member"))
    names = [t.name for t in _compile(xml).tables]
    assert "value_set_member" not in names
    assert any(n.startswith("value_set_member_") for n in names)


SEVERITY = "terminology://fhir.hl7.org/ValueSet/$expand?url=http://hl7.org/fhir/ValueSet/condition-severity"


def test_a_version_is_part_of_the_canonical_url():
    def pin(doc):
        for el in doc.iter(f"{{{NS}}}referenceSetUri"):
            if el.text == SEVERITY:
                el.text = SEVERITY + "|4.0.1"
    c = _compile(_edit("kds_diagnose", pin))
    url = "http://hl7.org/fhir/ValueSet/condition-severity|4.0.1"
    assert c.value_sets[0] == url
    rule = next(r for r in c.table("diagnose").rules if r.id == "schweregrad_value_set")
    assert f"m.value_set = '{url}'" in rule.query


@pytest.mark.parametrize("value, canonical", [
    # A canonical URL written encoded is the same value set.
    ("http%3A%2F%2Fhl7.org%2Ffhir%2FValueSet%2Fcondition-severity", "http://hl7.org/fhir/ValueSet/condition-severity"),
    # ECL, as a FHIR implicit value set of SNOMED CT; a space is %20, and a "+" stays a "+".
    ("http://snomed.info/sct?fhir_vs=ecl/<<%20404684003%20:%20363698007%20=%20<<%2039057004",
     "http://snomed.info/sct?fhir_vs=ecl/<< 404684003 : 363698007 = << 39057004"),
    ("http://example.org/a+b%26c%25", "http://example.org/a+b&c%"),
])
def test_the_value_of_url_is_decoded_once(value, canonical):
    """Section 12.4: the value of url is read as a URI query reads it."""
    def bind(doc):
        for el in doc.iter(f"{{{NS}}}referenceSetUri"):
            if el.text == SEVERITY:
                el.text = SEVERITY.removesuffix("http://hl7.org/fhir/ValueSet/condition-severity") + value
    c = _compile(_edit("kds_diagnose", bind))
    assert canonical in c.value_sets
    rule = next(r for r in c.table("diagnose").rules if r.id == "schweregrad_value_set")
    assert "m.value_set = '" + canonical.replace("'", "''") + "'" in rule.query


@pytest.mark.parametrize("uri", [
    SEVERITY + "&displayLanguage=de",                      # a further parameter
    SEVERITY.replace("ValueSet/$expand", "valueset/$expand"),  # another case
    " " + SEVERITY,                                        # white space
    "terminology://fhir.hl7.org/ValueSet/$expand?url=",   # no canonical URL
    "terminology://snomed.info/ecl/<<272741003",           # another form
    SEVERITY + "%2",                                       # a broken percent-encoding
    SEVERITY.replace("condition-severity", "condition%ZZseverity"),
    SEVERITY + "%FF",                                      # not UTF-8
    "terminology://fhir.hl7.org/ValueSet/$expand?url=%20",  # only a space
    SEVERITY + "%0A",                                      # a control character
])
def test_a_reference_set_uri_of_another_form_is_refused(uri):
    """Section 12.4: only a FHIR value set, in the one form, binds a coded text."""
    def other(doc):
        for el in doc.iter(f"{{{NS}}}referenceSetUri"):
            if el.text == SEVERITY:
                el.text = uri
    with pytest.raises(TemplateError, match=r"(?s)/value: the referenceSetUri .* does not have the form .*section 12\.4"):
        _compile(_edit("kds_diagnose", other))


def test_an_instruction_holds_one_activity_in_its_row():
    c = contract_for("medication_order")
    order = c.table("medication_order")
    assert order.rm_type == "INSTRUCTION" and order.activity.node_id == "at0001"
    # The activity's description merges into the row; narrative, expiry_time and timing have no column.
    assert [col.name for col in order.columns][:3] == ["id", "composition_id", "medication_item"]
    assert not {"narrative", "expiry_time", "timing"} & {col.name for col in order.columns}
    assert "medication_order_dosage" in [t.name for t in c.tables]


def _activity_attribute(doc):
    return next(a for a in doc.iter(f"{{{NS}}}attributes") if a.findtext(f"{{{NS}}}rm_attribute_name") == "activities")


def test_an_instruction_with_two_kinds_of_activity_is_refused():
    import copy

    def second(doc):
        attr = _activity_attribute(doc)
        activity = copy.deepcopy(attr.find(f"{{{NS}}}children"))
        activity.find(f"{{{NS}}}node_id").text = "at9001"
        attr.append(activity)
    with pytest.raises(TemplateError, match="2 kinds of activity"):
        _compile(_edit("medication_order", second))


@pytest.mark.parametrize("attribute", ["narrative", "timing"])
def test_an_instruction_that_requires_what_a_contract_leaves_out_is_refused(attribute):
    def require(doc):
        owner = _activity_attribute(doc).getparent()  # the INSTRUCTION
        if attribute == "timing":
            owner = _activity_attribute(doc).find(f"{{{NS}}}children")  # the ACTIVITY
        attr = etree.SubElement(owner, f"{{{NS}}}attributes")
        attr.set("{http://www.w3.org/2001/XMLSchema-instance}type", "C_SINGLE_ATTRIBUTE")
        etree.SubElement(attr, f"{{{NS}}}rm_attribute_name").text = attribute
        existence = etree.SubElement(attr, f"{{{NS}}}existence")
        for tag, text in (("lower_included", "true"), ("upper_included", "true"), ("lower_unbounded", "false"),
                          ("upper_unbounded", "false"), ("lower", "1"), ("upper", "1")):
            etree.SubElement(existence, f"{{{NS}}}{tag}").text = text
        etree.SubElement(attr, f"{{{NS}}}match_negated").text = "false"
    with pytest.raises(TemplateError, match="a contract leaves out"):
        _compile(_edit("medication_order", require))


def _allow_text(doc, coded):
    """Adds DV_TEXT next to the DV_CODED_TEXT `coded` in ELEMENT.value: coded text with a fallback to text."""
    value = coded.getparent()
    text = etree.SubElement(value, f"{{{NS}}}children")
    text.set("{http://www.w3.org/2001/XMLSchema-instance}type", "C_COMPLEX_OBJECT")
    etree.SubElement(text, f"{{{NS}}}rm_type_name").text = "DV_TEXT"
    occurrences = etree.SubElement(text, f"{{{NS}}}occurrences")
    for tag, t in (("lower_included", "true"), ("upper_included", "true"), ("lower_unbounded", "false"),
                   ("upper_unbounded", "false"), ("lower", "1"), ("upper", "1")):
        etree.SubElement(occurrences, f"{{{NS}}}{tag}").text = t
    etree.SubElement(text, f"{{{NS}}}node_id")


def _coded_with(doc, find):
    """The DV_CODED_TEXT whose defining_code holds `find`, a code or a referenceSetUri."""
    for el in doc.iter(f"{{{NS}}}code_list", f"{{{NS}}}referenceSetUri"):
        if el.text == find:
            node = el.getparent()
            while node.findtext(f"{{{NS}}}rm_type_name") != "DV_CODED_TEXT":
                node = node.getparent()
            return node
    raise AssertionError(find)


def test_a_text_holds_text_only():
    """Section 12.2: a DV_TEXT element is one column, and is never exported as a coded text."""
    from openehr_on_sql.export import _value

    bp = contract_for("blood_pressure").table("blood_pressure")
    binding = next(b for b in bp.bindings.values() if b.element.name == "Comment")
    assert [g.rm_type for g in binding.groups] == ["DV_TEXT"] and not binding.loose_coded
    assert bp.column("comment_code") is None
    assert _value(binding.groups[0], {"comment": "Cuff too small"}) == {"_type": "DV_TEXT", "value": "Cuff too small"}


def test_coded_text_with_a_fallback_to_text_for_local_codes():
    from openehr_on_sql.export import _value

    bp = _compile(_edit("blood_pressure", lambda doc: _allow_text(doc, _coded_with(doc, "at1001")))).table("blood_pressure")
    binding = next(b for b in bp.bindings.values() if b.element.name == "Position")
    assert binding.loose_coded
    # Local codes are held by their text, and any other text is allowed (section 12.2).
    assert bp.column("position").valid_values is None and bp.column("position_code") is None
    g = binding.groups[0]
    assert _value(g, {"position": "Sitting"})["defining_code"]["code_string"] == "at1001"
    assert _value(g, {"position": "Kneeling"}) == {"_type": "DV_TEXT", "value": "Kneeling"}


def test_coded_text_with_a_fallback_to_text_for_a_value_set():
    from openehr_on_sql.export import _value

    diagnose = _compile(_edit("kds_diagnose", lambda doc: _allow_text(doc, _coded_with(doc, SEVERITY)))) \
        .table("diagnose")
    binding = next(b for b in diagnose.bindings.values() if b.element.name == "Schweregrad")
    assert binding.loose_coded
    rules = {r.id for r in diagnose.rules}
    # A code has its terminology and its text, and is a code of the value set; text alone is allowed.
    assert {"schweregrad_coded", "schweregrad_value_set"} <= rules
    assert "schweregrad_set_together" not in rules
    g = binding.groups[0]
    assert _value(g, {"schweregrad": "Quite bad"}) == {"_type": "DV_TEXT", "value": "Quite bad"}
    coded = _value(g, {"schweregrad": "Severe", "schweregrad_code": "24484000",
                       "schweregrad_terminology": "http://snomed.info/sct"})
    assert coded["_type"] == "DV_CODED_TEXT" and coded["defining_code"]["code_string"] == "24484000"


def _actions(contract_or_template):
    from openehr_on_sql.opt import read_template

    t = read_template(TEMPLATES / f"{contract_or_template}.opt")

    def walk(o):
        if o.rm_type == "ACTION":
            yield o
        for a in o.attributes:
            for c in a.children:
                yield from walk(c)
    return list(walk(t.definition))


def test_an_action_is_exported_in_its_completed_careflow_step():
    """Section 9.13: a row of an action means it was carried out; a template with one step fixes that step."""
    from openehr_on_sql.compile import ism_step

    steps = [(a.archetype_id, *[x for i, x in enumerate(ism_step(a)) if i != 1]) for a in _actions("international_patient_summary")]
    assert steps == [
        ("openEHR-EHR-ACTION.medication.v1", "532", "at0007"),  # Medication course completed
        ("openEHR-EHR-ACTION.medication.v1", "245", "at0006"),  # Dose administered: the only step the template keeps
        ("openEHR-EHR-ACTION.procedure.v1", "532", "at0043"),  # Procedure completed
        ("openEHR-EHR-ACTION.care_plan.v0", "532", "at0013"),  # Care Plan Completed
    ]
    # Two completed steps (Medication course completed, Prescription fulfilled): the row cannot say which.
    [ccta] = _actions("ccta_report")
    state, matches, careflow = ism_step(ccta)
    assert (state, careflow, len(matches)) == ("532", None, 2)


def test_an_action_has_its_time_and_its_description_and_no_state():
    procedure = contract_for("procedure").table("procedure")
    assert procedure.rm_type == "ACTION"
    assert [c.name for c in procedure.columns][:4] == ["id", "composition_id", "time", "procedure_name"]
    assert procedure.column("time").required
    assert not {"careflow_step", "current_state", "transition", "reason", "instruction_details"} & \
        {c.name for c in procedure.columns}


def _drop_completed_step(doc):
    """Removes the completed careflow step of the procedure action of IPS, so that no step is completed."""
    for ism in doc.iter(f"{{{NS}}}children"):
        if ism.findtext(f"{{{NS}}}rm_type_name") != "ISM_TRANSITION":
            continue
        if any(c.text == "at0043" for c in ism.iter(f"{{{NS}}}code_list")):
            ism.getparent().remove(ism)
            return
    raise AssertionError("no completed step")


def test_an_action_without_a_completed_step_is_refused():
    with pytest.raises(TemplateError, match=r"no careflow step is completed \(Procedure planned, .*a contract template must "
                                            r"keep a completed step"):
        _compile(_edit("international_patient_summary", _drop_completed_step))


def test_an_action_that_requires_instruction_details_is_refused():
    def require(doc):
        action = next(c for c in doc.iter(f"{{{NS}}}children") if c.findtext(f"{{{NS}}}rm_type_name") == "ACTION")
        attr = etree.SubElement(action, f"{{{NS}}}attributes")
        attr.set("{http://www.w3.org/2001/XMLSchema-instance}type", "C_SINGLE_ATTRIBUTE")
        etree.SubElement(attr, f"{{{NS}}}rm_attribute_name").text = "instruction_details"
        existence = etree.SubElement(attr, f"{{{NS}}}existence")
        for tag, text in (("lower_included", "true"), ("upper_included", "true"), ("lower_unbounded", "false"),
                          ("upper_unbounded", "false"), ("lower", "1"), ("upper", "1")):
            etree.SubElement(existence, f"{{{NS}}}{tag}").text = text
        etree.SubElement(attr, f"{{{NS}}}match_negated").text = "false"
    with pytest.raises(TemplateError, match="requires instruction_details"):
        _compile(_edit("procedure", require))


# Templates edited for one test ----------------------------------------------------

NS = "http://schemas.openehr.org/v1"


def _edit(name, change):
    doc = etree.fromstring(template_xml(name))
    change(doc)
    return etree.tostring(doc)


_compile = compile_xml


def _rename_term(doc, code, text):
    for td in doc.iter(f"{{{NS}}}term_definitions"):
        if td.get("code") == code:
            for item in td.findall(f"{{{NS}}}items"):
                if item.get("id") == "text":
                    item.text = text


def _set_terminology(doc, code, terminology):
    for phrase in doc.iter(f"{{{NS}}}children"):
        if code in [c.text for c in phrase.findall(f"{{{NS}}}code_list")]:
            phrase.find(f"{{{NS}}}terminology_id/{{{NS}}}value").text = terminology


def _as_state(terminal=None):
    """Wraps the coded text of Position in a DV_STATE, optionally with is_terminal fixed by the template."""
    xsi = "{http://www.w3.org/2001/XMLSchema-instance}type"

    def mandatory():
        """Existence 1..1: DV_STATE.value and is_terminal are mandatory in the RM."""
        existence = etree.Element(f"{{{NS}}}existence")
        for tag, text in (("lower_included", "true"), ("upper_included", "true"), ("lower_unbounded", "false"),
                          ("upper_unbounded", "false"), ("lower", "1"), ("upper", "1")):
            etree.SubElement(existence, f"{{{NS}}}{tag}").text = text
        return existence

    def edit(doc):
        coded = _coded_with(doc, "at1001")
        value = coded.getparent()
        state = etree.Element(f"{{{NS}}}children")
        state.set(xsi, "C_COMPLEX_OBJECT")
        etree.SubElement(state, f"{{{NS}}}rm_type_name").text = "DV_STATE"
        state.append(copy.deepcopy(coded.find(f"{{{NS}}}occurrences")))
        etree.SubElement(state, f"{{{NS}}}node_id")
        inner = etree.SubElement(state, f"{{{NS}}}attributes")
        inner.set(xsi, "C_SINGLE_ATTRIBUTE")
        etree.SubElement(inner, f"{{{NS}}}rm_attribute_name").text = "value"
        inner.append(mandatory())
        etree.SubElement(inner, f"{{{NS}}}match_negated").text = "false"
        value.replace(coded, state)
        inner.append(coded)
        if terminal is not None:
            attr = etree.SubElement(state, f"{{{NS}}}attributes")
            attr.set(xsi, "C_SINGLE_ATTRIBUTE")
            etree.SubElement(attr, f"{{{NS}}}rm_attribute_name").text = "is_terminal"
            attr.append(mandatory())
            etree.SubElement(attr, f"{{{NS}}}match_negated").text = "false"
            prim = etree.SubElement(attr, f"{{{NS}}}children")
            prim.set(xsi, "C_PRIMITIVE_OBJECT")
            etree.SubElement(prim, f"{{{NS}}}rm_type_name").text = "BOOLEAN"
            prim.append(copy.deepcopy(coded.find(f"{{{NS}}}occurrences")))
            etree.SubElement(prim, f"{{{NS}}}node_id")
            item = etree.SubElement(prim, f"{{{NS}}}item")
            item.set(xsi, "C_BOOLEAN")
            etree.SubElement(item, f"{{{NS}}}true_valid").text = str(terminal).lower()
            etree.SubElement(item, f"{{{NS}}}false_valid").text = str(not terminal).lower()
    return edit


@pytest.mark.parametrize("terminal", [None, True])
def test_a_state_is_its_coded_text(terminal):
    """Section 12.5: DV_STATE has the columns of its coded text; is_terminal comes from the template, else false."""
    from openehr_on_sql.export import _value

    bp = _compile(_edit("blood_pressure", _as_state(terminal))).table("blood_pressure")
    binding = next(b for b in bp.bindings.values() if b.element.name == "Position")
    [g] = binding.groups
    assert g.rm_type == "DV_STATE"
    assert bp.column("position").valid_values and bp.column("position_is_terminal") is None
    state = _value(g, {"position": "Sitting"})
    assert state["_type"] == "DV_STATE" and state["is_terminal"] is bool(terminal)
    assert state["value"]["defining_code"]["code_string"] == "at1001"
    assert _value(g, {"position": None}) is None


def test_a_paragraph_is_refused_as_deprecated():
    """Section 12.1: DV_PARAGRAPH is deprecated in the Reference Model."""
    def paragraph(doc):
        node = next(n for n in doc.iter(f"{{{NS}}}rm_type_name") if n.text == "DV_TEXT")
        node.text = "DV_PARAGRAPH"
    with pytest.raises(TemplateError, match="DV_PARAGRAPH is deprecated"):
        _compile(_edit("admin_test", paragraph))


def _bare_interval(doc):
    """The children of the value of the specimen's collection time: DV_DATE_TIME and a bare DV_INTERVAL."""
    node = next(n for n in doc.iter(f"{{{NS}}}rm_type_name") if n.text == "DV_INTERVAL")
    return node.getparent().getparent()


def test_a_bare_interval_takes_the_type_of_the_other_value():
    """Section 10.4: a value or a bare DV_INTERVAL is a value or an interval of that value."""
    c = contract_for("breast_tumour_size")
    t = next(t for t in c.tables if any(col.name == "collection_date_time_interval_lower" for col in t.columns))
    lower, upper = t.column("collection_date_time_interval_lower"), t.column("collection_date_time_interval_upper")
    assert lower.logical_type == upper.logical_type == t.column("collection_date_time_date_time").logical_type
    assert not any("collection" in w.lower() and "DV_INTERVAL" in w for w in c.warnings)


def test_a_bare_interval_alone_is_refused():
    """Section 10.4: with no other type, nothing in the template says what the bounds hold."""
    def alone(doc):
        attr = _bare_interval(doc)
        for child in attr.findall(f"{{{NS}}}children"):
            if child.findtext(f"{{{NS}}}rm_type_name") != "DV_INTERVAL":
                attr.remove(child)
    with pytest.raises(TemplateError, match="does not say the type of the bounds of DV_INTERVAL"):
        _compile(_edit("breast_tumour_size", alone))


@pytest.mark.parametrize("pattern, good, bad", [
    ("yyyy-??-XX", ["2019", "2019-03"], ["2019-03-01", "19"]),
    ("yyyy-mm-XX", ["2019-03"], ["2019"]),
    ("yyyy-mm-ddTXX:XX:XX", ["2019-03-01"], ["2019-03-01T10Z"]),
    ("yyyy-mm-ddTHH:??:XX", ["2019-03-01T10Z", "2019-03-01T10:30+01:00"], ["2019-03-01T10", "2019-03-01"]),
    ("HH:MM:XX", ["10:30Z"], ["10:30", "10:30:15Z"]),
])
def test_a_partial_pattern_allows_its_values_only(pattern, good, bad):
    """Section 10.3: XX forbids a field, ?? makes it optional, and a time has an offset."""
    import re
    from openehr_on_sql.compile import partial_regex
    rx = partial_regex(pattern)
    assert all(re.match(rx, v) for v in good) and not any(re.match(rx, v) for v in bad), rx
