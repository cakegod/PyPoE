from pathlib import Path

import pytest
from mwparserfromhell import parse

from PyPoE.wiki.poe2.gem_review import review_article

FALLING_THUNDER = "Metadata/Items/Gems/SkillGemFallingThunder"
FIXTURE = Path(__file__).parent / "fixtures" / "falling_thunder_legacy.wiki"


def candidate(article):
    return {
        str(param.name).strip(): str(param.value).strip()
        for param in parse(article).filter_templates(recursive=False)[0].params
    }


def test_falling_thunder_legacy_round_trip_and_selective_update():
    original = FIXTURE.read_text(encoding="utf-8") + "\n\nManually maintained prose.\n"
    generated = candidate(original)
    unchanged = review_article(original, generated, FALLING_THUNDER)
    assert unchanged.proposed == original
    assert unchanged.diff == ""
    assert unchanged.changes == []

    generated.pop("release_version")
    generated["level1_cost_amounts"] = 0
    generated["stat_text"] = "{{C|skill|Melee}}<br>[[Damage conversion|Converts]] damage"
    result = review_article(original, generated, FALLING_THUNDER, ["stat_text"])
    expected = original.replace(candidate(original)["stat_text"], generated["stat_text"])
    assert result.proposed == expected
    assert {change["field"] for change in result.changes} == {
        "level1_cost_amounts",
        "release_version",
        "stat_text",
    }
    assert "-Manually maintained prose." not in result.diff


@pytest.mark.parametrize(
    ("alter", "error"),
    [
        (lambda s: s + "\n{{Item|metadata_id=other}}", "top-level"),
        (lambda s: s.replace("|stat_text", "|stat_text=manual\n|stat_text"), "Ambiguous"),
        (lambda s: s.replace(FALLING_THUNDER, "WrongId"), "identity"),
        (lambda s: s.replace("FallingThunderPlayer", "WrongSkill"), "skill variants"),
    ],
)
def test_ambiguous_or_mismatched_articles_are_not_edited(alter, error):
    original = FIXTURE.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match=error):
        review_article(alter(original), candidate(original), FALLING_THUNDER)


def test_target_fields_cannot_delete_editorial_data_or_swallow_unowned_fields():
    original = FIXTURE.read_text(encoding="utf-8")
    generated = candidate(original)
    with pytest.raises(ValueError, match="Not a selectable mechanical"):
        review_article(original, generated, FALLING_THUNDER, ["release_version"])
    with pytest.raises(ValueError, match="review removals manually"):
        review_article(original, generated, FALLING_THUNDER, ["additional_skill_ids"])
    generated["stat_text"] = "[[Meant to be a link]]|release_version = invalid"
    with pytest.raises(ValueError, match="changes Item template structure"):
        review_article(original, generated, FALLING_THUNDER, ["stat_text"])


def test_adds_only_selected_field_and_refuses_overwriting_comment():
    original = FIXTURE.read_text(encoding="utf-8")
    generated = candidate(original) | {"static_example": "0", "stat_text": "Changed"}
    result = review_article(original, generated, FALLING_THUNDER, ["static_example"])
    assert result.proposed == original.replace("\n}}", "\n|static_example= 0\n}}")
    commented = original.replace("Cone length", "<!-- why -->Cone length")
    with pytest.raises(ValueError, match="editor comment"):
        review_article(commented, generated, FALLING_THUNDER, ["stat_text"])


def test_legacy_proposal_cannot_write_into_a_compact_article():
    original = FIXTURE.read_text(encoding="utf-8")
    compact = original.replace("{{Item", "{{Item\n|gem_format = 1", 1)
    with pytest.raises(ValueError, match="regenerate with 'pypoe export gem'"):
        review_article(compact, candidate(original), FALLING_THUNDER, ["stat_text"])
