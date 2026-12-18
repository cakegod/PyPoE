"""Reconcile English client records with a deliberately small, offline wiki."""

import json
import struct
import subprocess
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

import pytest

from PyPoE.cli.contract import bulk_export, module_names, release_preview
from PyPoE.export.context import DataContext
from PyPoE.export.draft import Draft
from PyPoE.export.inventory import Inventory, build_inventory
from PyPoE.game.formats.dat import DAT_FILE_MAGIC_NUMBER, DatFile
from PyPoE.game.formats.identity import Language
from PyPoE.game.formats.languages import LANGUAGE_SPEC, read_languages
from PyPoE.game.formats.mat_table import MAT_SPEC, read_mat_table
from PyPoE.game.formats.table_paths import table_is_64bit
from PyPoE.game.source.builds import PatchVersion
from PyPoE.game.source.manifest import download_needed, pinned_index_sha256
from PyPoE.wiki.api import Snapshot
from PyPoE.wiki.poe2.article import ArticleTemplate, article_fields
from PyPoE.wiki.poe2.catalog import CATALOG, DATA_ROOT, PAGE_BYTES, CatalogRelease, read_manifest
from PyPoE.wiki.release.compare import compare_wiki
from PyPoE.wiki.release.contracts import merge
from PyPoE.wiki.release.log import ReleaseLog
from PyPoE.wiki.snapshot import SnapshotWiki

from ._typing import ExporterCli

pytestmark = pytest.mark.slow
PINNED_ROWS = {"1.0.0.2.8": 544001, "1.0.0.4.3": 544058, "1.0.0.5.2": 544273}


@pytest.fixture(scope="module")
def client(poe_path: str, game_build: str | None) -> tuple[DataContext, str]:
    root = Path(poe_path)
    if game_build not in PINNED_ROWS or download_needed(root):
        pytest.skip(f"Requires a scoped English PoE 2 cache: {list(PINNED_ROWS)}")
    patch = PatchVersion(game_build)
    return DataContext(poe_path, Language("English"), patch), pinned_index_sha256(root, patch)


@pytest.mark.filterwarnings("ignore::PyPoE.wiki.poe2.skills.UntranslatedSkillStatWarning")
@pytest.mark.filterwarnings("ignore::PyPoE.game.formats.translations.DuplicateIdentifierWarning")
@pytest.mark.filterwarnings("ignore::PyPoE.game.formats.translations.PartialTagMatchWarning")
def test_pinned_gem_release(
    client: tuple[DataContext, str], tmp_path: Path, game_build: str | None
) -> None:
    context, digest = client
    inventory = build_inventory(context, {"gems"}, tmp_path, digest)
    assert not inventory.failures
    records = json.loads((tmp_path / "gems.json").read_text(encoding="utf-8"))["records"]
    stats = next(row["fields"] for row in records if row["variant"] == "LightningArrow")
    assert (stats["gem_levels[1].cost_amounts"], stats["gem_levels[20].cost_amounts"]) == (
        "6",
        "40",
    )
    assert stats["skill_id"] == "LightningArrowPlayer"
    assert "Lightning" in stats["skill_section1_text"]

    by_name = {r["name"]: r for r in records}
    for name in ("Living Lightning I", "Shadow Illusion"):
        assert by_name[name]["status"] == "checked"
    nova = by_name["Ice Nova"]
    assert nova["status"] == "checked"
    assert "[[Chilled Ground]] duration is 8 seconds" in nova["fields"]["skill_section2_text"]
    if game_build in {"1.0.0.4.3", "1.0.0.5.2"}:
        for name, section, line in (
            ("Molten Crash", 2, "Fissure duration is 8 seconds"),
            ("Vine Arrow", 2, "Plant duration is 12 seconds"),
            ("Storm Lance", 2, "Lodged spear duration is 1.5 seconds"),
            ("Storm Lance", 3, "Lodged spear duration is 6 seconds"),
            ("Fangs of Agnar", 2, "[[Ice Crystal]] duration is 5 seconds"),
        ):
            record = by_name[name]
            assert line in record["fields"][f"skill_section{section}_text"]
            assert "base_skill_effect_duration" not in record.get("untranslated_stats", ())
            assert record["status"] == "review"
    for name in ("Coiling Bolts", "Spear Throw"):
        assert by_name[name]["status"] == "review"
        assert any(f["check"] == "untranslated_public_stats" for f in by_name[name]["findings"])
    public = {row["Id"] for row in context.rr["Stats.dat"] if row["IsPublic"]}
    for row in records:
        if row["status"] == "checked":
            assert public.isdisjoint(row.get("untranslated_stats", ())), row["variant"]
    assert by_name["Hoarfrost"]["status"] == "review"
    assert "skill_section1_name" not in by_name["Hoarfrost"]["fields"]
    assert by_name["Elemental Siphon"]["findings"][0]["unaccounted_owners"] == [
        "ElementalSiphonColdPlayer",
        "ElementalSiphonFirePlayer",
        "ElementalSiphonLightningPlayer",
    ]
    pulses = by_name["Electromagnetism"]["fields"]
    assert [pulses[f"skill_section{i}_name"] for i in range(2, 6)] == [
        "Pulse (Spell)",
        "Final Pulse (Spell)",
        "Pulse (Attack)",
        "Final Pulse (Attack)",
    ]
    assert (
        by_name["Malignant Growth"]["fields"]["skill_section2_name"] == "Malignant Growth (Spell)"
    )
    assert by_name["Catalysing Elements"]["fields"]["skill_section7_name"] == "Fire (Attack)"
    forge = by_name["Forge of the Molten One"]["fields"]
    assert "Gain Redblade-Forged" in forge["skill_section1_text"]
    assert forge["skill_section2_name"] == "Flare"
    assert forge["skill_section3_name"] == "Eruption"
    assert "skill_section4_text" not in forge

    gems = inventory.pages["gems"]
    arrow = next(g for g in gems if g.title == "Lightning Arrow")
    support = next(g for g in gems if g.title == "Essence Harvest")
    ambiguous = [g for g in gems if g.title == "Unleash"]
    assert len(ambiguous) == 3
    assert article_fields(arrow.text)["projectile_speed"] == "54"
    assert article_fields(support.text)["reservation_multiplier"] == "110"

    # The numerical speed matches, but the tooltip needs missing companion
    # inputs. Never plan the change, even for an exact match by variant.
    assert "assumed zero" in arrow.hold
    previous = arrow.text.replace("projectile_speed = 54", "projectile_speed = 47")
    with pytest.raises(ValueError, match="assumed zero"):
        merge(arrow, Snapshot("Lightning Arrow (skill)", 1, 200, previous, "now"))

    clean = next(g for g in gems if g.title == "Find Weakness")
    expected = clean.text + "\n== History ==\nEditor text."
    old = expected.replace("reservation_multiplier = 120", "reservation_multiplier = 115")
    wiki = SnapshotWiki(
        [
            Snapshot("Find Weakness (support)", 1, 200, old, "now"),
            Snapshot(support.title, 2, 201, support.text, "now"),
        ]
    )
    with ReleaseLog(tmp_path, game_build, False) as log:
        changes = compare_wiki(wiki, log, [clean, support, *ambiguous], {"gems"}, create=True)
        assert log.counts["gems"] == {"update": 1, "current": 1, "review": 3}
        [change] = changes["gems"]
        assert change.title == "Find Weakness (support)"
        assert change.text == expected
    problems = (log.directory / "todos.jsonl").read_text(encoding="utf-8").splitlines()
    assert {json.loads(line)["game_id"] for line in problems} == {g.identity[1] for g in ambiguous}
    assert all("Multiple client records" in line for line in problems)


def test_pinned_item_release(
    client: tuple[DataContext, str], tmp_path: Path, game_build: str | None
) -> None:
    context, digest = client
    inventory = build_inventory(context, {"items"}, tmp_path, digest)
    assert not inventory.failures
    pages = inventory.pages["items"]
    items = {p.title: p for p in pages}
    assert len(items) == len(pages) == 1749
    assert sum(p.match_only for p in pages) == 12
    quest_item = items["Ancient Crisis Fragment (quest item)"].key
    current_item = items["Ancient Crisis Fragment"].key
    assert quest_item is not None
    assert quest_item.metadata.endswith("Key1Quest")
    assert current_item is not None
    assert current_item.metadata.endswith("BurningMonolithKey1")
    assert len(inventory.skipped) == 16
    assert any(
        title == "The Shaper's Key" and "Metadata/Items/QuestItems/ShaperKey" in reason
        for topic, title, reason in inventory.skipped
    )
    assert any(
        title == "Metadata/Items/MapFragments/RiteOfTheNamelessFragment"
        and reason == "The client has no item name"
        for topic, title, reason in inventory.skipped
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

    # Match the source by ID, never by the localized or disambiguated title.
    bases = {row["Id"]: row for row in context.rr["BaseItemTypes.dat"]}
    used_mods = set()
    emotions = {}
    for page in pages:
        assert page.key is not None
        row = bases[page.key.metadata]
        fields = article_fields(page.text)
        if "mushrune" in fields.get("tags", "").split(", "):
            assert not page.hold
            emotions[page.title] = fields["description"]
        assert fields["name"] == row["Name"], page.title
        expected_class = {"AtlasCurrency": "MapFragment"}.get(
            row["ItemClass"]["Id"], row["ItemClass"]["Id"]
        )
        if expected_class == "StackableCurrency" and "quest_item" in fields.get("tags", "").split(
            ", "
        ):
            expected_class = "QuestItem"
        assert fields["class_id"] == expected_class, page.title
        if "drop_level" in fields:
            assert int(fields["drop_level"]) == row["DropLevel"], page.title
        implicits = [
            value
            for key, value in fields.items()
            if key.startswith("implicit") and key[8:].isdigit()
        ]
        expected_implicits = [mod["Id"] for mod in row["Implicit_Mods"]]
        if expected_class == "Belt" and not any(
            mod.startswith("BeltImplicitCharmSlots") for mod in expected_implicits
        ):
            expected_implicits.insert(0, "BeltImplicitCharmSlots2")
        assert implicits == expected_implicits, page.title
        used_mods.update(mod["Id"] for mod in row["Implicit_Mods"])
    dependencies = build_inventory(context, {"implicit"}, tmp_path, digest)
    assert not dependencies.failures
    assert not dependencies.skipped
    assert {p.internal_name for p in dependencies.pages["mods"]} == used_mods
    assert len(dependencies.pages["mods"]) == len(used_mods) == 217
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
    assert len(emotions) == 26
    for title, description in emotions.items():
        intro, _, outcomes = description.partition("<br><br>")
        assert intro and outcomes.startswith(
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
        assert fear.count("(12-18)% increased Critical Damage Bonus") == 3
        assert "Diamond" not in fear
        assert "Any Jewel" not in fear
        assert "<br>OR Suffix: {{c|fractured|" in emotions["Potent Liquid Contempt"]
    rings = [p for p in pages if p.title.startswith("Two-Stone Ring (")]
    assert len(rings) == 3
    assert all(p.match_only for p in rings)
    ring = items["Two-Stone Ring (Fire and Cold)"]
    assert article_fields(ring.text)["implicit1"] == "RingImplicitFireColdResistance"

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
    with ReleaseLog(tmp_path, game_build, False) as log:
        changes = compare_wiki(wiki, log, [bow, orb, *rings], {"items"}, create=True)
        assert log.counts["items"] == {"update": 1, "current": 1, "review": 3}
        [change] = changes["items"]
        assert change.title == "Fire and Cold Ring"
        assert change.text == expected
    problems = (log.directory / "todos.jsonl").read_text(encoding="utf-8")
    assert problems.count("No article matches this metadata ID") == 2
    assert "Ambiguous wiki identity" in problems


def check_pages(
    game_build: str,
    tmp_path: Path,
    changed: Draft,
    current: Draft,
    other: Draft,
    namespace: int,
    old: str,
    expected: str,
) -> None:
    """Only one page is eligible. A different game record occupies the third title."""
    wiki = SnapshotWiki(
        [
            Snapshot(changed.title, 1, 21, old, "now", namespace),
            Snapshot(current.title, 2, 22, current.text, "now", namespace),
            Snapshot(other.title, 3, 23, current.text, "now", namespace),
        ]
    )
    topic = changed.topic
    with ReleaseLog(tmp_path, game_build, False) as log:
        changes = compare_wiki(wiki, log, [changed, current, other], {topic}, create=True)
        assert log.counts[topic] == {"update": 1, "current": 1, "review": 1}
        [change] = changes[topic]
        assert change.title == changed.title
        assert change.text == expected
    problem = json.loads((log.directory / "todos.jsonl").read_bytes())
    assert problem["title"] == other.title
    assert "mismatch" in problem["reason"]


@pytest.mark.filterwarnings("ignore::PyPoE.game.formats.translations.DuplicateIdentifierWarning")
@pytest.mark.filterwarnings("ignore::PyPoE.game.formats.translations.PartialTagMatchWarning")
def test_pinned_mod_release(client: tuple[DataContext, str], tmp_path: Path) -> None:
    context, digest = client
    inventory = build_inventory(context, {"mods"}, tmp_path, digest)
    assert not inventory.failures
    mods = {p.internal_name: p for p in inventory.pages["mods"]}
    assert len(mods) == 18697
    assert not {p.title: p.hold for p in mods.values() if p.hold}
    assert sum(bool(p.local_only) for p in mods.values()) == 17
    assert len(inventory.sources["mods"]["placeholder_names"]) == 107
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
    inactive = inventory.sources["mods"]["inactive_ranges"]
    assert len(inactive) == 76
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
        mod["Id"] for base in context.rr["BaseItemTypes.dat"] for mod in base["Implicit_Mods"]
    }
    assert all(not mods[key].local_only for key in implicits)
    for row in context.rr["Mods.dat"]:
        page = mods[row["Id"]]
        fields = ArticleTemplate.read(page.text, "Mod").fields
        assert fields["id"] == row["Id"]
        if row["Name"] == "TBD":
            assert "name" not in fields
        assert bool(page.local_only) == ("[DNT-UNUSED]" in page.text)
        assert int(fields["required_level"]) == row["Level"]
        assert int(fields.get("max_level", 100)) == row["MaxLevel"]
        assert bool(fields.get("domain_name")) == (int(row["Domain"]) >= 29)
        declared = [stat["Id"] for stat in row["ModType"]["Stat"]]
        assert [fields[f"stat{i}_id"] for i in range(1, len(declared) + 1)] == declared
        for i in range(1, 9):
            stat = row[f"Stat{i}"]
            low, high = row[f"Stat{i}Min"], row[f"Stat{i}Max"]
            if stat is None:
                assert f"stat{i}_id" not in fields
                if low or high:
                    assert i > len(declared)
                    assert inactive[row["Id"]][f"Stat{i}"] == (low, high)
                continue
            assert fields[f"stat{i}_id"] == stat["Id"], page.title
            assert int(fields[f"stat{i}_min"]) == low, page.title
            assert int(fields[f"stat{i}_max"]) == high, page.title
        weights = list(zip(row["SpawnWeight_Tags"], row["SpawnWeight_Values"], strict=True))
        for n, (tag, value) in enumerate(weights, 1):
            assert fields[f"spawn_weight{n}_tag"] == tag["Id"], page.title
            assert int(fields[f"spawn_weight{n}_value"]) == value, page.title
        assert f"spawn_weight{len(weights) + 1}_tag" not in fields
    for name, label in (
        ("Amulets_", "Amulets"),
        ("Claws", "Claws"),
        ("OneHandMace", "One Hand Maces"),
        ("Shields", "Shields"),
        ("Jewels_", "Jewels"),
    ):
        assert f"5 additional Rare {label} (Hidden)" in mods[f"DarkshrineDrop5Rare{name}"].text
    assert "&lt;random item class&gt;" in mods["UniqueMapBossDropsExtraItemsOfClass"].text
    wagers = {r["HASH16"]: r["DisplayText"] for r in context.rr["UltimatumWagerTypes.dat"]}
    wager_mods = [
        row
        for row in context.rr["Mods.dat"]
        if row["Stat1"] and row["Stat1"]["Id"] == "ultimatum_wager_type_hash"
    ]
    assert len(wager_mods) == 20
    for row in wager_mods:
        assert row["Stat1Min"] == row["Stat1Max"]
        assert wagers[row["Stat1Min"] & 0xFFFF] in mods[row["Id"]].text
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
        context.patch.value,
        tmp_path,
        strength,
        mods["ExpeditionMonsterModRuneFire"],
        mods["Strength2"],
        10004,
        old,
        expected,
    )


def test_missing_item_modifiers_are_create_only(
    client: tuple[DataContext, str],
    tmp_path: Path,
    game_build: str | None,
    exporter_cli: ExporterCli,
) -> None:
    context, digest = client
    pages = build_inventory(context, {"implicit"}, tmp_path, digest).pages["mods"]
    present, missing, *rest = pages
    chosen = build_inventory(
        context, {"implicit"}, tmp_path, digest, targets={"mods": {missing.identity[1]}}
    )
    assert chosen.pages["mods"] == [missing]
    assert not chosen.failures
    snapshot = tmp_path / "articles.jsonl"
    # An obsolete but correctly identified page must never appear in the repair plan.
    old = Snapshot(present.title, 1, 21, "{{Mod|id=" + present.identity[1] + "}}", "now", 10004)
    snapshot.write_text(
        "".join(
            json.dumps(asdict(p)) + "\n"
            for p in [old, *(Snapshot(d.title, 0, 0, "", "now", 10004) for d in [missing, *rest])]
        )
    )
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
    report = json.loads(preview.report.read_bytes())
    assert report["scope"] == "implicit"
    assert report["counts"]["mods"] == {"present": 1, "create": 1 + len(rest)}
    plan = preview.directory / "plan.jsonl"
    rows = [json.loads(line) for line in plan.read_bytes().splitlines()]
    assert all(r["page_id"] == 0 and not r["before"] for r in rows)
    assert {r["title"] for r in rows} == {p.title for p in [missing, *rest]}
    assert exporter_cli(*preview.argv, "--topic", "mod").returncode != 0
    update = tmp_path / "update.jsonl"
    update.write_text(json.dumps(dict(rows[0], page_id=1, revision=21, before=old.text)) + "\n")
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


def test_pinned_passive_release(client: tuple[DataContext, str], tmp_path: Path) -> None:
    context, digest = client
    inventory = build_inventory(context, {"passives"}, tmp_path, digest)
    assert not inventory.failures
    nodes = {p.internal_name: p for p in inventory.pages["passives"]}
    assert len(nodes) == 9569
    assert ("passives", "aftershock4", "Missing passive ID or name") in inventory.skipped
    for row in context.rr["PassiveSkills.dat"]:
        if not (page := nodes.get(row["Id"])):
            continue
        fields = ArticleTemplate.read(page.text, "Passive skill").fields
        for i, stat in enumerate(row["Stats"], 1):
            assert fields[f"stat{i}_id"] == stat["Id"], page.title
            assert int(fields[f"stat{i}_value"]) == row[f"Stat{i}Value"], page.title
        for i in range(len(row["Stats"]) + 1, 8):
            if row[f"Stat{i}Value"]:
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
        context.patch.value, tmp_path, divine, alternate, nodes["attributes2"], 10002, old, expected
    )


def test_pinned_area_release(client: tuple[DataContext, str], tmp_path: Path) -> None:
    context, digest = client
    inventory = build_inventory(context, {"areas"}, tmp_path, digest)
    assert not inventory.failures
    areas = {p.internal_name: p for p in inventory.pages["areas"]}
    assert len(areas) == 525
    assert "GallowsLoginFilming" not in areas
    assert ("areas", "G2_11", "Unverified or disabled area") in inventory.skipped
    for row in context.rr["WorldAreas.dat"]:
        if not (page := areas.get(row["Id"])):
            continue
        fields = ArticleTemplate.read(page.text, "Area").fields
        assert fields["name"] == row["Name"]
        assert int(fields["act"]) == row["Act"]
        assert int(fields.get("area_level", 0)) == row["AreaLevel"]
        assert (fields.get("has_waypoint") == "True") == row["HasWaypoint"]
        connections = list(dict.fromkeys(target["Id"] for target in row["Connections"]))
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
        context.patch.value, tmp_path, vale, areas["G2_3"], areas["G2_3a"], 10012, old, expected
    )


def test_pinned_ascendancy_release(client: tuple[DataContext, str], tmp_path: Path) -> None:
    context, digest = client
    inventory = build_inventory(context, {"ascendancies"}, tmp_path, digest)
    assert not inventory.failures
    classes = {p.internal_name: p for p in inventory.pages["ascendancies"]}
    assert len(classes) == 27
    assert "Ranger2" not in classes
    for row in context.rr["Ascendancy.dat"]:
        if row["Disabled"] or row["Name"].startswith("[DNT"):
            assert row["Id"] not in classes
            continue
        fields = ArticleTemplate.read(classes[row["Id"]].text, "Ascendancy class").fields
        assert fields["name"] == row["Name"]
        assert fields["flavour_text"][2:-2].split("<br>") == [
            line.strip() for line in row["FlavourText"].strip().splitlines()
        ]
    deadeye = classes["Ranger1"]
    assert deadeye.title == "Deadeye"
    assert "|name = Deadeye" in deadeye.text
    shaman = classes["Druid2"]
    assert "too long.<br>You are vengeance incarnate.''" in shaman.text
    expected = "Introduction.\n" + deadeye.text + "\n== Strategy ==\nEditor's notes."
    old = expected.replace("name = Deadeye", "name = Ranger1")
    check_pages(
        context.patch.value, tmp_path, deadeye, shaman, classes["Ranger3"], 0, old, expected
    )


@pytest.fixture(scope="module")
def modules(
    client: tuple[DataContext, str], tmp_path_factory: pytest.TempPathFactory
) -> dict[str, Draft]:
    context, digest = client
    inventory = build_inventory(context, {"modules"}, tmp_path_factory.mktemp("modules"), digest)
    assert not inventory.failures
    assert len(inventory.skipped) == 40
    assert (
        "modules",
        "G3-whiptonguechimeral",
        "Missing monster in pack entry 109",
    ) in inventory.skipped
    assert ("modules", "IceFragment", "Keyword link has no matching client ID") in inventory.skipped
    return {p.title: p for p in inventory.pages["modules"]}


def test_pinned_module_release(
    modules: dict[str, Draft], tmp_path: Path, game_build: str | None
) -> None:
    assert len(modules) == 13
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
    with ReleaseLog(tmp_path, game_build, False) as log:
        compare_wiki(wiki, log, [packs, tags, icons], {"modules"}, create=True)
        assert log.counts["modules"] == {"review": 2, "current": 1}
    assert not (log.directory / "plan.jsonl").read_bytes()
    [draft] = (log.directory / "modules").glob("*.lua")
    assert draft.read_text(encoding="utf-8") == packs.text
    changed, blocked = map(json.loads, (log.directory / "todos.jsonl").read_bytes().splitlines())
    assert "boss_chance = 20," in changed["diff"]
    assert "boss_chance = 33," in changed["diff"]
    assert "direct Scribunto" in blocked["reason"]


def test_pinned_module_cli_matches_inventory(
    modules: dict[str, Draft],
    exporter_cli: ExporterCli,
    tmp_path: Path,
    poe_path: str,
    lua: str,
    game_build: str | None,
) -> None:
    drafts = []
    for name in module_names(2):
        request = bulk_export(
            "module",
            game=2,
            data_dir=poe_path,
            patch=game_build,
            language="English",
            format="lua",
            module=name,
            output_dir=tmp_path / name,
        )
        result = exporter_cli(*request.argv)
        assert result.returncode == 0, result.stderr
        drafts.extend(request.directory.glob("*.lua"))
    assert sorted(p.read_text(encoding="utf-8").strip() for p in drafts) == sorted(
        p.text for p in modules.values()
    )
    subprocess.run(
        [lua, Path(__file__).with_name("wiki_modules.lua"), *drafts], check=True, timeout=15
    )


@pytest.fixture(scope="module")
def catalog(
    client: tuple[DataContext, str], tmp_path_factory: pytest.TempPathFactory
) -> tuple[Path, Inventory]:
    context, digest = client
    directory = tmp_path_factory.mktemp("catalog")
    return directory, build_inventory(context, {"data"}, directory, digest)


def test_map_pin_passive_choices(client: tuple[DataContext, str], game_build: str | None) -> None:
    if game_build != "1.0.0.5.2":
        pytest.skip("This client predates map pin passive conditions")
    pins = {row["Id"]: row for row in client[0].table("MapPins")}
    assert len(pins) == 803
    choices = [f"QuestFlagRewardPassiveSnakeLadyPotionUsed{i}" for i in range(1, 4)]
    assert [s["Id"] for s in pins["G3_4_DenOfSnakes"]["ExcludedPassiveSkills"]] == choices
    for i, choice in enumerate(choices, 1):
        pin = pins[f"G3_4_DenOfSnakesDoneReward{i}"]
        assert [s["Id"] for s in pin["RequiredPassiveSkills"]] == [choice]
        assert not pin["ExcludedPassiveSkills"]


def test_pinned_table_inventory(
    catalog: tuple[Path, Inventory],
    game_build: str | None,
    client: tuple[DataContext, str],
) -> None:
    directory, inventory = catalog
    data = inventory.catalog
    report = json.loads((directory / "tables.json").read_bytes())
    assert Counter(row["status"] for row in report.values()) == {
        "ready": 1107,
        "absent": 302,
    }
    assert {name for _, name, reason in inventory.failures if reason} == data.failures
    assert not data.failures
    materials = 476100 if game_build == "1.0.0.5.2" else 475872
    assert report["mat_table"]["count"] == materials
    assert report["languages"]["count"] == 13
    assert sum(r.get("layout") == "empty" for r in report.values()) == 9
    assert len(inventory.skipped) == 18
    assert report["HeistDoors"]["unindexed"] == {"CounterThaumaturgeDoorIn": [9, 10]}
    assert report["Incursion2RoomPerLevel"]["unindexed"] == {"": [0, 69, 70]}
    checked = CatalogRelease(data, {}, game_build, client[1])
    assert checked.text == (directory / "catalog.lua").read_text()
    assert read_manifest(checked.text) == data.tables
    assert len(data.shards) == (2131 if game_build == "1.0.0.5.2" else 2130)
    assert sum(t.count for t in data.tables.values()) == PINNED_ROWS[game_build] + 13 + materials
    for digest, path in data.shards.items():
        payload = path.read_bytes()
        assert len(payload) <= PAGE_BYTES
        assert sha256(payload).hexdigest() == digest


def _wire_value(value: object) -> str:
    """Independent, typed comparison format, not a second Lua source generator."""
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
    return "[" + "".join(map(_wire_value, value)) + "]"


def test_pinned_table_reader(
    catalog: tuple[Path, Inventory],
    client: tuple[DataContext, str],
    lua: str,
    tmp_path: Path,
) -> None:
    directory, inventory = catalog
    context, _ = client
    report = json.loads((directory / "tables.json").read_bytes())
    # Compare by physical row, including empty and duplicate keys. Stream one
    # table at a time; the Python and Lua processes need not share memory.
    expected = tmp_path / "rows.bin"
    with expected.open("wb") as stream:
        for name in sorted(inventory.catalog.tables):
            info = report[name]
            path = info["path"]
            raw = context.file_system.get_file(path)
            assert sha256(raw).hexdigest() == info["sha256"], name
            stream.write((name + "\n").encode())
            if info.get("layout") == "empty":
                assert raw == bytes(4) + DAT_FILE_MAGIC_NUMBER
                stream.write(b"[]")
                continue
            if name == "mat_table":
                fields = list(MAT_SPEC.fields)
                records = read_mat_table(raw)
                # Independently re-encode both sections and the flat payload.
                pairs, spans, words = bytearray(), bytearray(), bytearray()
                for section, key, value, offset, values in records:
                    if section == 1:
                        assert not spans
                        assert offset is None
                        assert values is None
                        pairs.extend(struct.pack("<QQ", key, value))
                    else:
                        assert section == 2
                        assert value is None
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
            assert len(records) == info["count"], name
            if name != "mat_table":
                assert len(records) == int.from_bytes(raw[:4], "little"), name
            stream.write(_wire_value(fields).encode())
            for row in records:
                stream.write("".join(map(_wire_value, row)).encode())
            del records
    reader = Path(__file__).resolve().parents[2] / "PyPoE/wiki/poe2/site/PyPoE.lua"
    subprocess.run(
        [lua, Path(__file__).with_name("wiki_tables.lua"), reader, directory, expected],
        check=True,
        timeout=120,
    )


def test_pinned_table_preview_keeps_reports_and_proposes_no_rewrites(
    catalog: tuple[Path, Inventory],
    exporter_cli: ExporterCli,
    tmp_path: Path,
    poe_path: str,
    game_build: str | None,
) -> None:
    directory, inventory = catalog
    data = inventory.catalog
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
    report = json.loads(request.report.read_bytes())
    assert report["completed"]
    assert report["counts"]["data"] == {
        "current": 2131,
        "review": 18,
    }
    assert not (request.directory / "plan.jsonl").read_bytes()
    for filename in ("tables.json", "catalog.lua"):
        assert (request.directory / filename).read_bytes() == (directory / filename).read_bytes()
