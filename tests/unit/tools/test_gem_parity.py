"""Offline tooltip review must not erase differences in mechanics or ownership."""

from tools.gem_parity import compare, differences, normalize


def test_normalize_preserves_sign_and_numeric_changes():
    assert normalize("Cooldown Time: 4.00 s (2 Times)") == normalize("Cooldown Time: 4s (2 uses)")
    assert normalize("-(0-10)%") == normalize("(-10-0)%") != normalize("(0-10)%")
    assert normalize("0.15 s") != normalize("1.5 s")


def test_tab_match_distinguishes_changed_missing_and_misplaced():
    fields = {
        "skill_section1_name": "Hit",
        "skill_section1_text": "Deals 10 damage\nKnocks Back",
        "skill_section2_name": "Blast",
        "skill_section2_text": "Deals 20 damage",
    }
    reference = {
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


def test_ambiguous_names_are_not_scored():
    row = {"status": "checked", "fields": {"skill_id": "example"}, "name": "Dash"}
    refs = {"one": {"title": "Dash", "tags": [], "parts": []}}
    assert [s for _, s, _ in compare({"language": "English", "records": [row, row]}, refs)] == [
        "ambiguous"
    ] * 2
