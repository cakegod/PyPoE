"""Reconcile English client records with a deliberately small, offline wiki."""

import json
import struct
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from typing import cast

import pytest

from pypoe.export.context import DataContext
from pypoe.game.formats.dat import DAT_FILE_MAGIC_NUMBER, DatFile, DatRecord, Table
from pypoe.game.formats.identity import Language
from pypoe.game.formats.languages import LANGUAGE_SPEC, read_languages
from pypoe.game.formats.mat_table import MAT_SPEC, MatRecord, read_mat_table
from pypoe.game.formats.table_paths import table_is_64bit
from pypoe.game.source.builds import PatchVersion
from pypoe.game.source.manifest import download_needed, pinned_index_sha256
from pypoe.wiki.api import Snapshot
from pypoe.wiki.contract import bulk_export, module_names, release_preview
from pypoe.wiki.inventory import Inventory, build_inventory
from pypoe.wiki.poe2.article import ArticleTemplate, article_fields
from pypoe.wiki.poe2.catalog import CATALOG, DATA_ROOT, PAGE_BYTES, CatalogRelease, read_manifest
from pypoe.wiki.release.compare import compare_wiki
from pypoe.wiki.release.contracts import merge
from pypoe.wiki.release.log import ReleaseLog
from pypoe.wiki.snapshot import SnapshotWiki
from tests._process import run_process
from tests.conftest import write_stream, write_text
lazy from pypoe.export.draft import Draft
lazy from tests._native import Native

from ._typing import ExporterCli, decode_object, object_dict, object_list

_EXPECTED_AMBIGUOUS = 3
_EXPECTED_ITEMS = 1749
_EXPECTED_MATCH_ONLY = 12
_EXPECTED_SKIPPED = 16
_EXPECTED_USED_MODS = 217
_EXPECTED_EMOTIONS = 26
_EXPECTED_FEAR_MENTIONS = 3
_EXPECTED_RINGS = 3
_EXPECTED_UNMATCHED_METADATA = 2
_EXPECTED_MODS = 18697
_EXPECTED_LOCAL_ONLY_MODS = 17
_EXPECTED_PLACEHOLDER_NAMES = 107
_EXPECTED_INACTIVE = 76
_MIN_DOMAIN_ID = 29
_EXPECTED_WAGER_MODS = 20
_EXPECTED_NODES = 9569
_EXPECTED_AREAS = 525
_EXPECTED_CLASSES = 27
_EXPECTED_MODULE_SKIPPED = 40
_EXPECTED_MODULES = 13
_EXPECTED_PINS = 803
_EXPECTED_LANGUAGES = 13
_EXPECTED_EMPTY_LAYOUTS = 9
_EXPECTED_LANGUAGE_SKIPPED = 18
_EXPECTED_SECTION = 2


pytestmark = pytest.mark.slow
PINNED_ROWS = {"1.0.0.2.8": 544001, "1.0.0.4.3": 544058, "1.0.0.5.2": 544273}


def _field(row: object, key: str) -> object:
    return _record(row)[key]


def _record(value: object) -> DatRecord:
    if isinstance(value, DatRecord):
        return value
    raise TypeError(f"Expected DAT record, got {type(value).__name__}")


def _text(value: object) -> str:
    if isinstance(value, str):
        return value
    raise TypeError(f"Expected text, got {type(value).__name__}")


def _number(value: object) -> int:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    raise TypeError(f"Expected integer, got {type(value).__name__}")


def _items(value: object) -> list[object]:
    if isinstance(value, list):
        return [*value]
    raise TypeError(f"Expected list, got {type(value).__name__}")


def _table_rows(table: object) -> list[DatRecord]:
    if isinstance(table, Table):
        return list(table)
    raise TypeError(f"Expected DAT table, got {type(table).__name__}")


def _build(context: DataContext) -> str:
    if context.patch is None:
        raise ValueError("Expected a pinned client build")
    return context.patch.value


@pytest.fixture(scope="module")
def client(poe_path: str, game_build: str | None) -> tuple[DataContext, str]:
    root = Path(poe_path)
    if game_build is None or game_build not in PINNED_ROWS or download_needed(root):
        pytest.skip(f"Requires a scoped English PoE 2 cache: {list(PINNED_ROWS)}")
    patch = PatchVersion(game_build)
    return DataContext(poe_path, Language("English"), patch), pinned_index_sha256(root, patch)


def _gem_audit_records(
    tmp_path: Path,
) -> tuple[list[dict[str, object]], dict[str, dict[str, object]]]:
    audit = decode_object((tmp_path / "gems.json").read_text(encoding="utf-8"))
    records = [object_dict(row) for row in object_list(audit["records"])]
    fields_by_variant = {
        _text(row["variant"]): object_dict(row["fields"]) for row in records if "fields" in row
    }
    stats = fields_by_variant["LightningArrow"]
    assert (stats["gem_levels[1].cost_amounts"], stats["gem_levels[20].cost_amounts"]) == (
        "6",
        "40",
    )
    assert stats["skill_id"] == "LightningArrowPlayer"
    assert "Lightning" in _text(stats["skill_section1_text"])
    by_name = {_text(r["name"]): r for r in records}
    return records, by_name


def _check_gem_audit_records(
    context: DataContext,
    records: list[dict[str, object]],
    by_name: dict[str, dict[str, object]],
    game_build: str,
) -> None:
    for name in ("Living Lightning I", "Shadow Illusion"):
        assert by_name[name]["status"] == "checked"
    nova = by_name["Ice Nova"]
    assert nova["status"] == "checked"
    nova_fields = object_dict(nova["fields"])
    assert "[[Chilled Ground]] duration is 8 seconds" in _text(nova_fields["skill_section2_text"])
    if game_build in {"1.0.0.4.3", "1.0.0.5.2"}:
        for name, section, line in (
            ("Molten Crash", 2, "Fissure duration is 8 seconds"),
            ("Vine Arrow", 2, "Plant duration is 12 seconds"),
            ("Storm Lance", 2, "Lodged spear duration is 1.5 seconds"),
            ("Storm Lance", 3, "Lodged spear duration is 6 seconds"),
            ("Fangs of Agnar", 2, "[[Ice Crystal]] duration is 5 seconds"),
        ):
            record = by_name[name]
            record_fields = object_dict(record["fields"])
            assert line in _text(record_fields[f"skill_section{section}_text"])
            assert "base_skill_effect_duration" not in object_list(
                record.get("untranslated_stats", [])
            )
            assert record["status"] == "review"
    for name in ("Coiling Bolts", "Spear Throw"):
        assert by_name[name]["status"] == "review"
        findings = [object_dict(f) for f in object_list(by_name[name]["findings"])]
        assert any(f["check"] == "untranslated_public_stats" for f in findings)
    public = {
        _text(_field(row, "Id"))
        for row in _table_rows(context.rr["Stats.dat"])
        if _field(row, "IsPublic")
    }
    for row in records:
        if row["status"] == "checked":
            assert public.isdisjoint(object_list(row.get("untranslated_stats", []))), row["variant"]


def _check_gem_audit_fields(by_name: dict[str, dict[str, object]]) -> None:
    assert by_name["Hoarfrost"]["status"] == "review"
    assert "skill_section1_name" not in object_dict(by_name["Hoarfrost"]["fields"])
    siphon_findings = [object_dict(f) for f in object_list(by_name["Elemental Siphon"]["findings"])]
    assert siphon_findings[0]["unaccounted_owners"] == [
        "ElementalSiphonColdPlayer",
        "ElementalSiphonFirePlayer",
        "ElementalSiphonLightningPlayer",
    ]
    pulses = object_dict(by_name["Electromagnetism"]["fields"])
    assert [_text(pulses[f"skill_section{i}_name"]) for i in range(2, 6)] == [
        "Pulse (Spell)",
        "Final Pulse (Spell)",
        "Pulse (Attack)",
        "Final Pulse (Attack)",
    ]
    growth = object_dict(by_name["Malignant Growth"]["fields"])
    assert growth["skill_section2_name"] == "Malignant Growth (Spell)"
    catalysing = object_dict(by_name["Catalysing Elements"]["fields"])
    assert catalysing["skill_section7_name"] == "Fire (Attack)"
    forge = object_dict(by_name["Forge of the Molten One"]["fields"])
    assert "Gain Redblade-Forged" in _text(forge["skill_section1_text"])
    assert forge["skill_section2_name"] == "Flare"
    assert forge["skill_section3_name"] == "Eruption"
    assert "skill_section4_text" not in forge


def _check_gem_audit(context: DataContext, tmp_path: Path, game_build: str) -> None:
    records, by_name = _gem_audit_records(tmp_path)
    _check_gem_audit_records(context, records, by_name, game_build)
    _check_gem_audit_fields(by_name)


def _check_gem_comparison(tmp_path: Path, game_build: str, gems: list[Draft]) -> None:
    support = next(g for g in gems if g.title == "Essence Harvest")
    ambiguous = [g for g in gems if g.title == "Unleash"]
    assert len(ambiguous) == _EXPECTED_AMBIGUOUS
    clean = next(g for g in gems if g.title == "Find Weakness")
    expected = clean.text + "\n== History ==\nEditor text."
    old = expected.replace("reservation_multiplier = 120", "reservation_multiplier = 115")
    wiki = SnapshotWiki(
        [
            Snapshot("Find Weakness (support)", 1, 200, old, "now"),
            Snapshot(support.title, 2, 201, support.text, "now"),
        ]
    )
    with ReleaseLog(tmp_path, game_build, publish=False) as log:
        changes = compare_wiki(wiki, log, [clean, support, *ambiguous], {"gems"}, create=True)
        assert log.counts["gems"] == {"update": 1, "current": 1, "review": 3}
        [change] = changes["gems"]
        assert change.title == "Find Weakness (support)"
        assert change.text == expected
    problems = [
        decode_object(line)
        for line in (log.directory / "todos.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert {row["game_id"] for row in problems} == {g.identity[1] for g in ambiguous}
    assert all("Multiple client records" in line for line in problems)


@pytest.mark.filterwarnings("ignore::pypoe.wiki.poe2.skills.UntranslatedSkillStatWarning")
@pytest.mark.filterwarnings("ignore::pypoe.game.formats.translations.DuplicateIdentifierWarning")
@pytest.mark.filterwarnings("ignore::pypoe.game.formats.translations.PartialTagMatchWarning")
@pytest.mark.shared_native
@pytest.mark.usefixtures("inventory_backend")
def test_pinned_gem_release(
    client: tuple[DataContext, str], tmp_path: Path, game_build: str | None
) -> None:
    context, digest = client
    assert game_build is not None
    inventory = build_inventory(context, {"gems"}, tmp_path, digest)
    assert not inventory.failures
    _check_gem_audit(context, tmp_path, game_build)

    gems = inventory.pages["gems"]
    arrow = next(g for g in gems if g.title == "Lightning Arrow")
    support = next(g for g in gems if g.title == "Essence Harvest")
    ambiguous = [g for g in gems if g.title == "Unleash"]
    assert len(ambiguous) == _EXPECTED_AMBIGUOUS
    assert article_fields(arrow.text)["projectile_speed"] == "54"
    assert article_fields(support.text)["reservation_multiplier"] == "110"

    # The numerical speed matches, but the tooltip needs missing companion
    # inputs. Never plan the change, even for an exact match by variant.
    assert "assumed zero" in arrow.hold
    previous = arrow.text.replace("projectile_speed = 54", "projectile_speed = 47")
    with pytest.raises(ValueError, match="assumed zero"):
        pytest.fail(str(merge(arrow, Snapshot("Lightning Arrow (skill)", 1, 200, previous, "now"))))

    _check_gem_comparison(tmp_path, game_build, gems)


def _item_inventory(
    context: DataContext, tmp_path: Path, digest: str
) -> tuple[list[Draft], dict[str, Draft]]:
    inventory = build_inventory(context, {"items"}, tmp_path, digest)
    assert not inventory.failures
    pages = inventory.pages["items"]
    items = {p.title: p for p in pages}
    assert len(items) == len(pages) == _EXPECTED_ITEMS
    assert sum(p.match_only for p in pages) == _EXPECTED_MATCH_ONLY
    quest_item = items["Ancient Crisis Fragment (quest item)"].key
    current_item = items["Ancient Crisis Fragment"].key
    assert quest_item is not None
    assert quest_item.metadata.endswith("Key1Quest")
    assert current_item is not None
    assert current_item.metadata.endswith("BurningMonolithKey1")
    assert len(inventory.skipped) == _EXPECTED_SKIPPED
    assert any(
        title == "The Shaper's Key" and "Metadata/Items/QuestItems/ShaperKey" in reason
        for _topic, title, reason in inventory.skipped
    )
    assert any(
        title == "Metadata/Items/MapFragments/RiteOfTheNamelessFragment"
        and reason == "The client has no item name"
        for _topic, title, reason in inventory.skipped
    )
    assert inventory.audit["clean"] is False
    assert (
        inventory.audit["total_rows"],
        inventory.audit["visible_rows"],
        inventory.audit["excluded_rows"],
        inventory.audit["drafts"],
        inventory.audit["skipped"],
    ) == (5921, 1765, 4156, 1749, 16)
    assert inventory.audit["counts"] == {"blank_name": 1, "missing_join": 16}

    return pages, items


def _item_base_rows(context: DataContext, pages: list[Draft]) -> tuple[set[str], dict[str, str]]:
    # Match the source by ID, never by the localized or disambiguated title.
    bases = {_text(_field(row, "Id")): row for row in _table_rows(context.rr["BaseItemTypes.dat"])}
    used_mods: set[str] = set()
    emotions: dict[str, str] = {}
    for page in pages:
        assert page.key is not None
        row = bases[page.key.metadata]
        fields = article_fields(page.text)
        if "mushrune" in _text(fields.get("tags", "")).split(", "):
            assert not page.hold
            emotions[page.title] = _text(fields["description"])
        assert fields["name"] == _field(row, "Name"), page.title
        item_class = _record(_field(row, "ItemClass"))
        class_id = _text(_field(item_class, "Id"))
        expected_class = {"AtlasCurrency": "MapFragment"}.get(class_id, class_id)
        tags = _text(fields.get("tags", "")).split(", ")
        if expected_class == "StackableCurrency" and "quest_item" in tags:
            expected_class = "QuestItem"
        assert fields["class_id"] == expected_class, page.title
        if "drop_level" in fields:
            assert int(_text(fields["drop_level"])) == _number(_field(row, "DropLevel")), page.title
        implicits = [
            _text(value)
            for key, value in fields.items()
            if key.startswith("implicit") and key[8:].isdigit()
        ]
        implicit_rows = [_record(mod) for mod in _items(_field(row, "Implicit_Mods"))]
        expected_implicits = [_text(_field(mod, "Id")) for mod in implicit_rows]
        if expected_class == "Belt" and not any(
            mod.startswith("BeltImplicitCharmSlots") for mod in expected_implicits
        ):
            expected_implicits.insert(0, "BeltImplicitCharmSlots2")
        assert implicits == expected_implicits, page.title
        used_mods.update(_text(_field(mod, "Id")) for mod in implicit_rows)
    return used_mods, emotions


def _item_dependencies(
    context: DataContext, tmp_path: Path, digest: str, used_mods: set[str]
) -> None:
    dependencies = build_inventory(context, {"implicit"}, tmp_path, digest)
    assert not dependencies.failures
    assert not dependencies.skipped
    assert {p.internal_name for p in dependencies.pages["mods"]} == used_mods
    assert len(dependencies.pages["mods"]) == len(used_mods) == _EXPECTED_USED_MODS


def _item_equipment(items: dict[str, Draft]) -> tuple[Draft, Draft]:
    book = items["Crystalline Core of Knowledge"]
    assert article_fields(book.text)["name"] == "Crystalline Core of Knowledge I"
    for name, effect in (
        ("Edged Buckler", "ParryPlayer"),
        ("Splintered Tower Shield", "ShieldBlockPlayer"),
        ("Akoyan Spear", "SpearThrowPlayer"),
    ):
        fields = article_fields(items[name].text)
        assert fields["inherent_skill1_id"] == effect
        assert fields["inherent_skill1_min_level"] == fields["inherent_skill1_max_level"] == "0"
        assert "inherent_skill2_id" not in fields
    rawhide = article_fields(items["Rawhide Belt"].text)
    assert not items["Rawhide Belt"].hold
    assert rawhide["implicit1"] == "BeltImplicitCharmSlots2"
    assert rawhide["implicit2"] == "BeltImplicitFlaskLifeRecovery1"
    assert article_fields(items["Stalking Belt"].text)["implicit1"] == "BeltImplicitCharmSlots1"
    for name in ("Stellar Amulet", "Voltaic Staff", "Shrine Sceptre (Cold)"):
        fields = article_fields(items[name].text)
        assert fields["required_level"] == fields["drop_level"]
        assert not items[name].hold
    assert article_fields(items["Call of the Shadows"].text)["stack_size"] == "5"

    for name in ("Small Soul Core", "Revelatory Wombgift", "Coalesced Essence"):
        assert not items[name].hold
        assert "stack_size" not in article_fields(items[name].text)
    assert article_fields(items["Rotten Satchel Charge"].text)["stack_size"] == "1"
    assert not items["Omen of Recombination"].hold

    idol = items["Idol of Silk"]
    assert not idol.hold
    assert "Bucklers: [[Companion]]s gain [[Onslaught]] when you [[Parry]] (Hidden)" in idol.text
    assert not items["Kalguuran Forgehammer"].hold
    bow = items["Crude Bow"]
    fields = article_fields(bow.text)
    assert (fields["physical_damage_min"], fields["physical_damage_max"]) == ("6", "9")
    assert (fields["attack_speed"], fields["critical_strike_chance"]) == ("1.2", "5")
    orb = items["Chaos Orb"]
    fields = article_fields(orb.text)
    assert fields["stack_size"] == "20"
    assert fields["stack_size_currency_tab"] == "5000"
    assert "[[Rare]]" in fields["description"]
    return bow, orb


def _item_emotions_and_rings(
    pages: list[Draft], items: dict[str, Draft], emotions: dict[str, str], game_build: str
) -> list[Draft]:
    assert len(emotions) == _EXPECTED_EMOTIONS
    for title, description in emotions.items():
        intro, _, outcomes = description.partition("<br><br>")
        assert intro, title
        assert outcomes.startswith(
            ("Ruby Prefix: ", "Ruby Suffix: ", "Any Jewel Prefix: ", "Any Jewel Suffix: ")
        ), title
        assert ("{{c|fractured|" in outcomes) == title.endswith("Contempt")
        assert "[" not in outcomes
        assert "]" not in outcomes
    if game_build in {"1.0.0.4.3", "1.0.0.5.2"}:
        assert "Ruby Prefix: (12-18)% increased Armour" in emotions["Diluted Liquid Ire"]
        assert "Notable Passive Skills in Radius also grant" in emotions["Ancient Liquid Despair"]
        assert "25% reduced Effect of" in emotions["Ancient Potent Liquid Melancholy"]
        assert "Diamond Suffix: +1% to" in emotions["Concentrated Liquid Isolation"]
        fear = emotions["Concentrated Liquid Fear"]
        assert fear.count("(12-18)% increased Critical Damage Bonus") == _EXPECTED_FEAR_MENTIONS
        assert "Diamond" not in fear
        assert "Any Jewel" not in fear
        assert "<br>OR Suffix: {{c|fractured|" in emotions["Potent Liquid Contempt"]
    rings = [p for p in pages if p.title.startswith("Two-Stone Ring (")]
    assert len(rings) == _EXPECTED_RINGS
    assert all(p.match_only for p in rings)
    ring = items["Two-Stone Ring (Fire and Cold)"]
    assert article_fields(ring.text)["implicit1"] == "RingImplicitFireColdResistance"

    return rings


def _item_comparison(
    tmp_path: Path, game_build: str, bow: Draft, orb: Draft, rings: list[Draft]
) -> None:
    ring = next(p for p in rings if p.title == "Two-Stone Ring (Fire and Cold)")
    expected = ring.text.replace("}}", "    |drop_text = From an editor\n}}") + "\nHistory."
    wiki = SnapshotWiki(
        [
            Snapshot(bow.title, 1, 21, bow.text, "now"),
            Snapshot(
                "Fire and Cold Ring",
                2,
                22,
                expected.replace("drop_level = 35", "drop_level = 30"),
                "now",
            ),
            Snapshot(orb.title, 3, 23, orb.text, "now"),
            Snapshot("Another orb", 4, 24, orb.text, "now"),
        ]
    )
    with ReleaseLog(tmp_path, game_build, publish=False) as log:
        changes = compare_wiki(wiki, log, [bow, orb, *rings], {"items"}, create=True)
        assert log.counts["items"] == {"update": 1, "current": 1, "review": 3}
        [change] = changes["items"]
        assert change.title == "Fire and Cold Ring"
        assert change.text == expected
    problems = (log.directory / "todos.jsonl").read_text(encoding="utf-8")
    assert problems.count("No article matches this metadata ID") == _EXPECTED_UNMATCHED_METADATA
    assert "Ambiguous wiki identity" in problems


@pytest.mark.shared_native
@pytest.mark.usefixtures("inventory_backend")
def test_pinned_item_release(
    client: tuple[DataContext, str], tmp_path: Path, game_build: str | None
) -> None:
    context, digest = client
    assert game_build is not None
    pages, items = _item_inventory(context, tmp_path, digest)
    used_mods, emotions = _item_base_rows(context, pages)
    _item_dependencies(context, tmp_path, digest, used_mods)
    bow, orb = _item_equipment(items)
    rings = _item_emotions_and_rings(pages, items, emotions, game_build)
    _item_comparison(tmp_path, game_build, bow, orb, rings)


def check_pages(
    game_build: str,
    tmp_path: Path,
    drafts: tuple[Draft, Draft, Draft],
    expectation: tuple[int, str, str],
) -> None:
    """Only one page is eligible. A different game record occupies the third title."""
    changed, current, other = drafts
    namespace, old, expected = expectation
    wiki = SnapshotWiki(
        [
            Snapshot(changed.title, 1, 21, old, "now", namespace),
            Snapshot(current.title, 2, 22, current.text, "now", namespace),
            Snapshot(other.title, 3, 23, current.text, "now", namespace),
        ]
    )
    topic = changed.topic
    with ReleaseLog(tmp_path, game_build, publish=False) as log:
        changes = compare_wiki(wiki, log, [changed, current, other], {topic}, create=True)
        assert log.counts[topic] == {"update": 1, "current": 1, "review": 1}
        [change] = changes[topic]
        assert change.title == changed.title
        assert change.text == expected
    problem = decode_object((log.directory / "todos.jsonl").read_bytes())
    assert problem["title"] == other.title
    assert "mismatch" in _text(problem["reason"])


def _mod_inventory(
    context: DataContext, tmp_path: Path, digest: str
) -> tuple[Inventory, dict[str | None, Draft]]:
    inventory = build_inventory(context, {"mods"}, tmp_path, digest)
    assert not inventory.failures
    mods = {p.internal_name: p for p in inventory.pages["mods"]}
    assert len(mods) == _EXPECTED_MODS
    assert not {p.title: p.hold for p in mods.values() if p.hold}
    assert sum(bool(p.local_only) for p in mods.values()) == _EXPECTED_LOCAL_ONLY_MODS
    assert (
        len(object_list(inventory.sources["mods"]["placeholder_names"]))
        == _EXPECTED_PLACEHOLDER_NAMES
    )
    for implicit, effect in (
        ("BucklerImplicitDisplayParry1", "ParryPlayer"),
        ("ShieldImplicitDisplayRaiseShield1", "ShieldBlockPlayer"),
        ("SpearImplicitDisplaySpearThrow1", "SpearThrowPlayer"),
    ):
        page = mods[implicit]
        assert not page.hold
        assert ArticleTemplate.read(page.text, "Mod").fields["granted_skill"] == effect
    assert not mods["UniqueFragileRegrowth1"].hold
    assert not mods["CorruptedSideAreaLife"].hold
    inactive = object_dict(inventory.sources["mods"]["inactive_ranges"])
    assert len(inactive) == _EXPECTED_INACTIVE
    physical = mods["LocalIncreasedPhysicalDamagePercent1"]
    assert not physical.hold
    assert "(40-49)% increased [[Physical]] Damage" in physical.text
    for name in ("TrapTriggerRadius1", "JewelRadiusImplicit", "MonsterAttackersTakeColdDamage1"):
        page = mods[name]
        fields = ArticleTemplate.read(page.text, "Mod").fields
        assert not page.hold
        assert fields["stat1_id"]
        assert not fields.get("stat_text")
    implicits = {
        _text(_field(mod, "Id"))
        for base in _table_rows(context.rr["BaseItemTypes.dat"])
        for mod in _items(_field(base, "Implicit_Mods"))
    }
    assert all(not mods[key].local_only for key in implicits)
    return inventory, mods


def _check_mod_row(
    row: DatRecord, mods: dict[str | None, Draft], inactive: dict[str, object]
) -> None:
    row_id = _text(_field(row, "Id"))
    page = mods[row_id]
    fields = ArticleTemplate.read(page.text, "Mod").fields
    assert fields["id"] == row_id
    if _field(row, "Name") == "TBD":
        assert "name" not in fields
    assert bool(page.local_only) == ("[DNT-UNUSED]" in page.text)
    assert int(_text(fields["required_level"])) == _number(_field(row, "Level"))
    assert int(_text(fields.get("max_level", "100"))) == _number(_field(row, "MaxLevel"))
    assert bool(fields.get("domain_name")) == (_number(_field(row, "Domain")) >= _MIN_DOMAIN_ID)
    mod_type = _record(_field(row, "ModType"))
    declared = [_text(_field(_record(stat), "Id")) for stat in _items(_field(mod_type, "Stat"))]
    assert [fields[f"stat{i}_id"] for i in range(1, len(declared) + 1)] == declared
    for i in range(1, 9):
        stat = _field(row, f"Stat{i}")
        low, high = _field(row, f"Stat{i}Min"), _field(row, f"Stat{i}Max")
        if stat is None:
            assert f"stat{i}_id" not in fields
            if low or high:
                assert i > len(declared)
                inactive_row = object_dict(inactive[row_id])
                assert inactive_row[f"Stat{i}"] == (low, high)
            continue
        stat_record = _record(stat)
        assert fields[f"stat{i}_id"] == _text(_field(stat_record, "Id")), page.title
        assert int(_text(fields[f"stat{i}_min"])) == _number(low), page.title
        assert int(_text(fields[f"stat{i}_max"])) == _number(high), page.title
    tags = _items(_field(row, "SpawnWeight_Tags"))
    values = _items(_field(row, "SpawnWeight_Values"))
    weights = list(zip(tags, values, strict=True))
    for n, (tag, value) in enumerate(weights, 1):
        assert fields[f"spawn_weight{n}_tag"] == _text(_field(_record(tag), "Id")), page.title
        assert int(_text(fields[f"spawn_weight{n}_value"])) == _number(value), page.title
    assert f"spawn_weight{len(weights) + 1}_tag" not in fields


def _check_mod_rows(
    context: DataContext, mods: dict[str | None, Draft], inventory: Inventory
) -> None:
    inactive = object_dict(inventory.sources["mods"]["inactive_ranges"])
    for row in _table_rows(context.rr["Mods.dat"]):
        _check_mod_row(row, mods, inactive)


def _check_mod_specials(
    context: DataContext, mods: dict[str | None, Draft], tmp_path: Path
) -> None:
    for name, label in (
        ("Amulets_", "Amulets"),
        ("Claws", "Claws"),
        ("OneHandMace", "One Hand Maces"),
        ("Shields", "Shields"),
        ("Jewels_", "Jewels"),
    ):
        assert f"5 additional Rare {label} (Hidden)" in mods[f"DarkshrineDrop5Rare{name}"].text
    assert "&lt;random item class&gt;" in mods["UniqueMapBossDropsExtraItemsOfClass"].text
    wagers = {
        _number(_field(row, "HASH16")): _text(_field(row, "DisplayText"))
        for row in _table_rows(context.rr["UltimatumWagerTypes.dat"])
    }
    wager_mods = [
        row
        for row in _table_rows(context.rr["Mods.dat"])
        if _field(row, "Stat1")
        and _text(_field(_record(_field(row, "Stat1")), "Id")) == "ultimatum_wager_type_hash"
    ]
    assert len(wager_mods) == _EXPECTED_WAGER_MODS
    for row in wager_mods:
        assert _field(row, "Stat1Min") == _field(row, "Stat1Max")
        assert (
            wagers[_number(_field(row, "Stat1Min")) & 0xFFFF] in mods[_text(_field(row, "Id"))].text
        )
    assert (
        ArticleTemplate.read(mods["VaultKeyReliquarySetWorldDrop"].text, "Mod").fields[
            "domain_name"
        ]
        == "Vault Key"
    )
    assert "Soulflame of Steel" in mods["SoulEntrapmentSoulIdentity"].text
    assert "all &lt;Skill Name&gt; Skills" in mods["UniqueJewelSpecificSkillLevelBonus1"].text
    assert "Legacy of &lt;Utility Flask&gt;" in mods["UniqueMagesLegacy01"].text
    assert all("Legacy of Legacy of" not in p.text and "[]" not in p.text for p in mods.values())
    strength = mods["Strength1"]
    f = ArticleTemplate.read(strength.text, "Mod").fields
    assert (f["stat1_id"], f["stat1_min"], f["stat1_max"]) == ("additional_strength", "5", "8")
    assert (f["spawn_weight1_tag"], f["spawn_weight1_value"]) == ("ring", "1")
    assert f["stat_text"] == "+(5-8) to [[Strength]]"
    assert "25% more [[Waystone]]s" in mods["MapAbyssalOverrun"].text
    abyss = mods["MapAbyssPackUnionofSouls"]
    assert not abyss.hold
    assert "22% more Pack size" in abyss.text
    assert "20% more [[Waystone]]s" in abyss.text
    assert "Merging Radius" in mods["EndgameCorruptionMergingRadius"].text
    arcane = mods["ExpeditionMonsterModRuneArcane"]
    assert not arcane.hold
    buff = ArticleTemplate.read(arcane.text, "Mod").fields
    assert buff["granted_buff_id"] == "archnemesis_arcane_enchanted"
    assert buff["granted_buff_value"] == "0"
    assert "Hidden" in mods["ExpeditionMonsterModRuneFire"].text
    for tier in ("Lesser", "Moderate", "Greater"):
        jewel = mods[f"UniqueConquerorJewel{tier}Affinity1"]
        assert not jewel.hold
        assert f"Grants a {tier} Affinity" in jewel.text
    steal = mods["HeadhunterCorruptionRandomAzmerianSpirit"]
    assert not steal.hold
    assert "When stealing a specific Monster Modifier" in steal.text
    assert not any("<rgb(" in page.text or "<<ExpedRune" in page.text for page in mods.values())

    expected = strength.text.replace("}}", "|tier_text = Editor's choice\n}}") + "\nHistory."
    old = expected.replace("+(5-8)", "+(5-7)")
    check_pages(
        _build(context),
        tmp_path,
        (strength, mods["ExpeditionMonsterModRuneFire"], mods["Strength2"]),
        (10004, old, expected),
    )


@pytest.mark.filterwarnings("ignore::pypoe.game.formats.translations.DuplicateIdentifierWarning")
@pytest.mark.filterwarnings("ignore::pypoe.game.formats.translations.PartialTagMatchWarning")
@pytest.mark.shared_native
@pytest.mark.usefixtures("inventory_backend")
def test_pinned_mod_release(client: tuple[DataContext, str], tmp_path: Path) -> None:
    context, digest = client
    inventory, mods = _mod_inventory(context, tmp_path, digest)
    _check_mod_rows(context, mods, inventory)
    _check_mod_specials(context, mods, tmp_path)


def _write_modifier_snapshot(
    tmp_path: Path, present: Draft, missing: Draft, rest: list[Draft]
) -> Path:
    snapshot = tmp_path / "articles.jsonl"
    # An obsolete but correctly identified page must never appear in the repair plan.
    old = Snapshot(present.title, 1, 21, "{{Mod|id=" + present.identity[1] + "}}", "now", 10004)
    write_text(
        snapshot,
        "".join(
            json.dumps(asdict(p)) + "\n"
            for p in [old, *(Snapshot(d.title, 0, 0, "", "now", 10004) for d in [missing, *rest])]
        ),
    )
    return snapshot


@pytest.mark.shared_cli
def test_missing_item_modifiers_are_create_only(
    client: tuple[DataContext, str],
    tmp_path: Path,
    game_build: str | None,
    exporter_cli: ExporterCli,
) -> None:
    context, digest = client
    assert game_build is not None
    pages = build_inventory(context, {"implicit"}, tmp_path, digest).pages["mods"]
    present, missing, *rest = pages
    chosen = build_inventory(
        context, {"implicit"}, tmp_path, digest, targets={"mods": {missing.identity[1]}}
    )
    assert chosen.pages["mods"] == [missing]
    assert not chosen.failures
    snapshot = _write_modifier_snapshot(tmp_path, present, missing, rest)
    preview = release_preview(
        "implicit",
        patch=game_build,
        data_dir=context.base_path,
        state_dir=tmp_path,
        snapshot=snapshot,
        create=True,
    )
    result = exporter_cli(*preview.argv)
    assert result.returncode == 0, result.stderr
    report = decode_object(preview.report.read_bytes())
    assert report["scope"] == "implicit"
    counts = object_dict(report["counts"])
    assert counts["mods"] == {"present": 1, "create": 1 + len(rest)}
    rows = [
        decode_object(line) for line in (preview.directory / "plan.jsonl").read_bytes().splitlines()
    ]
    assert all(r["page_id"] == 0 and not r["before"] for r in rows)
    assert {r["title"] for r in rows} == {p.title for p in [missing, *rest]}
    assert exporter_cli(*preview.argv, "--topic", "mod").returncode != 0
    update = tmp_path / "update.jsonl"
    write_text(
        update,
        json.dumps(
            dict(rows[0], page_id=1, revision=21, before="{{Mod|id=" + present.identity[1] + "}}")
        )
        + "\n",
    )
    retry = release_preview(
        "implicit",
        patch=game_build,
        data_dir=context.base_path,
        state_dir=tmp_path,
        snapshot=snapshot,
        create=True,
        reviewed=update,
        reviewed_sha256=sha256(update.read_bytes()).hexdigest(),
    )
    assert exporter_cli(*retry.argv).returncode != 0
    assert not (retry.directory / "plan.jsonl").read_bytes()


@pytest.mark.shared_native
@pytest.mark.usefixtures("inventory_backend")
def test_pinned_passive_release(client: tuple[DataContext, str], tmp_path: Path) -> None:
    context, digest = client
    inventory = build_inventory(context, {"passives"}, tmp_path, digest)
    assert not inventory.failures
    nodes = {p.internal_name: p for p in inventory.pages["passives"]}
    assert len(nodes) == _EXPECTED_NODES
    assert ("passives", "aftershock4", "Missing passive ID or name") in inventory.skipped
    for row in _table_rows(context.rr["PassiveSkills.dat"]):
        if not (page := nodes.get(_text(_field(row, "Id")))):
            continue
        fields = ArticleTemplate.read(page.text, "Passive skill").fields
        stats = _items(_field(row, "Stats"))
        for i, stat in enumerate(stats, 1):
            assert fields[f"stat{i}_id"] == _text(_field(_record(stat), "Id")), page.title
            assert int(_text(fields[f"stat{i}_value"])) == _number(_field(row, f"Stat{i}Value")), (
                page.title
            )
        for i in range(len(stats) + 1, 8):
            if _field(row, f"Stat{i}Value"):
                assert f"Stat{i}Value" in page.hold, page.title
    assert "no stat ID" in nodes["buckler1"].hold
    divine = nodes["RedDivinityNotable"]
    fields = ArticleTemplate.read(divine.text, "Passive skill").fields
    assert fields["is_atlas_passive"] == "True"
    assert fields["tree1_id"] == "Atlas"
    assert (fields["stat1_id"], fields["stat1_value"]) == (
        "map_chance_to_not_consume_tablet_charges_%",
        "8",
    )
    assert fields["stat_text"].startswith("8% chance to not consume [[Tablet]] uses")
    assert "15% chance [[Anomaly Map]]" in fields["stat_text"]
    assert "[[Biome|Water]]" in nodes["AtlasExpeditionNotable1a"].text
    assert "Necrotic Catalysts" in nodes["BrequelTreeCurrency35d"].text
    assert "dummy_stat_display_nothing" in nodes["spell_suppression2_"].hold
    assert "disabled ascendancy" in nodes["AscendancyMarauder1Start"].hold
    assert "hidden passive" in nodes["duelist47"].hold
    assert "No passive icon" in nodes["oracle_solo_commander_mastery_"].hold
    assert "absent from all" in nodes["dexterity101_"].hold
    for replacement in (
        "generic_attribute_strength",
        "spell_and_minion_damage1",
        "AscendancyAltWitch1Notable1",
    ):
        assert not nodes[replacement].hold
    unfinished = nodes["RedCityMultichoiceC"]
    assert "unfinished" in unfinished.hold
    assert "[DNT" not in unfinished.text
    alternate = nodes["kalguur_keystone_1"]
    assert "1% increased [[Energy Shield]] per 2 Strength" in alternate.text
    assert "vaal_keystone_1" not in nodes

    expected = divine.text.replace("}}", "|icon_note = Editor's choice\n}}") + "\nHistory."
    old = expected.replace("8% chance", "5% chance")
    check_pages(
        _build(context),
        tmp_path,
        (divine, alternate, nodes["attributes2"]),
        (10002, old, expected),
    )


@pytest.mark.shared_native
@pytest.mark.usefixtures("inventory_backend")
def test_pinned_area_release(client: tuple[DataContext, str], tmp_path: Path) -> None:
    context, digest = client
    inventory = build_inventory(context, {"areas"}, tmp_path, digest)
    assert not inventory.failures
    areas = {p.internal_name: p for p in inventory.pages["areas"]}
    assert len(areas) == _EXPECTED_AREAS
    assert "GallowsLoginFilming" not in areas
    assert ("areas", "G2_11", "Unverified or disabled area") in inventory.skipped
    for row in _table_rows(context.rr["WorldAreas.dat"]):
        if not (page := areas.get(_text(_field(row, "Id")))):
            continue
        fields = ArticleTemplate.read(page.text, "Area").fields
        assert fields["name"] == _field(row, "Name")
        assert int(_text(fields["act"])) == _number(_field(row, "Act"))
        assert int(_text(fields.get("area_level", "0"))) == _number(_field(row, "AreaLevel"))
        assert (fields.get("has_waypoint") == "True") == _field(row, "HasWaypoint")
        targets = [_record(target) for target in _items(_field(row, "Connections"))]
        connections = list(dict.fromkeys(_text(_field(target, "Id")) for target in targets))
        visible = [key for key in connections if key in areas]
        assert fields.get("connection_ids", "") == ", ".join(visible), page.title
        for key in set(connections) - set(visible):
            assert key in page.hold, page.title
    assert "G2_11" in areas["G2_town"].hold
    vale = areas["G1_5"]
    fields = ArticleTemplate.read(vale.text, "Area").fields
    assert fields["area_level"] == "5"
    assert fields["connection_ids"] == "G1_4"
    assert fields["boss_monster_ids"] == "Metadata/Monsters/RustKing/TheRustKingBoss"
    assert areas["G2_3"].title != areas["G2_3a"].title
    assert "The Halani Gates" in areas["G2_3"].text
    assert "The Halani Gates" in areas["G2_3a"].text
    assert "Bright colours hide the rot beneath." in areas["MapBloomingField"].text
    assert "Conflicting" in areas["G_Endgame_Town"].hold
    for key in ("MapSuburb", "MapChateau"):
        assert "unfinished" in areas[key].hold
        assert "[DNT]" not in areas[key].text

    expected = vale.text.replace("}}", "|screenshot = Vale.jpg\n}}") + "\nHistory."
    old = expected.replace("= 5\n", "= 4\n")
    check_pages(
        _build(context),
        tmp_path,
        (vale, areas["G2_3"], areas["G2_3a"]),
        (10012, old, expected),
    )


@pytest.mark.shared_native
@pytest.mark.usefixtures("inventory_backend")
def test_pinned_ascendancy_release(client: tuple[DataContext, str], tmp_path: Path) -> None:
    context, digest = client
    inventory = build_inventory(context, {"ascendancies"}, tmp_path, digest)
    assert not inventory.failures
    classes = {p.internal_name: p for p in inventory.pages["ascendancies"]}
    assert len(classes) == _EXPECTED_CLASSES
    assert "Ranger2" not in classes
    for row in _table_rows(context.rr["Ascendancy.dat"]):
        row_id = _text(_field(row, "Id"))
        name = _text(_field(row, "Name"))
        if _field(row, "Disabled") or name.startswith("[DNT"):
            assert row_id not in classes
            continue
        fields = ArticleTemplate.read(classes[row_id].text, "Ascendancy class").fields
        assert fields["name"] == name
        flavour = _text(fields["flavour_text"])[2:-2]
        assert flavour.split("<br>") == [
            line.strip() for line in _text(_field(row, "FlavourText")).strip().splitlines()
        ]
    deadeye = classes["Ranger1"]
    assert deadeye.title == "Deadeye"
    assert "|name = Deadeye" in deadeye.text
    shaman = classes["Druid2"]
    assert "too long.<br>You are vengeance incarnate.''" in shaman.text
    expected = "Introduction.\n" + deadeye.text + "\n== Strategy ==\nEditor's notes."
    old = expected.replace("name = Deadeye", "name = Ranger1")
    check_pages(
        _build(context),
        tmp_path,
        (deadeye, shaman, classes["Ranger3"]),
        (0, old, expected),
    )


@pytest.fixture(scope="module")
def modules(
    client: tuple[DataContext, str], tmp_path_factory: pytest.TempPathFactory
) -> dict[str, Draft]:
    context, digest = client
    inventory = build_inventory(context, {"modules"}, tmp_path_factory.mktemp("modules"), digest)
    assert not inventory.failures
    assert len(inventory.skipped) == _EXPECTED_MODULE_SKIPPED
    assert (
        "modules",
        "G3-whiptonguechimeral",
        "Missing monster in pack entry 109",
    ) in inventory.skipped
    assert ("modules", "IceFragment", "Keyword link has no matching client ID") in inventory.skipped
    return {p.title: p for p in inventory.pages["modules"]}


@pytest.mark.shared_native
def test_pinned_module_release(
    native: Native | None,
    client: tuple[DataContext, str],
    modules: dict[str, Draft],
    tmp_path: Path,
    game_build: str | None,
) -> None:
    assert len(modules) == _EXPECTED_MODULES
    packs = modules["Module:Monster_packs/data"]
    assert "min_count = 2," in packs.text
    assert "ExpeditionSubArea_Kalguur_Act3" in packs.text
    tags = modules["Module:Game/tags"]
    icons = modules["Module:Minimap/minimap_icons"]
    old = packs.text.replace("boss_chance = 33,", "boss_chance = 20,", 1)
    wiki = SnapshotWiki(
        [
            Snapshot(packs.title, 1, 21, old, "now", 828, "Scribunto"),
            Snapshot(tags.title, 2, 22, tags.text, "now", 828, "Scribunto"),
            Snapshot(icons.title, 3, 23, icons.text, "now", 828, "wikitext"),
        ]
    )
    assert game_build is not None
    with ReleaseLog(tmp_path, game_build, publish=False) as log:
        assert compare_wiki(wiki, log, [packs, tags, icons], {"modules"}, create=True) is not None
        assert log.counts["modules"] == {"review": 2, "current": 1}
    assert not (log.directory / "plan.jsonl").read_bytes()
    [draft] = (log.directory / "modules").glob("*.lua")
    assert draft.read_text(encoding="utf-8") == packs.text
    changed, blocked = (
        decode_object(row) for row in (log.directory / "todos.jsonl").read_bytes().splitlines()
    )
    assert "boss_chance = 20," in _text(changed["diff"])
    assert "boss_chance = 33," in _text(changed["diff"])
    assert "direct Scribunto" in _text(blocked["reason"])
    if native is not None:
        from tests._native import _transport

        assert native(
            "client.modules", str(client[0].base_path), game_build, client[1]
        ) == _transport({title: [p.text, p.files] for title, p in modules.items()})


@pytest.fixture(scope="module")
def module_cli_build(poe_path: str, game_build: str | None) -> tuple[str, str | None]:
    return poe_path, game_build


@pytest.mark.shared_cli
def test_pinned_module_cli_matches_inventory(
    modules: dict[str, Draft],
    exporter_cli: ExporterCli,
    tmp_path: Path,
    lua: str,
    module_cli_build: tuple[str, str | None],
) -> None:
    poe_path, game_build = module_cli_build
    drafts: list[Path] = []
    for name in module_names(2):
        request = bulk_export(
            "module",
            game=2,
            data_dir=poe_path,
            patch=game_build,
            language="English",
            output_format="lua",
            module=name,
            output_dir=tmp_path / name,
        )
        result = exporter_cli(*request.argv)
        assert result.returncode == 0, result.stderr
        drafts.extend(request.directory.glob("*.lua"))
    assert sorted(p.read_text(encoding="utf-8").strip() for p in drafts) == sorted(
        p.text for p in modules.values()
    )
    assert (
        run_process(
            [lua, Path(__file__).with_name("wiki_modules.lua"), *map(str, drafts)],
            check=True,
            timeout=15,
        ).returncode
        == 0
    )


@pytest.fixture(scope="module")
def catalog(
    client: tuple[DataContext, str], tmp_path_factory: pytest.TempPathFactory
) -> tuple[Path, Inventory]:
    context, digest = client
    directory = tmp_path_factory.mktemp("catalog")
    return directory, build_inventory(context, {"data"}, directory, digest)


@pytest.mark.shared_native
def test_map_pin_passive_choices(
    native: Native | None, client: tuple[DataContext, str], game_build: str | None
) -> None:
    if game_build != "1.0.0.5.2":
        pytest.skip("This client predates map pin passive conditions")
    pins = {_text(_field(row, "Id")): row for row in client[0].table("MapPins")}
    assert len(pins) == _EXPECTED_PINS
    choices = [f"QuestFlagRewardPassiveSnakeLadyPotionUsed{i}" for i in range(1, 4)]
    excluded = _items(_field(pins["G3_4_DenOfSnakes"], "ExcludedPassiveSkills"))
    assert [_text(_field(_record(s), "Id")) for s in excluded] == choices
    for i, choice in enumerate(choices, 1):
        pin = pins[f"G3_4_DenOfSnakesDoneReward{i}"]
        required = _items(_field(pin, "RequiredPassiveSkills"))
        assert [_text(_field(_record(s), "Id")) for s in required] == [choice]
        assert not _items(_field(pin, "ExcludedPassiveSkills"))
    if native is not None:
        assert native("client.pins", str(client[0].base_path), game_build, "G3_4_DenOfSnakes") == [
            len(pins),
            choices,
            [[[choice], []] for choice in choices],
        ]


@pytest.mark.shared_native
def test_pinned_table_inventory(
    native: Native | None,
    catalog: tuple[Path, Inventory],
    game_build: str | None,
    client: tuple[DataContext, str],
) -> None:
    directory, inventory = catalog
    data = inventory.catalog
    assert data is not None
    assert game_build is not None
    report = decode_object((directory / "tables.json").read_bytes())
    entries = [object_dict(row) for row in report.values()]
    assert Counter(row["status"] for row in entries) == {"ready": 1107, "absent": 302}
    assert {name for _, name, reason in inventory.failures if reason} == data.failures
    assert not data.failures
    materials = 476100 if game_build == "1.0.0.5.2" else 475872
    assert object_dict(report["mat_table"])["count"] == materials
    assert object_dict(report["languages"])["count"] == _EXPECTED_LANGUAGES
    assert sum(row.get("layout") == "empty" for row in entries) == _EXPECTED_EMPTY_LAYOUTS
    assert len(inventory.skipped) == _EXPECTED_LANGUAGE_SKIPPED
    assert object_dict(report["HeistDoors"])["unindexed"] == {"CounterThaumaturgeDoorIn": [9, 10]}
    assert object_dict(report["Incursion2RoomPerLevel"])["unindexed"] == {"": [0, 69, 70]}
    checked = CatalogRelease(data, {}, game_build, client[1])
    assert checked.text == (directory / "catalog.lua").read_text()
    assert read_manifest(checked.text) == data.tables
    assert len(data.shards) == (2131 if game_build == "1.0.0.5.2" else 2130)
    assert sum(t.count for t in data.tables.values()) == PINNED_ROWS[game_build] + 13 + materials
    for digest, path in data.shards.items():
        payload = path.read_bytes()
        assert len(payload) <= PAGE_BYTES
        assert sha256(payload).hexdigest() == digest
    if native is not None:
        from tests._native import _transport

        assert native(
            "client.catalog", str(client[0].base_path), game_build, client[1]
        ) == _transport([report, checked.text, sorted(data.shards)])


def _wire_value(value: object) -> str:
    """Independent, typed comparison format, not a second Lua source generator.

    Returns:
        The wire value.
    """
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "T" if value else "F"
    if isinstance(value, int) and abs(value) >= 2**53:
        # The reader returns these as decimal strings to avoid Lua double rounding.
        value = str(int(value))
    if isinstance(value, str):
        return f"{len(value.encode('utf-8'))}:{value}"
    if isinstance(value, (int, float)):
        return f"#{float(value):.17g};"
    assert isinstance(value, (tuple, list))
    items = cast("list[object] | tuple[object, ...]", value)
    return "[" + "".join(map(_wire_value, items)) + "]"


def _check_mat_table(raw: bytes) -> list[MatRecord]:
    records = read_mat_table(raw)
    pairs, spans, words = bytearray(), bytearray(), bytearray()
    for section, key, value, offset, values in records:
        if section == 1:
            assert not spans
            assert offset is None
            assert values is None
            pairs.extend(struct.pack("<QQ", key, value))
        else:
            assert section == _EXPECTED_SECTION
            assert value is None
            assert offset is not None
            assert values is not None
            assert offset * 2 == len(words)
            spans.extend(struct.pack("<QIH", key, offset, len(values)))
            words.extend(struct.pack(f"<{len(values)}H", *values))
    assert raw == (
        struct.pack("<II", 2, 355758)
        + pairs
        + struct.pack("<I", 120114)
        + spans
        + struct.pack("<I", 2218596)
        + words
    )
    return records


@pytest.mark.shared_native
def test_pinned_table_reader(
    native: Native | None,
    catalog: tuple[Path, Inventory],
    client: tuple[DataContext, str],
    lua: str,
    tmp_path: Path,
) -> None:
    directory, inventory = catalog
    context, _ = client
    report = decode_object((directory / "tables.json").read_bytes())
    # Compare by physical row, including empty and duplicate keys. Stream one
    # table at a time; the Python and Lua processes need not share memory.
    expected = tmp_path / "rows.bin"
    with expected.open("wb") as stream:
        assert inventory.catalog is not None
        for name in sorted(inventory.catalog.tables):
            info = object_dict(report[name])
            path = _text(info["path"])
            raw = context.file_system.get_file(path)
            assert sha256(raw).hexdigest() == info["sha256"], name
            write_stream(stream, (name + "\n").encode())
            if info.get("layout") == "empty":
                assert raw == bytes(4) + DAT_FILE_MAGIC_NUMBER
                write_stream(stream, b"[]")
                continue
            if name == "mat_table":
                fields = list(MAT_SPEC.fields)
                records = _check_mat_table(raw)
            elif name == "languages":
                fields = list(LANGUAGE_SPEC.fields)
                records = read_languages(raw)
                # Prove every source byte is accounted for, including empty codes.
                rebuilt = bytearray(struct.pack("<I", len(records)))
                for key, *values in records:
                    rebuilt.extend(struct.pack("<I", key))
                    for text in values[:4]:
                        assert isinstance(text, str)
                        rebuilt.extend((text + "\0").encode("utf-16-le"))
                    rebuilt.extend(struct.pack("<III", *values[4:]))
                assert rebuilt == raw
            else:
                table = DatFile(name + ".dat", context.specification).read(
                    raw, use_dat_value=False, x64=table_is_64bit(path)
                )
                fields, records = list(table.specification.fields), table.table_data
                del table
            assert len(records) == _number(info["count"]), name
            if name != "mat_table":
                assert len(records) == int.from_bytes(raw[:4], "little"), name
            write_stream(stream, _wire_value(fields).encode())
            for row in records:
                write_stream(stream, "".join(map(_wire_value, row)).encode())
            del records
    reader = Path(__file__).resolve().parents[2] / "pypoe/wiki/poe2/site/PyPoE.lua"
    assert (
        run_process(
            [lua, Path(__file__).with_name("wiki_tables.lua"), reader, directory, expected],
            check=True,
            timeout=120,
        ).returncode
        == 0
    )
    if native is not None:
        generated = tmp_path / "native"
        assert native(
            "client.catalog_files",
            str(context.base_path),
            _build(context),
            client[1],
            str(generated),
        )
        assert (
            run_process(
                [lua, Path(__file__).with_name("wiki_tables.lua"), reader, generated, expected],
                check=True,
                timeout=120,
            ).returncode
            == 0
        )


@pytest.mark.shared_cli
def test_pinned_table_preview_keeps_reports_and_proposes_no_rewrites(
    catalog: tuple[Path, Inventory],
    exporter_cli: ExporterCli,
    tmp_path: Path,
    poe_path: str,
    game_build: str | None,
) -> None:
    directory, inventory = catalog
    data = inventory.catalog
    assert data is not None
    assert game_build is not None
    snapshot = tmp_path / "tables.jsonl"
    with snapshot.open("w", encoding="utf-8") as file:
        pages = {DATA_ROOT + digest: path for digest, path in data.shards.items()}
        pages[CATALOG] = directory / "catalog.lua"
        for i, (title, path) in enumerate(pages.items(), 1):
            page = Snapshot(title, i, i, path.read_text(encoding="utf-8"), "now", 828, "Scribunto")
            print(json.dumps(asdict(page)), file=file)
    request = release_preview(
        "data", patch=game_build, data_dir=poe_path, state_dir=tmp_path, snapshot=snapshot
    )
    result = exporter_cli(*request.argv)
    assert result.returncode == 0
    report = decode_object(request.report.read_bytes())
    assert report["completed"]
    counts = object_dict(report["counts"])
    assert counts["data"] == {"current": 2131, "review": 18}
    assert not (request.directory / "plan.jsonl").read_bytes()
    for filename in ("tables.json", "catalog.lua"):
        assert (request.directory / filename).read_bytes() == (directory / filename).read_bytes()
