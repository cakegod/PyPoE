from dataclasses import replace
from typing import TYPE_CHECKING, cast
lazy from pathlib import Path

import pytest

from pypoe.export.context import DataContext
from pypoe.export.draft import Draft, ItemHelp, ItemKey
from pypoe.game.formats.identity import Language
from pypoe.game.source.builds import DEFAULT_BUILD
from pypoe.wiki.api import Snapshot
from pypoe.wiki.inventory import build_inventory
from pypoe.wiki.poe2.article import ArticleTemplate
from pypoe.wiki.release.contracts import ItemIndex, merge
from pypoe.wiki.release.history import check_retired_item, removal_note
from pypoe.wiki.release.tooltips import TooltipReview
lazy from tests._native import Native

from ._checks import expect_result

if TYPE_CHECKING:
    from collections.abc import Callable


@pytest.mark.parametrize(
    "case",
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
@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_owned_groups_reconcile_optional_rows_and_retain_manual_text(
    case: tuple[str, int, str, str, str, str, str],
) -> None:
    topic, namespace, template, identity, old, new, manual = case
    prefix = "Lead\n{{" + template + "|" + identity + "|"
    suffix = "|" + manual + "|release_version=Early|custom2={{Link|a|b}}}}\n{{Todo|review}}\n"
    base = Snapshot("Page", 5, 6, prefix + old + suffix, "now", namespace)
    source = "{{" + template + "|" + identity + "|" + new + "}}"
    page = Draft(topic, base.title, source)
    result = merge(page, base)
    assert result == prefix + new + suffix
    assert merge(page, replace(base, text=result)) == result
    assert merge(page, replace(base, text="", page_id=0, revision=0)) == source
    with pytest.raises(ValueError, match="namespace"):
        expect_result(merge(page, replace(base, namespace=123)))
    with pytest.raises(ValueError, match="bot restrictions"):
        expect_result(merge(page, replace(base, text="{{Nobots}}" + base.text)))


@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_mod_stat_order_preserves_wiki_text_but_not_changed_values() -> None:
    text = "{{Mod|id=Strong|stat_text=+5 Armour<br>6% increased Armour|stat1_min=5}}"
    base = Snapshot("Modifier:Strong", 5, 6, text, "now", 10004)
    reordered = text.replace("+5 Armour<br>6% increased Armour", "6% increased Armour<br>+5 Armour")
    draft = Draft("mods", base.title, reordered)
    assert merge(draft, base) == text
    assert merge(replace(draft, text=reordered.replace("min=5", "min=6")), base) == text.replace(
        "min=5", "min=6"
    )
    for changed in (reordered.replace("+5", "+6"), reordered.replace("+5", "+5 Armour<br>+5")):
        assert merge(replace(draft, text=changed), base) == changed


@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_legacy_ascendancy_id_changes_only_for_the_matching_class() -> None:
    base = Snapshot("Deadeye", 3, 5, "{{Ascendancy class|name=Ranger1}}", "time")
    source = Draft(
        "ascendancies", "Deadeye", "{{Ascendancy class|name=Deadeye}}", internal_name="Ranger1"
    )
    assert merge(source, base) == source.text
    with pytest.raises(ValueError, match="identity"):
        expect_result(merge(replace(source, internal_name="Ranger2"), base))
    with pytest.raises(ValueError, match="identity"):
        expect_result(
            merge(source, replace(base, text="{{Ascendancy class|name=Deadeye|id=Ranger2}}"))
        )
    with pytest.raises(ValueError, match="identity"):
        expect_result(merge(replace(source, text="{{Ascendancy class|name=Titan}}"), base))


@pytest.mark.shared_native
@pytest.mark.usefixtures("release_index")
def test_discovery_uses_game_ids_and_refuses_alias_collisions() -> None:
    source = Draft("gems", "Old", "", ItemKey("Metadata/Gem", "Effect", "A"))
    current = Snapshot(
        "Renamed", 10, 123, "{{Item|metadata_id=Metadata/Gem|skill_id=Effect}}", "now"
    )
    other = Snapshot("Old", 0, 0, "", "now")
    index = ItemIndex()
    expect_result(index.add(current))
    [match] = index.resolve([source], {source.title: other})
    assert match.page == current
    second = replace(source, title="Another", key=ItemKey("Metadata/Gem", "Effect", "B"))
    matches = list(index.resolve([source, second], {}))
    assert all(m.reason == "Ambiguous wiki identity" for m in matches)
    aliases = [Draft("areas", name, "") for name in ("X", "Y")]
    assert all(m.reason for m in index.resolve(aliases, {"X": current, "Y": current}))


@pytest.mark.parametrize("modern", [True, False])
@pytest.mark.parametrize("reverse", [True, False])
@pytest.mark.shared_native
@pytest.mark.usefixtures("release_index")
def test_unique_id_match_wins_over_same_title_with_different_metadata(
    *, modern: bool, reverse: bool
) -> None:
    a = Draft("gems", "Herald", "", ItemKey("Metadata/Gem", "Effect", "A"))
    b = replace(a, key=ItemKey("Metadata/Granted", "GrantedEffect", "B"))
    variant = "|gem_effect_id=A" if modern else ""
    page = Snapshot(
        "Herald", 11, 42, "{{Item|metadata_id=Metadata/Gem|skill_id=Effect" + variant + "}}", "now"
    )
    index = ItemIndex()
    expect_result(index.add(page))
    matches = {
        m.projection.key: m for m in index.resolve([b, a] if reverse else [a, b], {"Herald": page})
    }
    assert matches[a.key].page == page
    assert not matches[a.key].reason
    assert "matches this article by ID" in matches[b.key].reason
    missing = replace(page, page_id=0, revision=0, text="")
    for target in (None, missing):
        unresolved = list(ItemIndex().resolve([a, b], {"Herald": target}))
        assert all(m.page is target for m in unresolved)
        assert all(m.reason == "Multiple client records target this title" for m in unresolved)


@pytest.mark.parametrize("reverse", [True, False])
@pytest.mark.shared_native
@pytest.mark.usefixtures("release_index")
def test_one_title_stays_ambiguous_after_three_exact_id_claimants(*, reverse: bool) -> None:
    index = ItemIndex()
    pages: list[Snapshot] = []
    sources: list[Draft] = []
    for i, name in enumerate(("A", "B", "C"), 1):
        key = ItemKey(f"Metadata/Items/{name}")
        code = f"{{{{Item|metadata_id={key.metadata}|class_id=Bow}}}}"
        pages.append(Snapshot("Shared title", i, 3 + i, code, "now"))
        sources.append(Draft("items", f"Draft {name}", code, key))
        assert index.add(pages[-1]) == key
    fallback = Draft("items", "Shared title", "", ItemKey("Metadata/Items/Unindexed"))
    sources.insert(1, fallback)
    if reverse:
        sources.reverse()
    matched = list(index.resolve(sources, {"Shared title": pages[0]}))
    assert [m.projection for m in matched] == sources
    assert {m.page for m in matched} == set(pages)
    assert all(m.reason == "Multiple client records target this title" for m in matched)


@pytest.mark.shared_native
@pytest.mark.usefixtures("release_index")
def test_filtered_batch_cannot_hide_a_duplicate_game_id() -> None:
    index = ItemIndex()
    key = ItemKey("Metadata/Items/Test")
    source = Draft("items", "Test", "", key)
    duplicate = replace(source, title="Another name")
    exact = Snapshot("Real article", 1, 2, "{{Item|metadata_id=Metadata/Items/Test}}", "now")
    assert index.add(exact) == key
    [match] = index.resolve([source], {}, inventory=[source, duplicate])
    assert match.page is None
    assert match.reason == "Duplicate game identity in export"


@pytest.mark.shared_native
@pytest.mark.usefixtures("release_index")
def test_current_variant_id_disambiguates_shared_effects() -> None:
    a = Draft("gems", "A", "", ItemKey("Metadata/Gem", "Effect", "A"))
    b = replace(a, title="B", key=ItemKey("Metadata/Gem", "Effect", "B"))
    index = ItemIndex()
    for i, variant in enumerate(("B", "A"), 1):
        expect_result(
            index.add(
                Snapshot(
                    "Renamed " + variant,
                    i,
                    123,
                    "{{Item|metadata_id=Metadata/Gem|skill_id=Effect|gem_effect_id="
                    + variant
                    + "}}",
                    "now",
                )
            )
        )
    assert [m.page.title for m in index.resolve([a, b], {}) if m.page] == ["Renamed A", "Renamed B"]


@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_bundled_unique_inventory_is_comparison_only(tmp_path: Path) -> None:
    inventory = build_inventory(
        DataContext(str(tmp_path), Language("English"), DEFAULT_BUILD), {"uniques"}, tmp_path, ""
    )
    assert inventory.failures == []
    assert inventory.sources["uniques"]["reference_only"]
    page = next(p for p in inventory.pages["uniques"] if p.title == "Widowhail")
    with pytest.raises(ValueError, match="no verified client build"):
        expect_result(merge(page, Snapshot(page.title, 12, 45, page.text, "now")))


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
@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_item_creation_requires_the_declared_game_identity_and_class(properties: str) -> None:
    page = Draft("items", "Bow", "{{Item|" + properties + "}}", ItemKey("Metadata/Bow"))
    with pytest.raises(ValueError, match="identity"):
        expect_result(merge(page, Snapshot("Bow", 0, 0, "", "now")))


@pytest.mark.shared_native
@pytest.mark.usefixtures("release_index")
def test_local_variant_names_never_become_wiki_titles() -> None:
    page = Draft(
        "items",
        "Ring (local)",
        "{{Item|metadata_id=Metadata/Ring|class_id=Ring}}",
        ItemKey("Metadata/Ring"),
        match_only=True,
    )
    missing = Snapshot(page.title, 0, 0, "", "now")
    with pytest.raises(ValueError, match="local draft"):
        expect_result(merge(page, missing))
    index = ItemIndex()
    [unmatched] = index.resolve([page], {page.title: missing})
    assert unmatched.page is None
    assert "metadata ID" in unmatched.reason
    found = Snapshot("A different title", 4, 33, page.text, "now")
    expect_result(index.add(found))
    [match] = index.resolve([page], {})
    assert match.page == found
    assert not match.reason


@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_mod_without_text_or_identity_cannot_erase_an_editor_description() -> None:
    base = Snapshot("Modifier:X", 7, 9, "{{Mod|id=X|stat_text=Manual}}", "now", 10004)
    source = Draft("mods", base.title, "{{Mod|id=X|stat_text=}}", internal_name="X")
    with pytest.raises(ValueError, match="No replacement"):
        expect_result(merge(source, base))
    missing = replace(base, page_id=0, revision=0, text="")
    for generated in ("{{Mod|stat_text=Text}}", "{{Mod|id=Y}}"):
        with pytest.raises(ValueError, match="game ID"):
            expect_result(merge(replace(source, text=generated), missing))


@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_base_item_update_keeps_editor_tooltips_and_fills_missing_fields() -> None:
    prefix = (
        "{{Item|metadata_id=Metadata/Items/Currency/DistilledEmotion1|class_id=StackableCurrency"
    )
    manual = "|description=Craft<br>Ruby: {{c|mod|Armour}}|help_text=[[Delirium]]|flavour_text="
    generated = "|description=Craft|help_text=Use|flavour_text=Quote"
    source = Draft("items", "Ire", prefix + "|stack_size=10" + generated + "}}")
    base = Snapshot("Ire", 5, 6, prefix + "|stack_size=1" + manual + "}}\nHistory", "now")
    expected = base.text.replace("stack_size=1", "stack_size=10")
    assert merge(source, base) == expected
    assert merge(source, replace(base, text=expected)) == expected
    bare = replace(base, text=prefix + "|stack_size=1}}")
    assert merge(source, bare) == source.text


@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_unchanged_augment_preserves_commented_out_recipe() -> None:
    line = "Shields: +45% to [[Cold Resistance]]"
    text = _item(f"drop_level=5|augment_stat_text_bonded={line}\n")
    source = Draft("items", "Legacy", text)
    article = text.replace("level=5", "level=4").replace(
        "\n", "\n<!--|recipe1_part1_amount = 1-->\n"
    )
    base = Snapshot("Legacy", 5, 6, article, "now")
    assert merge(source, base) == article.replace("level=4", "level=5")
    with pytest.raises(ValueError, match="editor comment"):
        expect_result(merge(source, replace(base, text=article.replace("45%", "35%"))))


@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_liquid_emotion_merge_only_extends_an_exact_intro() -> None:
    prefix = (
        "{{Item|metadata_id=Metadata/Items/Currency/DistilledEmotion1|class_id=StackableCurrency"
        "|tags=mushrune, currency|description="
    )
    intro = "Augment a [[Jewel]]<br>with a modifier"
    text = prefix + intro + "<br><br>Ruby: (12-18)% increased [[Armour]]}}"
    source = Draft("items", "Ire", text)
    base = Snapshot("Ire", 5, 6, prefix + intro + "}}\nHistory", "now")
    expected = text + "\nHistory"
    assert merge(source, base) == expected
    for existing in (
        expected,
        base.text.replace(intro, ""),
        base.text.replace(intro, "Manual"),
        base.text.replace(intro, intro + "<br><br>Ruby: custom"),
    ):
        assert merge(source, replace(base, text=existing)) == existing
    other = replace(source, text=text.replace("mushrune, ", ""))
    assert merge(
        other, replace(base, text=base.text.replace("mushrune, ", ""))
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
@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_liquid_emotion_refresh_without_history_requires_identical_roll_context(
    *, old: str, refresh: bool
) -> None:
    prefix = (
        "{{Item|metadata_id=Metadata/Items/Currency/DistilledEmotion1|class_id=StackableCurrency"
        "|tags=mushrune|description=Intro<br><br>Ruby: "
    )
    source = Draft("items", "Ire", prefix + "(12-18)% increased Armour}}")
    base = Snapshot("Ire", 5, 6, prefix + old + "}}\nHistory", "now")
    assert merge(source, base) == (source.text + "\nHistory" if refresh else base.text)


@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_passive_without_stats_cannot_erase_an_editor_description() -> None:
    base = Snapshot(
        "Passive Skill:X", 7, 9, "{{Passive skill|id=X|stat_text=Manual}}", "now", 10002
    )
    source = Draft("passives", base.title, "{{Passive skill|id=X|is_icon_only=True}}")
    with pytest.raises(ValueError, match="No replacement"):
        expect_result(merge(source, base))


def _item(fields: str) -> str:
    return "{{Item|metadata_id=Metadata/Items/Fixture|class_id=Bow|" + fields + "}}"


@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_release_guard_covers_numeric_fields_without_touching_editor_values() -> None:
    from pypoe.wiki.numeric import ITEM_NUMBERS, ITEM_RANGES

    # Exercise replacements and missing evidence for every supported column.
    for field in sorted(ITEM_NUMBERS):
        stem = field.rsplit("_", 1)[0]
        partner = ""
        if stem in ITEM_RANGES:
            partner = f"|{stem}_{'max' if field.endswith('_min') else 'min'}=12"
        source = Draft("items", "Test", _item(f"{field}=12{partner}"))
        for old in ("{{Q|12}}", "12-13", "1 + 3", "12%", "2e4", "NaN"):
            page = Snapshot("Test", 1, 2, _item(f"{field}={old}{partner}"), "now")
            with pytest.raises(ValueError, match=field):
                expect_result(merge(source, page))
        ordinary = Snapshot("Test", 1, 2, _item(f"{field}=12.00{partner}"), "now")
        assert merge(source, ordinary) == source.text
        with pytest.raises(ValueError, match=field):
            expect_result(merge(replace(source, text=_item("tags=unchanged" + partner)), ordinary))


@pytest.mark.parametrize(
    "after",
    [
        "physical_damage_min=8|physical_damage_max=7",
        "physical_damage_min=3",
        "physical_damage_max=4",
        "armour_min=3.5|armour_max=3.5",
        "armour_min=3|armour_max=4",
        "energy_shield_min=-1|energy_shield_max=-1",
    ],
)
@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_invalid_item_ranges_are_not_proposed_even_on_creation(after: str) -> None:
    source = Draft("items", "Test", _item(after))
    with pytest.raises(ValueError, match=r"range|negative|fractional"):
        expect_result(merge(source, Snapshot("Test", 0, 0, "", "now")))


@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_explicit_omitted_zeros_do_not_erase_authored_ranges_or_other_fields(
    tmp_path: Path,
) -> None:
    from pypoe.wiki.release.state import Baseline

    old = Snapshot("Test", 1, 2, _item("armour_min=5|armour_max=5|attack_speed=1.2"), "now")
    new = Draft(
        "items",
        "Test",
        _item("attack_speed=1.200"),
        ItemKey("Metadata/Items/Fixture"),
        cleared=frozenset({"armour_min", "armour_max"}),
    )
    assert merge(new, old) == new.text
    with pytest.raises(ValueError, match="armour"):
        expect_result(
            merge(new, replace(old, text=old.text.replace("armour_max=5", "armour_max=15")))
        )
    with pytest.raises(ValueError, match="evidence"):
        expect_result(merge(replace(new, cleared=frozenset()), old))
    with pytest.raises(ValueError, match="evidence"):
        expect_result(merge(replace(new, cleared=frozenset({"tags"})), old))

    with pytest.raises(ValueError, match="armour range"):
        expect_result(
            merge(
                replace(new, cleared=frozenset({"armour_min"})), Snapshot("Test", 0, 0, "", "now")
            )
        )

    # A previous matching page may not stand in for changed source evidence.
    baseline = Baseline(tmp_path, "1.0", publish=True)
    baseline.confirm(new, replace(old, text=new.text))
    baseline.commit()
    baseline.close()
    baseline = Baseline(tmp_path, "1.1", publish=False)
    try:
        record = baseline.records[new.identity]
        assert record.current(new, old)
        assert not record.current(replace(new, cleared=frozenset()), old)
    finally:
        baseline.close()


@pytest.mark.shared_native
def test_reloading_malformed_baseline_closes_database(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import sqlite3
    from contextlib import closing

    from pypoe.wiki.release.state import Baseline

    baseline = Baseline(tmp_path, "1.0", publish=True)
    with baseline.db:
        baseline.db.executemany(
            "INSERT INTO confirmed VALUES (?,?,?,?,?,?,?,?)",
            [
                ("items", "Alpha", "1.0", "fingerprint", "Alpha", 1, 2, "{}"),
                ("items", "Beta", "1.0", "fingerprint", "Beta", 2, "wrong", "{}"),
            ],
        ).close()
    baseline.close()
    with closing(sqlite3.connect(tmp_path / "poe2wiki.sqlite3")) as connection:

        def connect(_path: Path | str) -> sqlite3.Connection:
            return connection

        monkeypatch.setattr(sqlite3, "connect", connect)
        with pytest.raises(ValueError, match="Invalid confirmed record"):
            Baseline(tmp_path, "1.1", publish=False).close()
        with pytest.raises(sqlite3.ProgrammingError, match="closed database"):
            connection.execute("SELECT 1").close()
    if native is not None:
        assert "Invalid confirmed record" in native.reject(
            "release.baseline", str(tmp_path / "poe2wiki.sqlite3"), "1.1"
        )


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
@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_alternate_stat_ranges_are_replaced_as_one_pair_or_held(bad: str) -> None:
    def template(pair: str) -> str:
        return "{{Passive skill|id=Node|" + pair + "}}"

    current = template("random_stats_min=2|random_stats_max=3")
    new = template("random_stats_min=0|random_stats_max=1")
    source = Draft("passives", "Node", new)
    base = Snapshot("Node", 2, 3, current + "\nManual prose", "now", 10002)
    assert merge(source, base) == new + "\nManual prose"
    with pytest.raises(ValueError, match="random_stats"):
        expect_result(merge(source, replace(base, text=template(bad))))
    incomplete = replace(source, text=template(bad))
    with pytest.raises(ValueError, match="random_stats"):
        expect_result(merge(incomplete, base))
    with pytest.raises(ValueError, match="random_stats"):
        expect_result(merge(incomplete, replace(base, page_id=0, text="")))
    with pytest.raises(ValueError, match="random_stats"):
        expect_result(merge(replace(source, text="{{Passive skill|id=Node}}"), base))


@pytest.mark.parametrize("key", ["area_level", "tags", "loading_screen"])
@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_missing_area_fields_do_not_count_as_current_or_authorize_a_clear(key: str) -> None:
    old = "{{Area|id=T1|" + key + "=1}}"
    base = Snapshot("Gates", 1, 23, old + "\nLocal prose", "now", 10012)
    source = Draft("areas", "Gates", old.replace("=1}", "=2}"))
    assert merge(source, base) == source.text + "\nLocal prose"
    for empty in ("", "|" + key + "="):
        with pytest.raises(ValueError, match=key):
            expect_result(merge(replace(source, text="{{Area|id=T1" + empty + "}}"), base))


@pytest.mark.parametrize("subtype", ["TowerShield", "CrestShield", "Targe"])
@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_poe2_shield_subtypes_keep_wiki_class_and_require_identity(subtype: str) -> None:
    old = "{{Item|metadata_id=Metadata/Shield|class_id=Shield|block=20}}"
    page = Snapshot("Shield", 1, 2, old, "now")
    source = Draft(
        "items", "Shield", old.replace("=Shield|", "=" + subtype + "|").replace("20", "21")
    )
    assert merge(source, page) == old.replace("20", "21")
    for wrong in ("Metadata/Other", "Metadata/Shield|rarity_id=unique"):
        with pytest.raises(ValueError, match="identity, class or rarity mismatch"):
            expect_result(merge(source, replace(page, text=old.replace("Metadata/Shield", wrong))))
    with pytest.raises(ValueError, match="identity, class or rarity mismatch"):
        expect_result(merge(source, replace(page, text=old.replace("=Shield|", "=Buckler|"))))


@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_poe2_fixed_defence_repairs_stale_bound_when_other_matches() -> None:
    old = Snapshot("Test", 1, 2, _item("armour_min=10|armour_max=20"), "now")
    new = Draft(
        "items",
        "Test",
        _item("armour_min=20|armour_max=20"),
        ItemKey("Metadata/Items/Fixture"),
    )
    assert merge(new, old) == new.text


@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_duplicate_item_parameters_use_last_value_when_editing() -> None:
    old = (
        "{{Item|metadata_id=Metadata/Items/Ring|class_id=Ring"
        "|inventory_icon=First|inventory_icon=Last|required_level=10}}"
    )
    source = Draft("items", "Ring", old.replace("required_level=10", "required_level=12"))
    page = Snapshot("Ring", 1, 2, old, "now")
    assert merge(source, page) == (
        "{{Item|metadata_id=Metadata/Items/Ring|class_id=Ring"
        "|inventory_icon=Last|required_level=12}}"
    )


@pytest.mark.shared_native
@pytest.mark.usefixtures("release_index")
def test_deletion_candidate_pages_are_not_indexed() -> None:
    index = ItemIndex()
    text = "{{Item|metadata_id=Metadata/Items/Bow|class_id=Bow}}"
    for title in ("Bow (to delete)", "Bow (delete this)"):
        assert index.add(Snapshot(title, 1, 2, text, "now")) is None


@pytest.mark.shared_native("article.check_retired_item")
@pytest.mark.usefixtures("check_native_calls")
def test_retired_page_with_lettered_versions_and_name_suffix() -> None:
    source = Draft(
        "items",
        "Book",
        "{{Item|metadata_id=Metadata/Items/Book|class_id=StackableCurrency|name=Book I|rarity_id=normal}}",
    )
    page = Snapshot(
        "Book",
        1,
        2,
        "{{Historical content}}\n{{Item|metadata_id=Metadata/Items/Book|class_id=StackableCurrency|name=Book|rarity_id=normal|release_version=0.1.1e|removal_version=0.3.1f|drop_enabled=false}}\n==Version history==\n{{Version history table row|0.3.1f|\n* This item has been removed from the game.\n}}",
        "now",
    )
    assert check_retired_item(source, page, "1.0.0.5.2") is not None


@pytest.mark.shared_native
@pytest.mark.usefixtures("release_index")
def test_tooltip_help_requires_evidence_instead_of_prose_or_suffix_guessing() -> None:
    old_prose = "This Torn Map Piece can be brought to Makoru in Kingsmarch."
    new_prose = "This map piece can be given to Dannig in Kingsmarch."
    tips = TooltipReview()
    assert (
        tips.updates(
            {"class_id": "QuestItem", "help_text": old_prose},
            {"class_id": "QuestItem", "help_text": new_prose},
            item_help=ItemHelp(),
        )
        == set()
    )
    assert "help_text" in tips.differences
    for old, new in (
        ("You gain +1 to Level of all Skills.", "You gain -1 to Level of all Skills."),
        ("Requires level 10.", "Requires level 20."),
        ("Use on a Weapon.", "Use on a Weapon!"),
        ("Opens the gate.", "Closes the gate."),
        ("This is Delirousness.", "This is Deliriousness."),
    ):
        tips = TooltipReview()
        owned = tips.updates({"help_text": old}, {"help_text": new}, item_help=ItemHelp())
        assert (owned == {"help_text"}) == (old == "This is Delirousness.")
        assert ("help_text" in tips.differences) == (not owned)
    for old, new in (
        ("Open the gate.", "Open the late."),
        ("Use on a ring.", "Use on a bring."),
        ("This is Delirousness.", "This is Delirous."),
    ):
        tips = TooltipReview()
        assert tips.updates({"help_text": old}, {"help_text": new}, item_help=ItemHelp()) == set()
        assert "help_text" in tips.differences

    old_hint = {"class_id": "Currency", "help_text": "Apply to a ring. Shift click to unstack."}
    new_hint = {"class_id": "Currency", "help_text": "Apply to a ring."}
    assert TooltipReview().updates(
        old_hint, {**new_hint, "stack_size": "1"}, item_help=ItemHelp()
    ) == {"help_text"}
    for after in (new_hint, {**new_hint, "stack_size": "20"}):
        tips = TooltipReview()
        assert tips.updates(old_hint, after, item_help=ItemHelp()) == set()
        assert "help_text" in tips.differences


@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_liquid_emotion_legacy_outcomes_require_normalized_effect_match() -> None:
    prefix = (
        "{{Item|metadata_id=Metadata/Items/Currency/DistilledEmotion1|class_id=StackableCurrency"
        "|tags=mushrune|description="
    )
    intro = "Augment a [[Jewel]]<br>with a modifier"
    new = (
        prefix
        + intro
        + "<br><br>Ruby Prefix: (1-2)% increased Armour"
        + "<br>Sapphire Prefix: +5 to [[Strength]]}}"
    )
    source = Draft("items", "Ire", new)
    for old_description in (
        "Ruby: {{c|mod|(1-2)% increased Armour}}<br>Sapphire: +5 to [[Strength]]",
        "Ruby Prefix: (1-2)% increased ArmourSapphire Prefix: +5 to [[Strength]]",
    ):
        old = prefix + intro + "<br><br>" + old_description + "}}\nHistory"
        assert merge(source, Snapshot("Ire", 5, 6, old, "now")) == new + "\nHistory"
    changed = (
        prefix
        + intro
        + "<br><br>Ruby Prefix: 100% increased Damage"
        + "<br>Sapphire Prefix: +5 to [[Strength]]}}\nHistory"
    )
    assert merge(source, Snapshot("Ire", 5, 6, changed, "now")) == changed


@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_reviewed_metadata_migrations_require_identity_name_and_title_agreement() -> None:
    old_metadata = "Metadata/Items/Pinnacle/PinnacleKey1"
    new_metadata = "Metadata/Items/Pinnacle/BurningMonolithKey1"
    title = "Ancient Crisis Fragment"
    source_text = (
        f"{{{{Item|metadata_id={new_metadata}|class_id=PinnacleKeyStackable|name={title}}}}}"
    )
    source = Draft("items", title, source_text, ItemKey(new_metadata))
    old = Snapshot(
        title,
        1,
        2,
        f"{{{{Item|metadata_id={old_metadata}|class_id=PinnacleKeyStackable|name={title}}}}}",
        "now",
    )
    assert merge(source, old) == source_text

    blank_metadata = "Metadata/Items/Rings/FourRing1"
    blank_source = Draft(
        "items",
        "Ring",
        f"{{{{Item|metadata_id={blank_metadata}|class_id=Ring|name=Ring}}}}",
        ItemKey(blank_metadata),
    )
    blank_page = Snapshot("Ring", 1, 2, "{{Item|class_id=Ring|name=Ring}}", "now")
    migrated = merge(blank_source, blank_page)
    assert ArticleTemplate.read(migrated).fields["metadata_id"] == blank_metadata

    dual_identity = Snapshot(
        title,
        1,
        2,
        "{{Item|metadata_id="
        + old_metadata
        + "|base_item_id=Metadata/Items/Old|"
        + "class_id=PinnacleKeyStackable|name="
        + title
        + "}}",
        "now",
    )
    with pytest.raises(ValueError, match="identity"):
        expect_result(merge(source, dual_identity))
    wrong_name = replace(blank_page, text="{{Item|class_id=Ring|name=Other}}")
    with pytest.raises(ValueError, match="identity"):
        expect_result(merge(blank_source, wrong_name))
    wrong_title = replace(blank_page, title="Other")
    with pytest.raises(ValueError, match="identity"):
        expect_result(merge(blank_source, wrong_title))


@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_reviewed_metadata_migrations_reject_unknown_art_and_wrong_logbook() -> None:
    new_metadata = "Metadata/Items/Pinnacle/BurningMonolithKey1"
    title = "Ancient Crisis Fragment"
    source = Draft(
        "items",
        title,
        f"{{{{Item|metadata_id={new_metadata}|class_id=PinnacleKeyStackable|name={title}}}}}",
        ItemKey(new_metadata),
    )
    unknown_art = Snapshot(
        title,
        1,
        2,
        "{{Item|metadata_id=Art/2DItems/Unknown/Icon|class_id=PinnacleKeyStackable|name="
        + title
        + "}}",
        "now",
    )
    with pytest.raises(ValueError, match="identity"):
        expect_result(merge(source, unknown_art))
    reviewed_art_wrong_name = Snapshot(
        "Expedition Logbook",
        1,
        2,
        "{{Item|metadata_id=Art/2DItems/Currency/Expedition2/ExpeditionLogbook5|class_id=ExpeditionLogbook|name=Wrong}}",
        "now",
    )
    logbook_source = Draft(
        "items",
        "Expedition Logbook",
        "{{Item|metadata_id=Metadata/Items/Expedition/Expedition2Logbook|class_id=Expedition2Logbooks|name=Expedition Logbook}}",
        ItemKey("Metadata/Items/Expedition/Expedition2Logbook"),
    )
    with pytest.raises(ValueError, match="identity"):
        expect_result(merge(logbook_source, reviewed_art_wrong_name))


@pytest.mark.shared_native("article.check_retired_item")
@pytest.mark.usefixtures("check_native_calls")
def test_retired_item_rejects_wrong_name_and_weak_historical_evidence() -> None:
    metadata = "Metadata/Items/Currency/CurrencyIncursionMutateCorruptionEnchantWeapon"
    current_name = "Yaomac's Orb of Sacrifice"
    source = Draft(
        "items",
        current_name,
        f"{{{{Item|metadata_id={metadata}|class_id=StackableCurrency|name={current_name}}}}}",
        ItemKey(metadata),
    )
    wrong = Snapshot(
        "Brutal Orb of Sacrifice",
        1,
        2,
        f"{{{{Item|metadata_id={metadata}|class_id=StackableCurrency|name=Brutal Orb of Sacrifice|is_in_game=false}}",
        "now",
    )
    assert check_retired_item(source, wrong, "1.0.0.5.2") is None
    matching = Snapshot(
        current_name,
        1,
        2,
        f"{{{{Item|metadata_id={metadata}|class_id=StackableCurrency|name={current_name}|is_in_game=false}}}}",
        "now",
    )
    assert check_retired_item(source, matching, "1.0.0.5.2") is not None

    def page(*fields: str, history: str = "", template: str = "{{Historical content}}") -> Snapshot:
        body = "|".join(fields)
        return Snapshot(
            "Bow",
            1,
            2,
            template
            + "\n{{Item|metadata_id=Metadata/Bow|class_id=Bow|name=Bow|"
            + body
            + "}}\n==Version history==\n"
            + history,
            "now",
        )

    bow = Draft(
        "items",
        "Bow",
        "{{Item|metadata_id=Metadata/Bow|class_id=Bow|name=Bow}}",
        ItemKey("Metadata/Bow"),
    )
    assert check_retired_item(bow, page("drop_enabled=false"), "1.0.0.5.2") is None
    assert (
        check_retired_item(
            bow,
            page("drop_enabled=false", "release_version=0.1.0"),
            "1.0.0.5.2",
        )
        is None
    )
    assert (
        check_retired_item(
            bow,
            page(
                "drop_enabled=false",
                "release_version=0.1.0",
                "removal_version=0.3.0",
                history="{{Version history table row|0.3.0|\n* Buff changed.\n}}",
            ),
            "1.0.0.5.2",
        )
        is None
    )
    assert (
        check_retired_item(
            bow,
            page(
                "drop_enabled=false",
                "release_version=0.1.0",
                history="{{Version history table row|0.3.0|\n* Drop disabled.\n}}",
            ),
            "1.0.0.5.2",
        )
        is not None
    )
    unreleased = Snapshot(
        "Bow",
        1,
        2,
        "{{Unreleased}}\n{{Item|metadata_id=Metadata/Bow|class_id=Bow|name=Bow|release_version=0.1.0|removal_version=0.3.0|drop_enabled=false}}\n==Version history==\n{{Version history table row|0.3.0|\n* Drop disabled.\n}}",
        "now",
    )
    assert check_retired_item(bow, unreleased, "1.0.0.5.2") is None
    commented = page(
        "is_in_game=false",
        "release_version=0.1.0",
        template="<!--{{Historical content}}-->",
    )
    assert check_retired_item(bow, commented, "1.0.0.5.2") is not None
    contradictory = page(
        "is_in_game=true",
        "drop_enabled=false",
        "release_version=0.1.0",
        history="{{Version history table row|0.3.0|\n* Drop disabled.\n}}",
    )
    assert check_retired_item(bow, contradictory, "1.0.0.5.2") is None


@pytest.mark.parametrize(
    ("line", "name", "accepted"),
    [
        ("Drop disabled.", "Vision Rune", True),
        ("Vision Runes can no longer be obtained.", "Vision Rune", True),
        ("Petition Splinters no longer drop and have been disabled.", "Petition Splinter", True),
        ("<!--* Drop disabled.-->", "Vision Rune", False),
        ("{{Note|* Drop disabled.}}", "Vision Rune", False),
        ('<span style="display:none">* Drop disabled.</span>', "Vision Rune", False),
        ('<span style="display:none">Drop disabled.</span>', "Vision Rune", False),
        ('<span style="display: none !important">Drop disabled.</span>', "Vision Rune", False),
        ("<span hidden>Drop disabled.</span>", "Vision Rune", False),
        ('<span aria-hidden="true">Drop disabled.</span>', "Vision Rune", False),
        ('<span class="hidden">Drop disabled.</span>', "Vision Rune", False),
        ('<div style="visibility:hidden">The item can no longer drop.</div>', "Vision Rune", False),
        ('<span style="color:red">Drop disabled.</span>', "Vision Rune", True),
        ("The item no longer required level 10.", "Vision Rune", False),
        ("This item is no longer required.", "Vision Rune", False),
        ("Crisis Fragment can no longer drop.", "Ancient Crisis Fragment", False),
        ("Ancient Crisis Fragment can no longer drop.", "Ancient Crisis Fragment", True),
        ("A bug that caused the item to disappear has been removed.", "Vision Rune", False),
        (
            "A bug where Vision Rune was removed from vendors has been removed.",
            "Vision Rune",
            False,
        ),
        ("Unique items can no longer drop from this key.", "Zarokh's Reliquary Key", False),
        (
            "Legacy Expedition Currency can now be sold to vendors for Gold.",
            "Exotic Coinage",
            False,
        ),
        (
            "The following Uniques can no longer drop, and will be reintroduced later.",
            "Zarokh's Reliquary Key",
            False,
        ),
    ],
)
@pytest.mark.shared_native
def test_removal_note_ignores_markup_comments_templates_and_unrelated_removals(
    native: Native | None, line: str, name: str, *, accepted: bool
) -> None:
    text = (
        "{{Item|metadata_id=Metadata/Items/Test|class_id=Ring|name="
        + name
        + "}}\n==Version history==\n{{Version history table row|0.3.0|\n* "
        + line
        + "\n}}"
    )
    assert bool(removal_note(ArticleTemplate.read(text), "0.3.0", name)) is accepted
    if native is not None:
        assert native("article.removal", text, "0.3.0", name) == accepted


@pytest.mark.shared_native
def test_malformed_historical_page_is_reviewed_instead_of_stopping_compare(
    native: Native | None, tmp_path: Path
) -> None:
    from pypoe.wiki.release import compare as release_compare
    from pypoe.wiki.release.contracts import Match
    from pypoe.wiki.release.log import ReleaseLog

    source = Draft(
        "items",
        "Bow",
        "{{Item|metadata_id=Metadata/Bow|class_id=Bow|name=Bow|rarity_id=normal}}",
        ItemKey("Metadata/Bow"),
    )
    page = Snapshot(
        "Bow",
        5,
        6,
        "{{Historical content}}\n{{Item|metadata_id=Metadata/Bow|class_id=Bow|name=Bow|name=Other}}",
        "now",
    )
    assert check_retired_item(source, page, "1.0.0.5.2") is None
    compare_one = cast("Callable[..., object]", vars(release_compare)["_compare"])
    with ReleaseLog(tmp_path, "1.0.0.5.2", publish=False) as log:
        assert (
            compare_one(Match(source, page), log, create=False, selection=None, fields=()) is None
        )
        assert log.counts["items"]["review"] == 1
    if native is not None:
        assert native("release.historical", source, page, "1.0.0.5.2") == [None, "review"]
