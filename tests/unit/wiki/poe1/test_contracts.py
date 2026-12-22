"""PoE 1 template identities, field groups and protected editor content."""

from dataclasses import replace
from typing import TYPE_CHECKING

import pytest

lazy from tests._native import Native

if TYPE_CHECKING:
    from pathlib import Path

from pypoe.export.draft import Draft, ItemKey
from pypoe.wiki.api import Snapshot
from pypoe.wiki.poe2.article import ArticleTemplate
from pypoe.wiki.release.contracts import family_for, merge
from pypoe.wiki.release.state import Baseline
from pypoe.wiki.sites import POE1, POE2

_SKILL_NAMESPACE = 10000


def page(title: str, text: str) -> Snapshot:
    return Snapshot(title, 8, 12, text, "now", POE1.normalize(title)[1])


@pytest.mark.parametrize(
    ("topic", "title", "template", "key", "changed"),
    [
        ("skills", "Skill:Stun", "Skill", "skill_id", "cast_time"),
        ("mods", "Modifier:Stun", "Mod", "id", "required_level"),
        ("passives", "Passive Skill:Stun", "Passive skill", "id", "skill_points"),
        ("areas", "Area:Stun", "Area", "id", "area_level"),
        ("monsters", "Monster:Stun", "Monster", "metadata_id", "attack_speed"),
        ("incursion", "Stun", "Incursion room", "id", "tier"),
        ("masteries", "Mastery:Stun", "Mastery", "id", "effect1_id"),
    ],
)
@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_article_rule_checks_id_and_preserves_surrounding_text(
    topic: str, title: str, template: str, key: str, changed: str
) -> None:
    start = "{{" + template + "|" + key + "=Stun|" + changed
    source = Draft(topic, title, start + "=2|name=New}}", internal_name="Stun", game=1)
    original = "Before\n" + start + "=1|name=Manual|release_version=3.0|editor=Kept}}\nAfter"
    target = page(title, original)
    assert merge(source, target) == original.replace(changed + "=1", changed + "=2")
    assert merge(source, replace(target, text="", page_id=0, revision=0)) == source.text
    for invalid in (
        original.replace("=Stun", "=Other"),
        original.replace("=1", "=1<!--explanation-->"),
        original.replace("release_version", "removal_version"),
        "{{Historical content}}" + original,
        "{{bots|deny=all}}" + original,
    ):
        with pytest.raises(ValueError, match=r"game ID|editor comment|historical|bot restrictions"):
            pytest.fail(str(merge(source, replace(target, text=invalid))))
    with pytest.raises(ValueError, match="namespace"):
        pytest.fail(str(merge(source, replace(target, namespace=828))))
    with pytest.raises(ValueError, match="game ID"):
        pytest.fail(str(merge(replace(source, internal_name="Other"), target)))


@pytest.mark.shared_native
def test_poe1_only_rules_are_unavailable_on_the_sequel(native: Native | None) -> None:
    assert POE1.normalize("Mastery:Stun")[1] == POE2.normalize("Buff:Stun")[1] == _SKILL_NAMESPACE
    for topic in ("masteries", "skills", "monsters", "maps", "incursion", "atlas-nodes"):
        with pytest.raises(ValueError, match="Unknown PoE 2"):
            pytest.fail(str(family_for(2, topic)))
    for topic in ("ascendancies", "uniques"):
        with pytest.raises(ValueError, match="Unknown PoE 1"):
            pytest.fail(str(family_for(1, topic)))
    if native is not None:
        for game, title, topics in (
            (1, "Mastery:Stun", ["ascendancies", "uniques"]),
            (
                2,
                "Buff:Stun",
                ["masteries", "skills", "monsters", "maps", "incursion", "atlas-nodes"],
            ),
        ):
            assert native("site.normalize", game, title) == [title, _SKILL_NAMESPACE]
            for topic in topics:
                assert f"Unknown PoE {game}" in native.reject("article.family", game, topic)


@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_gem_update_checks_base_variant_vaal_and_ruthless_links(tmp_path: Path) -> None:
    text = (
        "{{Item|class_id=Active Skill Gem|base_item_id=Metadata/Fire|skill_id=Split"
        "|ruthless_skill_id=SplitHard|level1_level_requirement=8|level1_experience=60}}"
    )
    gem = Draft("gems", "Fire of Splitting", text, ItemKey("Metadata/Fire", "Split"), game=1)
    target = page("Renamed", text.replace("=8", "=4").replace("=60", "=30|level1_note=editor"))
    result = merge(gem, target, fields=("level1_experience",))
    assert result == text.replace("=60", "=60|level1_note=editor")
    for invalid in (
        text.replace("=Split|", "=Base|"),
        text.replace("base_item_id", "metadata_id"),
        text.replace("SplitHard", "BaseHard"),
        text.replace("|skill_id", "|is_vaal_skill_gem=true|skill_id"),
        text.replace("Metadata/Fire", "Metadata/VaalFire"),
    ):
        with pytest.raises(ValueError, match=r"identity|variant"):
            pytest.fail(str(merge(gem, replace(target, text=invalid))))
    with pytest.raises(ValueError, match="managed"):
        pytest.fail(str(merge(gem, target, fields=("class_id",))))
    history = Baseline(tmp_path, "3.30.0.9.2", publish=True, site=POE1)
    history.confirm(gem, target)
    history.commit()
    history.close()
    history = Baseline(tmp_path, "3.30.0.9.3", publish=False, site=POE1)
    assert history.conflict(
        gem, replace(target, revision=13, text=target.text.replace("=4", "=6")), result
    )
    history.close()
    other = Baseline(tmp_path, "3.30.0.9.2", publish=False, site=POE2)
    assert not other.records
    other.close()


@pytest.mark.parametrize(
    ("kind", "title"), [("Map", "Map:Beach Map (Original)"), ("MapKey", "Beach Map")]
)
@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_map_series_and_destination_are_part_of_the_match(kind: str, title: str) -> None:
    text = (
        "{{Item|metadata_id=Metadata/Beach|class_id=" + kind + "|map_tier=1|map_series=Original}}"
    )
    source = Draft("maps", title, text, internal_name="Metadata/Beach#Map", game=1)
    target = page(title, text.replace("tier=1", "tier=2"))
    assert merge(source, target) == text
    with pytest.raises(ValueError, match="series"):
        pytest.fail(str(merge(source, page(title, text.replace("Original", "Archive")))))
    other = "Map:Beach Map" if kind == "MapKey" else "Beach Map"
    with pytest.raises(ValueError, match="namespace"):
        pytest.fail(str(merge(source, page(other, text))))


@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_matching_item_can_clear_a_proven_zero_but_keeps_manual_fields() -> None:
    base = "{{Item|metadata_id=Metadata/Shield|class_id=Shield|"
    old = base + "required_strength=10|armour_min=3|armour_max=9|block=4|description=Handwritten}}"
    new = base + "armour_min=5|armour_max=11|block=0|description=Client}}"
    item = Draft("items", "Shield", new, ItemKey("Metadata/Shield"), game=1)
    target = page("Shield", old)
    with pytest.raises(ValueError, match="required_strength"):
        pytest.fail(str(merge(item, target)))
    item = replace(item, cleared=frozenset({"required_strength"}))
    assert merge(item, target) == new.replace("Client", "Handwritten")
    assert merge(item, target, fields=("armour_max",)) == old.replace("=3", "=5").replace(
        "=9", "=11"
    )


@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_ruthless_stats_are_replaced_together_and_alternate_passives_cannot_swap() -> None:
    prefix = "{{Passive skill|id=Flag|alternate_tree=Timeless|ruthless_stat_text=Example|"
    old = (
        prefix
        + "ruthless_stat1_id=Old|ruthless_stat1_value=4|ruthless_stat2_id=Gone|ruthless_stat2_value=2}}"
    )
    new = prefix + "ruthless_stat1_id=New|ruthless_stat1_value=0}}"
    source = Draft("passives", "Passive Skill:Flag", new, internal_name="Flag", game=1)
    target = page(source.title, old)
    assert merge(source, target) == new
    with pytest.raises(ValueError, match="Alternate"):
        pytest.fail(str(merge(source, page(source.title, old.replace("Timeless", "Different")))))
    with pytest.raises(ValueError, match="Incomplete"):
        pytest.fail(
            str(merge(replace(source, text=new.replace("|ruthless_stat1_value=0", "")), target))
        )


@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_granted_skills_and_weight_pairs_follow_the_modifier_mode() -> None:
    start = "{{Mod|id=Grant|game_mode=Ruthless|"
    source = Draft(
        "mods",
        "Modifier:Grant",
        start + "granted_skill=Fire|granted_effect1_id=Fire|granted_effect1_level=0}}",
        internal_name="Grant",
        game=1,
    )
    target = page(
        source.title,
        start
        + "granted_skill=Ice|granted_effect1_id=Ice|granted_effect1_level=8|spawn_weight1_tag=One|spawn_weight1_value=0}}",
    )
    assert (
        ArticleTemplate.read(merge(source, target), "Mod").fields
        == ArticleTemplate.read(source.text, "Mod").fields
    )
    with pytest.raises(ValueError, match="mode"):
        pytest.fail(
            str(merge(source, replace(target, text=target.text.replace("Ruthless", "Normal"))))
        )
    with pytest.raises(ValueError, match="Incomplete"):
        pytest.fail(
            str(merge(replace(source, text=source.text.replace("level=0", "other=0")), target))
        )


@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_ward_uses_both_bounds_and_can_reapply_a_suppressed_minimum() -> None:
    prefix = "{{Item|metadata_id=Metadata/Helm|class_id=Helmet|"
    old = prefix + "ward_min=2|ward_max=9}}"
    new = prefix + "ward_max=11}}"
    draft = Draft("items", "Helm", new, game=1, cleared=frozenset({"ward_min"}))
    for base in (old, new):
        assert merge(draft, page("Helm", base), fields=("ward_max",)) == new
        # A cleared zero absent from the draft can still be selected explicitly.
        assert merge(draft, page("Helm", base), fields=("ward_min",)) == new
    with pytest.raises(ValueError, match="ward_min"):
        pytest.fail(str(merge(replace(draft, cleared=frozenset()), page("Helm", old))))
    with pytest.raises(ValueError, match="ward range"):
        pytest.fail(str(merge(draft, page("Helm", old.replace("=2", "=20")))))


@pytest.mark.parametrize("field", ["tattoo_tribe", "tincture_cooldown", "buff_value1"])
@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_handwritten_numbers_in_special_item_components_are_protected(field: str) -> None:
    prefix = "{{Item|metadata_id=Metadata/Item|class_id=Currency|" + field + "="
    value = "-35" if field == "buff_value1" else "1"
    draft = Draft("items", "Item", prefix + value + "}}", game=1)
    assert merge(draft, page("Item", prefix + "12}}")) == draft.text
    with pytest.raises(ValueError, match=field):
        pytest.fail(str(merge(draft, page("Item", prefix + "{{Q|12}}}}"))))
