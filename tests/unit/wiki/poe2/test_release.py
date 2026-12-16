from dataclasses import replace

import pytest

from PyPoE.cli.release_inventory import build_inventory
from PyPoE.game.formats.identity import Language
from PyPoE.game.source.builds import DEFAULT_BUILD
from PyPoE.wiki.poe2.parser import DataContext
from PyPoE.wiki.poe2.publishing.release.contracts import ItemIndex, ItemKey, Projection
from PyPoE.wiki.poe2.publishing.update_api import Snapshot


@pytest.mark.parametrize(
    ("topic", "namespace", "template", "identity", "old", "new", "manual"),
    [
        (
            "items",
            0,
            "Item",
            "metadata_id=Metadata/Items/Bow|class_id=Bow|physical_damage_min=1",
            "physical_damage_max=3",
            "physical_damage_max=17",
            "inventory_icon=Custom",
        ),
        (
            "mods",
            10004,
            "Mod",
            "id=Mod",
            "stat1_id=old|stat2_id=removed|stat2_min=50|spawn_weight1_tag=x|spawn_weight1_value=3",
            "stat1_id=new",
            "tier_text=Editor",
        ),
        (
            "passives",
            10002,
            "Passive skill",
            "id=Node",
            "stat1_id=old|tree1_id=old|tree1_connections=A,B|is_keystone=True",
            "stat1_id=new",
            "is_in_game=True",
        ),
        (
            "areas",
            10012,
            "Area",
            "id=T1",
            "area_level=3|has_waypoint=True",
            "area_level=0",
            "screenshot=Old",
        ),
        (
            "ascendancies",
            0,
            "Ascendancy class",
            "name=Deadeye",
            "flavour_text=old",
            "flavour_text=new",
            "custom=Other",
        ),
    ],
)
def test_owned_groups_reconcile_optional_rows_and_retain_manual_text(
    topic, namespace, template, identity, old, new, manual
):
    prefix = "Lead\n{{" + template + "|" + identity + "|"
    suffix = "|" + manual + "|release_version=Early|custom2={{Link|a|b}}}}\n{{Todo|review}}\n"
    base = Snapshot("Page", 5, 6, prefix + old + suffix, "now", namespace)
    source = "{{" + template + "|" + identity + "|" + new + "}}"
    page = Projection(topic, base.title, source)
    result = page.merge(base)
    assert result == prefix + new + suffix
    assert page.merge(replace(base, text=result)) == result
    assert page.merge(replace(base, text="", page_id=0, revision=0)) == source
    with pytest.raises(ValueError, match="namespace"):
        page.merge(replace(base, namespace=123))
    with pytest.raises(ValueError, match="bot restrictions"):
        page.merge(replace(base, text="{{Nobots}}" + base.text))


def test_legacy_ascendancy_id_changes_only_for_the_matching_class():
    base = Snapshot("Deadeye", 3, 5, "{{Ascendancy class|name=Ranger1}}", "time")
    source = Projection(
        "ascendancies", "Deadeye", "{{Ascendancy class|name=Deadeye}}", internal_name="Ranger1"
    )
    assert source.merge(base) == source.text
    with pytest.raises(ValueError, match="identity"):
        replace(source, internal_name="Ranger2").merge(base)
    with pytest.raises(ValueError, match="identity"):
        source.merge(replace(base, text="{{Ascendancy class|name=Deadeye|id=Ranger2}}"))
    with pytest.raises(ValueError, match="identity"):
        replace(source, text="{{Ascendancy class|name=Titan}}").merge(base)


def test_discovery_uses_game_ids_and_refuses_alias_collisions():
    source = Projection("gems", "Old", "", ItemKey("Metadata/Gem", "Effect", "A"))
    current = Snapshot(
        "Renamed", 10, 123, "{{Item|metadata_id=Metadata/Gem|skill_id=Effect}}", "now"
    )
    other = Snapshot("Old", 0, 0, "", "now")
    index = ItemIndex()
    index.add(current)
    [match] = index.resolve([source], {source.title: other})
    assert match.page == current
    second = replace(source, title="Another", key=ItemKey("Metadata/Gem", "Effect", "B"))
    matches = list(index.resolve([source, second], {}))
    assert all(m.reason == "Ambiguous wiki identity" for m in matches)
    aliases = [Projection("areas", name, "") for name in ("X", "Y")]
    assert all(m.reason for m in index.resolve(aliases, {"X": current, "Y": current}))


@pytest.mark.parametrize("modern", [True, False])
@pytest.mark.parametrize("reverse", [True, False])
def test_unique_id_match_wins_over_same_title_with_different_metadata(modern, reverse):
    a = Projection("gems", "Herald", "", ItemKey("Metadata/Gem", "Effect", "A"))
    b = replace(a, key=ItemKey("Metadata/Granted", "GrantedEffect", "B"))
    variant = "|gem_effect_id=A" if modern else ""
    page = Snapshot(
        "Herald", 11, 42, "{{Item|metadata_id=Metadata/Gem|skill_id=Effect" + variant + "}}", "now"
    )
    index = ItemIndex()
    index.add(page)
    matches = {
        m.projection.key: m for m in index.resolve([b, a] if reverse else [a, b], {"Herald": page})
    }
    assert matches[a.key].page == page and not matches[a.key].reason
    assert "matches this article by ID" in matches[b.key].reason
    missing = replace(page, page_id=0, revision=0, text="")
    assert all(m.reason for m in ItemIndex().resolve([a, b], {"Herald": missing}))


def test_current_variant_id_disambiguates_shared_effects():
    a = Projection("gems", "A", "", ItemKey("Metadata/Gem", "Effect", "A"))
    b = replace(a, title="B", key=ItemKey("Metadata/Gem", "Effect", "B"))
    index = ItemIndex()
    for i, variant in enumerate(("B", "A"), 1):
        index.add(
            Snapshot(
                "Renamed " + variant,
                i,
                123,
                "{{Item|metadata_id=Metadata/Gem|skill_id=Effect|gem_effect_id=" + variant + "}}",
                "now",
            )
        )
    assert [m.page.title for m in index.resolve([a, b], {}) if m.page] == ["Renamed A", "Renamed B"]


def test_bundled_unique_inventory_is_comparison_only(tmp_path):
    inventory = build_inventory(
        DataContext(str(tmp_path), Language("English"), DEFAULT_BUILD), {"uniques"}, tmp_path, ""
    )
    assert inventory.failures == []
    assert inventory.sources["uniques"]["reference_only"]
    page = next(p for p in inventory.pages["uniques"] if p.title == "Widowhail")
    with pytest.raises(ValueError, match="no verified client build"):
        page.merge(Snapshot(page.title, 12, 45, page.text, "now"))


@pytest.mark.parametrize(
    "properties",
    [
        "class_id=Bow",
        "metadata_id=Metadata/Bow",
        "metadata_id=Metadata/Other|class_id=Bow",
        "metadata_id=Metadata/Bow|class_id=Active Skill Gem",
        "metadata_id=Metadata/Bow|class_id=Bow|rarity_id=unique",
    ],
)
def test_item_creation_requires_the_declared_game_identity_and_class(properties):
    page = Projection("items", "Bow", "{{Item|" + properties + "}}", ItemKey("Metadata/Bow"))
    with pytest.raises(ValueError, match="identity"):
        page.merge(Snapshot("Bow", 0, 0, "", "now"))


def test_local_variant_names_never_become_wiki_titles():
    page = Projection(
        "items",
        "Ring (local)",
        "{{Item|metadata_id=Metadata/Ring|class_id=Ring}}",
        ItemKey("Metadata/Ring"),
        match_only=True,
    )
    missing = Snapshot(page.title, 0, 0, "", "now")
    with pytest.raises(ValueError, match="local draft"):
        page.merge(missing)
    index = ItemIndex()
    [unmatched] = index.resolve([page], {page.title: missing})
    assert unmatched.page is None and "metadata ID" in unmatched.reason
    found = Snapshot("A different title", 4, 33, page.text, "now")
    index.add(found)
    [match] = index.resolve([page], {})
    assert match.page == found and not match.reason


def test_mod_without_text_or_identity_cannot_erase_an_editor_description():
    base = Snapshot("Modifier:X", 7, 9, "{{Mod|id=X|stat_text=Manual}}", "now", 10004)
    source = Projection("mods", base.title, "{{Mod|id=X|stat_text=}}", internal_name="X")
    with pytest.raises(ValueError, match="No replacement"):
        source.merge(base)
    missing = replace(base, page_id=0, revision=0, text="")
    for generated in ("{{Mod|stat_text=Text}}", "{{Mod|id=Y}}"):
        with pytest.raises(ValueError, match="game ID"):
            replace(source, text=generated).merge(missing)


def test_base_item_update_keeps_editor_tooltips_and_fills_missing_fields():
    prefix = (
        "{{Item|metadata_id=Metadata/Items/Currency/DistilledEmotion1|class_id=StackableCurrency"
    )
    manual = "|description=Craft<br>Ruby: {{c|mod|Armour}}|help_text=[[Delirium]]|flavour_text="
    generated = "|description=Craft|help_text=Use|flavour_text=Quote"
    source = Projection("items", "Ire", prefix + "|stack_size=10" + generated + "}}")
    base = Snapshot("Ire", 5, 6, prefix + "|stack_size=1" + manual + "}}\nHistory", "now")
    expected = base.text.replace("stack_size=1", "stack_size=10")
    assert source.merge(base) == expected
    assert source.merge(replace(base, text=expected)) == expected
    bare = replace(base, text=prefix + "|stack_size=1}}")
    assert source.merge(bare) == source.text


def test_liquid_emotion_merge_only_extends_an_exact_intro():
    prefix = (
        "{{Item|metadata_id=Metadata/Items/Currency/DistilledEmotion1|class_id=StackableCurrency"
        "|tags=mushrune, currency|description="
    )
    intro = "Augment a [[Jewel]]<br>with a modifier"
    text = prefix + intro + "<br><br>Ruby: (12-18)% increased [[Armour]]}}"
    source = Projection("items", "Ire", text)
    base = Snapshot("Ire", 5, 6, prefix + intro + "}}\nHistory", "now")
    expected = text + "\nHistory"
    assert source.merge(base) == expected
    for existing in (
        expected,
        base.text.replace(intro, ""),
        base.text.replace(intro, "Manual"),
        base.text.replace(intro, intro + "<br><br>Ruby: custom"),
    ):
        assert source.merge(replace(base, text=existing)) == existing
    other = replace(source, text=text.replace("mushrune, ", ""))
    assert other.merge(
        replace(base, text=base.text.replace("mushrune, ", ""))
    ) == base.text.replace("mushrune, ", "")


@pytest.mark.parametrize(
    ("old", "refresh"),
    [
        ("(10—20)% increased Armour", True),
        ("(12—18)% increased Armour", False),
        ("(10—20)% increased Armour (legacy)", False),
        ("(10—20)% increased [[Armour]]", False),
        ("(10—20)% increased Attack Speed", False),
        ("#% increased Armour", False),
    ],
)
def test_liquid_emotion_refresh_without_history_requires_identical_roll_context(old, refresh):
    prefix = (
        "{{Item|metadata_id=Metadata/Items/Currency/DistilledEmotion1|class_id=StackableCurrency"
        "|tags=mushrune|description=Intro<br><br>Ruby: "
    )
    source = Projection("items", "Ire", prefix + "(12-18)% increased Armour}}")
    base = Snapshot("Ire", 5, 6, prefix + old + "}}\nHistory", "now")
    assert source.merge(base) == (source.text + "\nHistory" if refresh else base.text)


def test_passive_without_stats_cannot_erase_an_editor_description():
    base = Snapshot(
        "Passive Skill:X", 7, 9, "{{Passive skill|id=X|stat_text=Manual}}", "now", 10002
    )
    source = Projection("passives", base.title, "{{Passive skill|id=X|is_icon_only=True}}")
    with pytest.raises(ValueError, match="No replacement"):
        source.merge(base)


def _item(fields):
    return "{{Item|metadata_id=Metadata/Items/Fixture|class_id=Bow|" + fields + "}}"


def test_release_guard_covers_numeric_fields_without_touching_editor_values():
    from PyPoE.wiki.poe2.numeric import ITEM_NUMBERS, ITEM_RANGES

    # Exercise replacements and missing evidence for every supported column.
    for field in sorted(ITEM_NUMBERS):
        stem = field.rsplit("_", 1)[0]
        partner = ""
        if stem in ITEM_RANGES:
            partner = f"|{stem}_{'max' if field.endswith('_min') else 'min'}=12"
        source = Projection("items", "Test", _item(f"{field}=12{partner}"))
        for old in ("{{Q|12}}", "12-13", "1 + 3", "12%", "2e4", "NaN"):
            page = Snapshot("Test", 1, 2, _item(f"{field}={old}{partner}"), "now")
            with pytest.raises(ValueError, match=field):
                source.merge(page)
        ordinary = Snapshot("Test", 1, 2, _item(f"{field}=12.00{partner}"), "now")
        assert source.merge(ordinary) == source.text
        with pytest.raises(ValueError, match=field):
            replace(source, text=_item("tags=unchanged" + partner)).merge(ordinary)


@pytest.mark.parametrize(
    "after",
    [
        "physical_damage_min=8|physical_damage_max=7",
        "physical_damage_min=3",
        "physical_damage_max=4",
        "armour_min=3|armour_max=4",
        "energy_shield_min=-1|energy_shield_max=-1",
    ],
)
def test_invalid_item_ranges_are_not_proposed_even_on_creation(after):
    source = Projection("items", "Test", _item(after))
    with pytest.raises(ValueError, match=r"range|negative"):
        source.merge(Snapshot("Test", 0, 0, "", "now"))


def test_explicit_omitted_zeros_do_not_erase_authored_ranges_or_other_fields(tmp_path):
    from PyPoE.wiki.poe2.publishing.release.state import Baseline

    old = Snapshot("Test", 1, 2, _item("armour_min=5|armour_max=5|attack_speed=1.2"), "now")
    new = Projection(
        "items",
        "Test",
        _item("attack_speed=1.200"),
        ItemKey("Metadata/Items/Fixture"),
        cleared=frozenset({"armour_min", "armour_max"}),
    )
    assert new.merge(old) == new.text
    with pytest.raises(ValueError, match="armour"):
        new.merge(replace(old, text=old.text.replace("armour_max=5", "armour_max=15")))
    with pytest.raises(ValueError, match="evidence"):
        replace(new, cleared=frozenset()).merge(old)
    with pytest.raises(ValueError, match="evidence"):
        replace(new, cleared=frozenset({"tags"})).merge(old)

    # A previous matching page may not stand in for changed source evidence.
    baseline = Baseline(tmp_path, "1.0", True)
    baseline.confirm(new, replace(old, text=new.text))
    baseline.commit()
    baseline.close()
    baseline = Baseline(tmp_path, "1.1", False)
    try:
        record = baseline.records[new.identity]
        assert record.current(new, old)
        assert not record.current(replace(new, cleared=frozenset()), old)
    finally:
        baseline.close()


@pytest.mark.parametrize(
    "bad",
    [
        "random_stats_min=1",
        "random_stats_max=1",
        "random_stats_min=3|random_stats_max=2",
        "random_stats_min=-1|random_stats_max=2",
        "random_stats_min=1.5|random_stats_max=2",
        "random_stats_min={{manual}}|random_stats_max=2",
    ],
)
def test_alternate_stat_ranges_are_replaced_as_one_pair_or_held(bad):
    def template(pair):
        return "{{Passive skill|id=Node|" + pair + "}}"

    current = template("random_stats_min=2|random_stats_max=3")
    new = template("random_stats_min=0|random_stats_max=1")
    source = Projection("passives", "Node", new)
    base = Snapshot("Node", 2, 3, current + "\nManual prose", "now", 10002)
    assert source.merge(base) == new + "\nManual prose"
    with pytest.raises(ValueError, match="random_stats"):
        source.merge(replace(base, text=template(bad)))
    incomplete = replace(source, text=template(bad))
    with pytest.raises(ValueError, match="random_stats"):
        incomplete.merge(base)
    with pytest.raises(ValueError, match="random_stats"):
        incomplete.merge(replace(base, page_id=0, text=""))
    with pytest.raises(ValueError, match="random_stats"):
        replace(source, text="{{Passive skill|id=Node}}").merge(base)


@pytest.mark.parametrize("key", ["area_level", "tags", "loading_screen"])
def test_missing_area_fields_do_not_count_as_current_or_authorize_a_clear(key):
    old = "{{Area|id=T1|" + key + "=1}}"
    base = Snapshot("Gates", 1, 23, old + "\nLocal prose", "now", 10012)
    source = Projection("areas", "Gates", old.replace("=1}", "=2}"))
    assert source.merge(base) == source.text + "\nLocal prose"
    for empty in ("", "|" + key + "="):
        with pytest.raises(ValueError, match=key):
            replace(source, text="{{Area|id=T1" + empty + "}}").merge(base)
