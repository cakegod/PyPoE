"""Offline tooltip review must not erase differences in mechanics or ownership."""

from typing import NotRequired, TypedDict

import pytest

from tools.gem_parity import compare, differences, normalize


class _Record(TypedDict):
    status: str
    fields: dict[str, str]
    name: str
    variant: NotRequired[str]


class _Audit(TypedDict):
    language: str
    records: list[_Record]
    build: NotRequired[str]


class _Reference(TypedDict):
    tags: list[str]
    parts: list[tuple[str, str]]
    title: NotRequired[str]


@pytest.mark.shared_native("tooltip.normalize")
@pytest.mark.usefixtures("check_native_calls")
def test_normalize_preserves_sign_and_numeric_changes() -> None:
    assert normalize("Cooldown Time: 4.00 s (2 Times)") == normalize("Cooldown Time: 4s (2 uses)")
    assert normalize("-(0-10)%") == normalize("(-10-0)%") != normalize("(0-10)%")
    assert normalize("0.15 s") != normalize("1.5 s")


@pytest.mark.shared_native("tooltip.differences")
@pytest.mark.usefixtures("check_native_calls")
def test_tab_match_distinguishes_changed_missing_and_misplaced() -> None:
    fields = {
        "skill_section1_name": "Hit",
        "skill_section1_text": "Deals 10 damage\nKnocks Back",
        "skill_section2_name": "Blast",
        "skill_section2_text": "Deals 20 damage",
    }
    reference: _Reference = {
        "tags": [],
        "parts": [
            ("hybridHeader", "Hit"),
            ("explicitMod", "Deals 10 damage"),
            ("hybridHeader", "Blast"),
            ("explicitMod", "Knocks Back"),
            ("explicitMod", "Deals 30 damage"),
            ("explicitMod", "Ignites"),
        ],
    }
    assert list(differences(fields, reference)) == [
        ("other tab", "Blast", "Knocks Back", "hit"),
        ("explicitMod", "Blast", "Deals 30 damage", "Deals 20 damage"),
        ("explicitMod", "Blast", "Ignites", ""),
    ]


@pytest.mark.shared_native("tooltip.compare")
@pytest.mark.usefixtures("check_native_calls")
def test_ambiguous_names_are_not_scored() -> None:
    row: _Record = {
        "status": "checked",
        "fields": {"skill_id": "example"},
        "name": "Dash",
    }
    refs: dict[str, _Reference] = {"one": {"title": "Dash", "tags": [], "parts": []}}
    audit: _Audit = {"language": "English", "records": [row, row]}
    assert [s for _, s, _ in compare(audit, refs)] == ["ambiguous"] * 2
