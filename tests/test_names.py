"""Section 9.7: names from the template."""

import pytest

from openehr_on_sql.names import Namer, finish, snake


@pytest.mark.parametrize(
    "text, name",
    [
        ("State of dress", "state_of_dress"),
        ("SpO₂", "spo2"),
        ("Stenosis ≥ 50%", "stenosis_gte_50_pct"),
        ("Fréquence cardiaque", "frequence_cardiaque"),
        ("1 minute", "_1_minute"),
        ("Order", "order_"),
        ("Height/Length", "height_length"),
        ("Größe", "grosse"),
    ],
)
def test_names(text, name):
    assert finish(snake(text)) == name


def test_long_names_are_cut_with_a_hash():
    name = finish(snake("a very long element name " * 5))
    assert len(name.encode()) <= 63
    assert name != finish(snake("a very long element name " * 6))


def test_a_key_keeps_its_name():
    namer = Namer(["id", "composition_id"])
    cols = namer.group(["id"], 0, "at0008", {"value": []})
    assert cols == {"value": "id_2"}


def test_a_column_of_the_specification_gives_its_name_up():
    """Section 9.10: the element keeps `position`, and the specification's column becomes `oe_position`."""
    namer = Namer(["id", "composition_id"])
    namer.soft_reserve("position")
    cols = namer.group(["position"], 0, "at0008", {"value": []})
    assert cols == {"value": "position"}
    assert namer.take_renames() == {"position": "oe_position"}


def test_the_first_node_keeps_its_name():
    namer = Namer()
    first = namer.group(["weight"], 0, "at0004", {"magnitude": ["magnitude"], "units": ["units"]})
    second = namer.group(["weight_units"], 0, "at0030", {"value": []})
    assert first["units"] == "weight_units"
    assert second["value"] == "weight_units_2"


def test_clones_with_the_same_name_are_numbered():
    """Section 9.10: the first keeps the name, the next take 2, 3 and so on, skipping a name already taken."""
    namer = Namer()
    names = [namer.group(["result"], 0, "at0078", {"value": []})["value"] for _ in range(2)]
    namer.group(["result_3"], 0, "at0099", {"value": []})  # a node of the template named "Result 3"
    names.append(namer.group(["result"], 0, "at0078", {"value": []})["value"])
    assert names == ["result", "result_2", "result_4"]
