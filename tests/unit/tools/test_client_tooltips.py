from typing import TypedDict

import pytest

from tools.client_tooltips import compare_captures


class _AuditRow(TypedDict):
    id: str
    variant: str
    status: str
    fields: dict[str, str]


class _Audit(TypedDict):
    build: str
    language: str
    records: list[_AuditRow]


class _Capture(TypedDict):
    id: str
    variant: str
    level: int
    source: str
    observed: dict[str, list[str] | str]


class _Snapshot(TypedDict):
    build: str
    language: str
    context: str
    captures: list[_Capture]


@pytest.fixture
def example() -> tuple[_Audit, _Snapshot]:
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
    row: _AuditRow = {"id": "item", "variant": "Test", "status": "checked", "fields": fields}
    other: _AuditRow = {
        "id": "other",
        "variant": "Test",
        "status": "checked",
        "fields": fields,
    }
    audit: _Audit = {"build": "1", "language": "English", "records": [row, other]}
    capture: _Capture = {
        "id": "item",
        "variant": "Test",
        "level": 2,
        "source": "example.png",
        "observed": {"tabs": ["Hit", "Support"], "properties": ["Level: 2", "Cost: 7 Mana"]},
    }
    snapshot: _Snapshot = {
        "build": "1",
        "language": "English",
        "context": "unsocketed",
        "captures": [capture],
    }
    return audit, snapshot


@pytest.mark.shared_native("tooltip.compare_captures")
@pytest.mark.usefixtures("check_native_calls")
def test_capture_checks_order_and_precision_at_selected_level(
    example: tuple[_Audit, _Snapshot],
) -> None:
    audit, snapshot = example
    assert not list(compare_captures(audit, snapshot))
    observed = snapshot["captures"][0]["observed"]
    tabs = observed["tabs"]
    assert isinstance(tabs, list)
    tabs.reverse()
    properties = observed["properties"]
    assert isinstance(properties, list)
    properties[1] = "Cost: 7.00 Mana"
    issues = list(compare_captures(audit, snapshot))
    assert [issue["field"] for issue in issues] == ["tabs", "properties"]
    assert issues[1]["local"] == ["Level: 2", "Cost: 7 Mana"]


@pytest.mark.shared_native("tooltip.compare_captures")
@pytest.mark.usefixtures("check_native_calls")
def test_reject_incomparable_captures(example: tuple[_Audit, _Snapshot]) -> None:
    audit, snapshot = example
    cases: list[_Snapshot] = [
        {
            "build": "2",
            "language": "English",
            "context": "unsocketed",
            "captures": snapshot["captures"],
        },
        {
            "build": "1",
            "language": "French",
            "context": "unsocketed",
            "captures": snapshot["captures"],
        },
        {
            "build": "1",
            "language": "English",
            "context": "equipped",
            "captures": snapshot["captures"],
        },
    ]
    for changed in cases:
        with pytest.raises(ValueError, match="English"):
            pytest.fail(str(list(compare_captures(audit, changed))))
    snapshot["captures"][0]["level"] = 3
    with pytest.raises(ValueError, match="outside visible"):
        pytest.fail(str(list(compare_captures(audit, snapshot))))
    audit["records"].append(audit["records"][0])
    with pytest.raises(ValueError, match="found 2"):
        pytest.fail(str(list(compare_captures(audit, snapshot))))
