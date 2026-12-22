from pathlib import Path
from typing import TYPE_CHECKING, Protocol, cast

import pytest
from mwparserfromhell import parse

from pypoe.wiki.gem_format import gem_field
from pypoe.wiki.poe2.gems.comparison import projection_fields
from pypoe.wiki.poe2.gems.infobox import compact_gem
from pypoe.wiki.poe2.item_infobox import format_item_infobox
from pypoe.wiki.poe2.publishing.article_review import editable_field, merge_gem, review_article
lazy from tests._native import Native

from ._access import get_attribute
from ._checks import expect_result

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

BASE_REVISION = 123
FALLING_THUNDER = "Metadata/Items/Gems/SkillGemFallingThunder"
FIXTURE = Path(__file__).parent / "fixtures" / "falling_thunder_legacy.wiki"


class _Parameter(Protocol):
    name: object
    value: object


class _ParsedTemplate(Protocol):
    params: Sequence[_Parameter]


class _Parsed(Protocol):
    def filter_templates(self, *, recursive: bool = ...) -> Sequence[_ParsedTemplate]: ...


def candidate(article: str) -> dict[str, str]:
    parsed = cast("_Parsed", cast("object", parse(article)))
    return {
        str(param.name).strip(): str(param.value).strip()
        for param in parsed.filter_templates(recursive=False)[0].params
    }


@pytest.mark.shared_native("article.review_article")
@pytest.mark.usefixtures("check_native_calls")
def test_falling_thunder_legacy_round_trip_and_selective_update() -> None:
    original = FIXTURE.read_text(encoding="utf-8") + "\n\nManually maintained prose.\n"
    generated: dict[str, object] = dict(candidate(original))
    unchanged = review_article(original, generated, FALLING_THUNDER)
    assert unchanged.proposed == original
    assert not unchanged.diff
    assert unchanged.changes == []

    expect_result(generated.pop("release_version"))
    generated["level1_cost_amounts"] = 0
    generated["stat_text"] = "{{C|skill|Melee}}<br>[[Damage conversion|Converts]] damage"
    result = review_article(original, generated, FALLING_THUNDER, ["stat_text"])
    expected = original.replace(
        candidate(original)["stat_text"], cast("str", generated["stat_text"])
    )
    assert result.proposed == expected
    assert {change["field"] for change in result.changes} == {
        "level1_cost_amounts",
        "release_version",
        "stat_text",
    }
    assert "-Manually maintained prose." not in result.diff


@pytest.mark.shared_native
def test_inspect_article_report_has_differences_but_no_edit_proposal(native: Native | None) -> None:
    from pypoe.cli.commands import gem_review

    original = FIXTURE.read_text(encoding="utf-8")
    generated = candidate(original) | {"stat_text": "Changed"}
    compare = cast(
        "Callable[..., dict[str, object]]", get_attribute(gem_review, "_article_comparison")
    )
    report = compare(original, "generated text", generated, FALLING_THUNDER, 123)
    assert set(report) == {
        "base_revision",
        "source_sha256",
        "generated_sha256",
        "field_differences",
    }
    assert report["base_revision"] == BASE_REVISION
    raw = report["field_differences"]
    assert isinstance(raw, list)
    differences = cast("list[object]", raw)
    assert any(
        isinstance(row, dict) and cast("dict[str, object]", row).get("field") == "stat_text"
        for row in differences
    )
    if native is not None:
        assert (
            native("article.compare", original, "generated text", generated, FALLING_THUNDER, 123)
            == report
        )


def _append_template(text: str) -> str:
    return text + "\n{{Item|metadata_id=other}}"


def _duplicate_stat_text(text: str) -> str:
    return text.replace("|stat_text", "|stat_text=manual\n|stat_text")


def _replace_identity(text: str) -> str:
    return text.replace(FALLING_THUNDER, "WrongId")


def _replace_skill(text: str) -> str:
    return text.replace("FallingThunderPlayer", "WrongSkill")


@pytest.mark.parametrize(
    ("alter", "error"),
    [
        (_append_template, "top-level"),
        (_duplicate_stat_text, "Ambiguous"),
        (_replace_identity, "identity"),
        (_replace_skill, "skill variants"),
    ],
)
@pytest.mark.shared_native("article.review_article")
@pytest.mark.usefixtures("check_native_calls")
def test_ambiguous_or_mismatched_articles_are_not_edited(
    alter: Callable[[str], str], error: str
) -> None:
    original = FIXTURE.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match=error):
        expect_result(review_article(alter(original), candidate(original), FALLING_THUNDER))


@pytest.mark.shared_native("article.review_article")
@pytest.mark.usefixtures("check_native_calls")
def test_target_fields_cannot_delete_editorial_data_or_swallow_unowned_fields() -> None:
    original = FIXTURE.read_text(encoding="utf-8")
    generated = candidate(original)
    with pytest.raises(ValueError, match="Not a selectable mechanical"):
        expect_result(review_article(original, generated, FALLING_THUNDER, ["release_version"]))
    with pytest.raises(ValueError, match="review removals manually"):
        expect_result(
            review_article(original, generated, FALLING_THUNDER, ["additional_skill_ids"])
        )
    generated["stat_text"] = "[[Meant to be a link]]|release_version = invalid"
    with pytest.raises(ValueError, match="changes Item template structure"):
        expect_result(review_article(original, generated, FALLING_THUNDER, ["stat_text"]))


@pytest.mark.shared_native("article.review_article")
@pytest.mark.usefixtures("check_native_calls")
def test_adds_only_selected_field_and_refuses_overwriting_comment() -> None:
    original = FIXTURE.read_text(encoding="utf-8")
    generated = candidate(original) | {"static_example": "0", "stat_text": "Changed"}
    result = review_article(original, generated, FALLING_THUNDER, ["static_example"])
    assert result.proposed == original.replace("\n}}", "\n|static_example= 0\n}}")
    commented = original.replace("Cone length", "<!-- why -->Cone length")
    with pytest.raises(ValueError, match="editor comment"):
        expect_result(review_article(commented, generated, FALLING_THUNDER, ["stat_text"]))


@pytest.mark.shared_native("article.review_article")
@pytest.mark.usefixtures("check_native_calls")
def test_legacy_proposal_cannot_write_into_a_compact_article() -> None:
    original = FIXTURE.read_text(encoding="utf-8")
    compact = original.replace("{{Item", "{{Item\n|gem_format = 1", 1)
    with pytest.raises(ValueError, match="regenerate with 'pypoe gem export'"):
        expect_result(review_article(compact, candidate(original), FALLING_THUNDER, ["stat_text"]))


def export_thunder() -> str:
    fields: dict[str, object] = dict(candidate(FIXTURE.read_text(encoding="utf-8")))
    fields["gem_effect_id"] = "ThunderVariant"
    fields["skill_section1_text"] = fields.pop("stat_text")
    fields["level20_cost_amounts"] = 0
    fields["release_version"] = "ignore"
    expect_result(fields.pop("skill_icon"))
    expect_result(fields.pop("quality_type1_weight"))
    return format_item_infobox(compact_gem(fields))


@pytest.mark.shared_native("article.merge_gem")
@pytest.mark.usefixtures("check_native_calls")
def test_migrate_real_legacy_infobox_preserving_editor_fields_and_prose() -> None:
    article = FIXTURE.read_text(encoding="utf-8").replace(
        "|skill_icon", "|custom = {{Hint|[[A|B]]}} <!-- keep -->\n|skill_icon"
    )
    prefix, suffix = "{{Other}}\n", "\n== History ==\n{{Todo|check sources}}\n"
    source = export_thunder()
    result = merge_gem(prefix + article + suffix, source)
    assert result.startswith(prefix + "{{Item")
    assert result.endswith(suffix)
    assert "|custom = {{Hint|[[A|B]]}} <!-- keep -->" in result
    assert "\n|gem_format = 1\n|gem_effect_id = ThunderVariant\n" in result
    assert "\n    |" not in result
    fields = candidate(result.removeprefix(prefix))
    assert fields["release_version"] == "0.1.0"
    assert fields["skill_icon"] == "Falling Thunder"
    assert fields["quality_type1_weight"] == "1"
    assert fields["gem_format"] == "1"
    assert fields["gem_level_count"] == "20"
    assert fields["gem_effect_id"] == "ThunderVariant"
    assert "stat_text" not in fields
    assert "skill_section1_text" in fields
    assert not any(key.startswith(("level", "static_")) for key in fields)
    assert projection_fields(fields)["gem_levels[20].cost_amounts"] == "0"
    assert merge_gem(result, source) == result


@pytest.mark.parametrize("version", [1, 2, 3])
@pytest.mark.shared_native("article.merge_gem")
@pytest.mark.usefixtures("check_native_calls")
def test_compact_update_removes_obsolete_effects_as_a_group(version: int) -> None:
    old = (
        "{{Item|gem_format="
        + str(version)
        + "|class_id=Active Skill Gem|base_item_id="
        + FALLING_THUNDER
        + "|skill_id=FallingThunderPlayer|skill_section2_text=Old|additional_skill_ids=Old}}"
    )
    result = candidate(merge_gem(old, export_thunder()))
    assert result["gem_format"] == "1"
    assert "skill_section2_text" not in result
    assert "additional_skill_ids" not in result
    assert "metadata_id" not in result
    assert result["base_item_id"] == FALLING_THUNDER


@pytest.mark.parametrize(
    ("field", "message"),
    [
        ("gem_effect_id=SharedButDifferent", "different skill variants"),
        ("quality_type2_stat1_id=manual", "alternate quality"),
        ("level1_editor_note=manual", "legacy field"),
        ("skill_section9_text=<!--hold-->", "editor comment"),
        ("gem_format=4", "Unsupported gem_format"),
    ],
)
@pytest.mark.shared_native("article.merge_gem")
@pytest.mark.usefixtures("check_native_calls")
def test_hold_unsafe_migrations(field: str, message: str) -> None:
    article = FIXTURE.read_text(encoding="utf-8").replace("{{Item", "{{Item|" + field)
    with pytest.raises(ValueError, match=message):
        expect_result(merge_gem(article, export_thunder()))


@pytest.mark.shared_native("article.merge_gem")
@pytest.mark.usefixtures("check_native_calls")
def test_migration_will_not_delete_an_entire_progression_on_missing_data() -> None:
    original = FIXTURE.read_text(encoding="utf-8")
    fields = {k: v for k, v in candidate(original).items() if not k.startswith("level")}
    fields["gem_effect_id"] = "ThunderVariant"
    with pytest.raises(ValueError, match="entire existing progression"):
        expect_result(merge_gem(original, format_item_infobox(compact_gem(fields))))


@pytest.mark.parametrize(
    ("key", "capabilities"),
    [
        ("quality_type2_stat1_id", (True, True, True, False)),
        ("quality_type1_stat_text", (True, True, True, True)),
        ("quality_type1_breakpoints", (True, True, True, False)),
        ("quality_type1_weight", (True, False, False, False)),
        ("gem_min_level", (True, True, True, False)),
        ("level1_stat1_id", (True, True, True, False)),
        ("level1_stat_text", (True, True, True, True)),
        ("level1_editor_note", (True, False, False, False)),
        ("gem_effect_id", (False, True, False, False)),
        ("gem_levels", (False, True, True, False)),
        ("skill_section1_text", (False, True, False, False)),
        ("custom", (False, False, False, False)),
    ],
)
@pytest.mark.shared_native
def test_gem_field_schema_defines_capabilities(
    native: Native | None, key: str, capabilities: tuple[bool, bool, bool, bool]
) -> None:
    field = gem_field(key)
    assert (field.editable, field.owned, field.progression, field.stat_text) == capabilities
    assert editable_field(key, gem=True) is capabilities[0]
    if native is not None:
        assert native("gem.field", key) == list(capabilities)


@pytest.mark.shared_native("article.editable_field", "article.merge_gem")
@pytest.mark.usefixtures("check_native_calls")
def test_gem_min_level_is_reviewable_and_owned_by_merge() -> None:
    assert editable_field("gem_min_level", gem=True)
    article = (
        "{{Item|gem_format=1|metadata_id=Metadata/Gem|class_id=Support Skill Gem"
        "|skill_id=SupportEssenceHarvestPlayer|gem_effect_id=Fixture|name=Essence Harvest"
        "|gem_min_level=2|skill_icon=Custom}}\nHistory."
    )
    generated = (
        "{{Item|gem_format=1|metadata_id=Metadata/Gem|class_id=Support Skill Gem"
        "|skill_id=SupportEssenceHarvestPlayer|gem_effect_id=Fixture|name=Essence Harvest"
        "|gem_min_level=5}}"
    )
    expected = article.replace("|gem_min_level=2", "|gem_min_level=5")
    assert merge_gem(article, generated) == expected
    assert merge_gem(expected, generated) == expected


@pytest.mark.shared_native("article.editable_field", "article.merge_gem")
@pytest.mark.usefixtures("check_native_calls")
def test_support_item_level_is_reviewable_and_updated() -> None:
    assert editable_field("support_item_level", gem=True)
    assert not editable_field("support_item_level", gem=False)
    article = (
        "{{Item|gem_format=1|metadata_id=Metadata/Gem|class_id=Support Skill Gem"
        "|skill_id=SupportEssenceHarvestPlayer|gem_effect_id=Fixture|name=Essence Harvest"
        "|support_item_level=45|skill_icon=Custom}}\nHistory."
    )
    generated = (
        "{{Item|gem_format=1|metadata_id=Metadata/Gem|class_id=Support Skill Gem"
        "|skill_id=SupportEssenceHarvestPlayer|gem_effect_id=Fixture|name=Essence Harvest"
        "|support_item_level=33}}"
    )
    expected = article.replace("|support_item_level=45", "|support_item_level=33")
    assert merge_gem(article, generated) == expected
    assert merge_gem(expected, generated) == expected


@pytest.mark.parametrize(
    "case",
    [
        ("Lightning Arrow", "Active", "LightningArrowPlayer", "projectile_speed", "47", "54"),
        (
            "Essence Harvest",
            "Support",
            "SupportEssenceHarvestPlayer",
            "support_item_level",
            "45",
            "33",
        ),
        (
            "Essence Harvest",
            "Support",
            "SupportEssenceHarvestPlayer",
            "reservation_multiplier",
            "130",
            "110",
        ),
    ],
)
@pytest.mark.shared_native("article.merge_gem")
@pytest.mark.usefixtures("check_native_calls")
def test_update_client_gem_properties_without_guessing_unmapped_values(
    case: tuple[str, str, str, str, str, str],
) -> None:
    name, cls, effect, field, old, new = case
    gem = f"{{{{Item|gem_format=1|metadata_id=Metadata/Gem|class_id={cls} Skill Gem|skill_id={effect}|gem_effect_id=Fixture|name={name}"
    before = gem + f"|{field}={old}|skill_icon=Custom" + "}}\nHistory."
    generated = gem + f"|{field}={new}" + "}}"
    expected = before.replace(f"{field}={old}", f"{field}={new}")
    assert merge_gem(before, generated) == expected
    assert merge_gem(expected, generated) == expected
    with pytest.raises(ValueError, match=field):
        expect_result(merge_gem(before, gem + "}}"))


@pytest.mark.parametrize(
    "layout",
    [
        "|gem_format=1|gem_levels=level;cost_amounts\n1;0",
        "|gem_format=3|gem_level_count=1|gem_levels=level;field;value\n1;cost_amounts;0",
    ],
)
@pytest.mark.shared_native("article.merge_gem")
@pytest.mark.usefixtures("check_native_calls")
def test_migrate_wide_or_flat_gem_to_current_layout(layout: str) -> None:
    old = f"{{{{Item|metadata_id={FALLING_THUNDER}|class_id=Active Skill Gem|skill_id=FallingThunderPlayer{layout}}}}}"
    source = export_thunder()
    result = merge_gem(old, source)
    fields = candidate(result)
    assert fields["gem_format"] == "1"
    assert projection_fields(fields)["gem_levels[20].cost_amounts"] == "0"
    assert merge_gem(result, source) == result
