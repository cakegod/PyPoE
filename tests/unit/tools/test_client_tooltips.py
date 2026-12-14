import pytest

from tools.client_tooltips import compare_captures


@pytest.fixture
def example():
    fields = {
        "gem_format": "3",
        "gem_static[cost_types]": "Mana",
        "gem_levels[1]": "True",
        "gem_levels[1].cost_amounts": "3",
        "gem_levels[2]": "True",
        "gem_levels[2].cost_amounts": "7",
        "skill_section1_name": "Support",
        "skill_section1_kind": "support",
        "skill_section1_text": "Supports",
        "skill_section2_name": "Hit",
        "skill_section2_text": "Hits",
    }
    row = {"id": "item", "variant": "Test", "status": "checked", "fields": fields}
    audit = {"build": "1", "language": "English", "records": [row, dict(row, id="other")]}
    capture = {
        "id": "item",
        "variant": "Test",
        "level": 2,
        "source": "example.png",
        "observed": {"tabs": ["Hit", "Support"], "properties": ["Level: 2", "Cost: 7 Mana"]},
    }
    snapshot = {"build": "1", "language": "English", "context": "unsocketed", "captures": [capture]}
    return audit, snapshot


def test_capture_checks_order_and_precision_at_selected_level(example):
    audit, snapshot = example
    assert not list(compare_captures(audit, snapshot))
    observed = snapshot["captures"][0]["observed"]
    observed["tabs"].reverse()
    observed["properties"][1] = "Cost: 7.00 Mana"
    issues = list(compare_captures(audit, snapshot))
    assert [issue["field"] for issue in issues] == ["tabs", "properties"]
    assert issues[1]["local"] == ["Level: 2", "Cost: 7 Mana"]


def test_reject_incomparable_captures(example):
    audit, snapshot = example
    for key, value in (("build", "2"), ("language", "French"), ("context", "equipped")):
        with pytest.raises(ValueError, match="English"):
            list(compare_captures(audit, {**snapshot, key: value}))
    snapshot["captures"][0]["level"] = 3
    with pytest.raises(ValueError, match="outside visible"):
        list(compare_captures(audit, snapshot))
    audit["records"].append(audit["records"][0])
    with pytest.raises(ValueError, match="found 2"):
        list(compare_captures(audit, snapshot))
