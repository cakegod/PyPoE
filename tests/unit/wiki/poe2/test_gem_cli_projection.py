"""Follow a multi-effect gem from keyed client rows through export and audit."""

import hashlib
import json
from functools import partial
from io import BytesIO
from types import SimpleNamespace

import mwparserfromhell
import pytest
from PIL import Image

from PyPoE.cli.commands import gem_audit, gem_package
from PyPoE.cli.contract import bulk_export, gem_export
from PyPoE.game.constants.poe2 import GEM_STYLES
from PyPoE.game.schemas import load_for_poe2_patch
from PyPoE.game.source.builds import DEFAULT_BUILD
from PyPoE.game.storage.bundle import Index
from PyPoE.wiki.poe2 import items
from PyPoE.wiki.poe2.article import article_fields
from PyPoE.wiki.poe2.gems.infobox import gem_table_rows
from PyPoE.wiki.poe2.parser import DataContext

BASE_ID = "Metadata/Items/Gems/SkillGemPrism"


def _effect(name, description, cast, path, stat_set):
    return {
        "Id": name + "Player",
        "IsSupport": False,
        "ActiveSkill": {
            "Id": name,
            "DisplayedName": name,
            "Icon_DDSFile": f"Art/{name}.dds",
            "Description": description,
            "StatDescription": path,
            "WeaponRequirements": None,
        },
        "CastTime": cast,
        "CostTypes": [{"Id": "Mana"}, {"Id": "Life"}],
        "StatSet": stat_set,
        "AdditionalStatSets": [],
    }


def _timing(effect, level, mana, life):
    return {
        "GrantedEffect": effect,
        "Level": level,
        "CostAmounts": [mana, life],
        "CostMultiplier": 0,
        "StoredUses": 0,
        "Cooldown": 0,
        "VaalSouls": 0,
        "VaalStoredUses": 0,
        "SoulGainPreventionDuration": 0,
        "AttackSpeedMultiplier": 0,
        "Reservation": 0,
        "AttackTime": 0,
    }


def _add_prism_variants(
    rr,
    *,
    vaal=False,
    cold_style=GEM_STYLES.UNUSED_1,
    hot_style=GEM_STYLES.DEFAULT,
    base_name="Prism",
):
    stats = rr.add(
        "GrantedEffectStatSets.dat64",
        *(
            {
                "Id": name,
                "ConstantStats": [],
                "ConstantStatsValues": [],
                "ImplicitStats": [],
                "IgnoredStats": [],
            }
            for name in ("HotStats", "ColdStats", "PulseStats")
        ),
    )
    hot, cold, pulse = rr.add(
        "GrantedEffects.dat64",
        _effect("HotPrism", "A rushing flame.", 650, "hot.csd", stats[0]),
        _effect("ColdPrism", "A sheet of frost.", 950, "cold.csd", stats[1]),
        _effect("Pulse", "Creates a pulse.", 1000, "pulse.csd", stats[2]),
    )
    variants = rr.add(
        "GemEffects.dat64",
        *(
            {
                "Id": key,
                "Name": name,
                "GrantedEffect": effect,
                "ItemColor": style,
                "AdditionalGrantedEffects": extra,
                "GemTags": [],
                "SupportText": "",
            }
            for key, name, effect, extra, style in (
                ("PrismCold", "Cold Prism", cold, [], cold_style),
                ("PrismHot", "", hot, [pulse], hot_style),
            )
        ),
    )
    rr.add(
        "BaseItemTypes.dat64",
        {"Id": "Metadata/Other", "Name": "Other", "ItemClass": {"Id": "QuestItem"}},
        {
            "Id": BASE_ID,
            "Name": base_name,
            "ItemClass": {"Id": "Active Skill Gem"},
            "Width": 1,
            "Height": 1,
            "DropLevel": 1,
            "InheritsFrom": "Metadata/Gem",
            "Tags": [],
            "Implicit_Mods": [],
        },
    )
    (xp,) = rr.add("ItemExperienceTypes.dat64", {"Id": "PrismProgression"})
    rr.add(
        "SkillGems.dat64",
        {
            "BaseItemType": 1,
            "GemEffects": list(variants),
            "ItemExperienceType": xp,
            "CraftingLevel": 2,
            "GemType": 0,
            "IsVaalVariant": vaal,
            "StrengthRequirementPercent": 0,
            "DexterityRequirementPercent": 0,
            "IntelligenceRequirementPercent": 100,
        },
    )
    return hot, cold, pulse, xp


def _add_progression(rr, hot, cold, pulse, xp):
    # Each source deliberately has a different order. Level 5 has stats but no timing.
    rr.add(
        "ItemExperiencePerLevel.dat64",
        *(
            {"ItemExperienceType": xp, "ItemCurrentLevel": n, "Level": req}
            for n, req in [(2, 13), (3, 21), (1, 0)]
        ),
    )
    rr.add(
        "GrantedEffectsPerLevel.dat64",
        _timing(hot, 3, 16, 9),
        _timing(cold, 2, 9, 2),
        _timing(hot, 1, 0, 3),
        _timing(cold, 3, 13, 4),
        _timing(hot, 2, 11, 7),
        _timing(cold, 1, 5, 1),
    )
    rr.add(
        "GrantedEffectStatSetsPerLevel.dat64",
        *(
            {
                "StatSet": effect["StatSet"],
                "GemLevel": level,
                "BaseMultiplier": 0,
                "AttackCritChance": 0,
                "SpellCritChance": 0,
                "FloatStats": [{"Id": "test_prism_power"}],
                "BaseResolvedValues": [power],
                "AdditionalStats": [],
                "AdditionalStatsValues": [],
            }
            for effect, levels in (
                (hot, [(2, 12), (5, 60), (1, 9), (3, 16)]),
                (cold, [(3, 55), (1, 21), (2, 34)]),
                (pulse, [(3, 4), (2, 2)]),
            )
            for level, power in levels
        ),
    )
    rr.add(
        "GrantedEffectQualityStats.dat64",
        {
            "GrantedEffect": hot,
            "Stats": [{"Id": "test_prism_quality"}],
            "StatsValuesPermille": [250],
            "AltStats": [{"Id": "test_prism_alt_quality"}],
            "AltStatValuesPermille": [500],
        },
        {
            "GrantedEffect": pulse,
            "Stats": [{"Id": "test_secondary_quality"}],
            "StatsValuesPermille": [100],
            "AltStats": [],
            "AltStatValuesPermille": [],
        },
    )


@pytest.fixture
def build_prism_client(tmp_path, monkeypatch, dat_tables):
    client = tmp_path / "synthetic-client"
    descriptions = client / "Data" / "StatDescriptions"
    descriptions.mkdir(parents=True)
    for name in ("hot", "cold", "pulse"):
        text = f'description\n 1 test_prism_power\n 1\n # "{name} power {{0}}"\n'
        if name == "pulse":
            text += (
                'description\n 1 test_secondary_quality\n 1\n # gem_quality "{0}% pulse speed"\n'
            )
        if name == "hot":
            text += (
                'description\n 1 test_prism_quality\n 1\n # gem_quality "{0}% bonus damage"\n'
                'description\n 1 test_prism_alt_quality\n 1\n # "{0}% bonus pulse damage"\n'
            )
        (descriptions / f"{name}.csd").write_text(text, encoding="utf-16")
    (client / "Metadata").mkdir()
    (client / "Metadata" / "Gem.it").write_text('version 1\nextends "nothing"\n', encoding="utf-16")

    # Stub only the binary DAT/archive boundary; keep the actual builder, translations and codecs.
    for command in (gem_package, gem_audit):
        monkeypatch.setattr(command, "pinned_index_sha256", lambda *_: "a" * 64)

    def build(**styles):
        rr = dat_tables(load_for_poe2_patch(DEFAULT_BUILD))
        _add_progression(rr, *_add_prism_variants(rr, **styles))
        monkeypatch.setattr(DataContext, "relational_reader", lambda *_args, **_kwargs: rr)
        return client

    return build


@pytest.fixture
def prism_client(build_prism_client):
    return build_prism_client()


def _pages(text):
    templates = mwparserfromhell.parse(text).filter_templates(recursive=False)
    pages = [article_fields(str(template)) for template in templates]
    by_variant = {fields["gem_effect_id"]: fields for fields in pages}
    assert len(by_variant) == len(pages), "duplicate emitted gem variant"
    return by_variant


def _row_values(page, field):
    return [
        (int(level), value)
        for level, name, value in gem_table_rows("gem_levels", page["gem_levels"])[1:]
        if name == field
    ]


def test_bulk_drafts_keep_both_variants_and_the_audit(exporter_cli, prism_client, tmp_path):
    request = bulk_export(
        "gem",
        game=2,
        patch=DEFAULT_BUILD.value,
        language="English",
        data_dir=prism_client,
        output_dir=tmp_path / "gem drafts",
    )
    result = exporter_cli(*request.argv)
    assert result.returncode == 0, result.stderr
    drafts = sorted(request.directory.glob("*.wiki"))
    assert len(drafts) == 2
    audit = json.loads((request.directory / "gems.json").read_bytes())
    assert audit["build"] == DEFAULT_BUILD.value and len(audit["records"]) == 2
    one = exporter_cli(
        "gem", "export", "--data-dir", prism_client, "--patch", DEFAULT_BUILD.value, "Prism"
    )
    assert _pages("\n".join(p.read_text(encoding="utf-8") for p in drafts)) == _pages(one.stdout)
    drafts[0].write_text("Editor changes", encoding="utf-8")
    assert exporter_cli(*request.argv).returncode
    assert drafts[0].read_text(encoding="utf-8") == "Editor changes"


def test_legacy_drafts_match_one_variant_and_the_whole_inventory(
    exporter_cli, prism_client, tmp_path
):
    source = {"data_dir": prism_client, "language": "English", "patch": DEFAULT_BUILD.value}
    request = bulk_export("gem", game=2, output_dir=tmp_path / "old", format="legacy", **source)
    result = exporter_cli(*request.argv)
    assert result.returncode == 0, result.stderr
    drafts = sorted(request.directory.glob("*.wiki"))
    assert len(drafts) == 2 and all("review" in p.name for p in drafts)
    audit = json.loads((request.directory / "gems.json").read_bytes())
    assert audit["legacy"]["saved"] == 2 and not audit["legacy"]["withheld"]
    assert len(audit["legacy"]["ranges_starting_at_one"]) == 2
    pages = _pages("\n".join(p.read_text(encoding="utf-8") for p in drafts))
    hot = pages["PrismHot"]
    assert "gem_format" not in hot and not any(k.startswith("skill_section") for k in hot)
    assert [hot[f"level{i}"] for i in (1, 2, 3)] == ["True"] * 3
    assert [hot[f"level{i}_cost_amounts"] for i in (1, 2, 3)] == ["0,3", "11,7", "16,9"]
    assert hot["level1_level_requirement"] == "0"
    assert hot["quality_type1_stat1_id"] == "test_prism_quality"
    assert hot["quality_type1_stat1_value"] == "250"
    assert "hot power (12-16)" in hot["stat_text"]
    assert "Creates a pulse.<br>pulse power (2-4)" in hot["stat_text"]
    export = partial(
        gem_export, data_dir=prism_client, language="English", patch=DEFAULT_BUILD.value
    )
    single = export(gem_id=BASE_ID, effect="HotPrismPlayer", legacy=True)
    selected = exporter_cli(*single.argv)
    assert selected.returncode == 0 and "gem_min_level" in selected.stderr
    assert _pages(selected.stdout) == {"PrismHot": hot}
    compact = exporter_cli(*export("Prism").argv)
    assert _pages(compact.stdout)["PrismHot"]["gem_format"] == "3"


def test_legacy_bulk_withholds_fixed_levels_and_keeps_audited_variants(
    exporter_cli, prism_client, tmp_path, monkeypatch
):
    from PyPoE.cli import release_inventory

    original = release_inventory.project_gems

    def fixed_variant(*args, **kwargs):
        build = original(*args, **kwargs)
        build.text[BASE_ID, "PrismCold"] = (
            "{{Item|gem_format=3|gem_fixed_level=14|gem_level_count=1}}"
        )
        return build

    monkeypatch.setattr(release_inventory, "project_gems", fixed_variant)
    output = tmp_path / "legacy"
    result = exporter_cli(
        "gem",
        "export",
        "--offline",
        "--data-dir",
        prism_client,
        "--patch",
        DEFAULT_BUILD.value,
        "--legacy",
        "--all",
        "--output-dir",
        output,
    )
    assert result.returncode == 1
    [good] = output.glob("*.wiki")
    assert set(_pages(good.read_text())) == {"PrismHot"}
    report = json.loads((output / "gems.json").read_bytes())
    assert len(report["records"]) == 2 and report["legacy"]["saved"] == 1
    [omitted] = report["legacy"]["withheld"]
    assert omitted["id"] == BASE_ID + "#PrismCold" and "level 14" in omitted["reason"]


@pytest.mark.parametrize(
    "options",
    [
        ("--all",),
        ("--all", "--output-dir", "folder", "--effect", "Prism"),
        ("--output-dir", "folder", "Prism"),
        ("--all", "-o", "file"),
        ("--all", "--output-dir", "folder", "Prism"),
    ],
)
def test_bulk_drafts_require_a_new_directory_and_no_other_selectors(exporter_cli, options):
    assert exporter_cli("gem", "export", *options).returncode == 2


def test_export_routes_variants_by_identity_and_progression_by_level(exporter_cli, prism_client):
    args = ("gem", "export", "--data-dir", prism_client, "--patch", DEFAULT_BUILD.value)
    result = exporter_cli(*args, "Prism")
    assert result.returncode == 0, result.stderr
    export = partial(
        gem_export, data_dir=prism_client, language="English", patch=DEFAULT_BUILD.value
    )
    assert exporter_cli(*export("Prism").argv) == result
    pages = _pages(result.stdout)
    assert set(pages) == {"PrismHot", "PrismCold"}

    hot, cold = pages["PrismHot"], pages["PrismCold"]
    assert (hot["name"], hot["metadata_id"], hot["skill_id"], hot["cast_time"]) == (
        "Prism",
        BASE_ID,
        "HotPrismPlayer",
        "0.65",
    )
    assert (cold["name"], cold["base_item_id"], cold["skill_id"], cold["cast_time"]) == (
        "Cold Prism",
        BASE_ID,
        "ColdPrismPlayer",
        "0.95",
    )
    assert hot["additional_skill_ids"] == "PulsePlayer"
    assert "additional_skill_ids" not in cold
    assert hot["skill_section1_text"] == "hot power (12-16)"
    assert [line.strip() for line in hot["skill_section2_text"].splitlines()] == [
        "Creates a pulse.",
        "pulse power (2-4)",
    ]
    assert cold["skill_section1_text"] == "cold power (34-55)"
    assert "skill_section2_text" not in cold
    assert gem_table_rows("gem_quality_stats", hot["gem_quality_stats"])[1:] == [
        ["1", "1", "250", "test_prism_quality"]
    ]
    assert [float(value) for value in hot["quality_type1_breakpoints"].split(",")] == [4]
    assert "(0-2)% pulse speed" in hot["quality_type1_stat_text"]
    assert "(0-5)% bonus damage" in hot["quality_type1_stat_text"]
    assert "(0-10)% bonus pulse damage" in hot["quality_type1_stat_text"]
    assert "gem_quality_stats" not in cold and "quality_type1_stat_text" not in cold
    for page in (hot, cold):
        assert page["gem_min_level"] == "2"
        assert page["gem_level_count"] == "3"
        assert _row_values(page, "level_requirement") == [(1, "0"), (2, "13"), (3, "21")]
    assert _row_values(hot, "cost_amounts") == [(1, "0,3"), (2, "11,7"), (3, "16,9")]
    assert _row_values(cold, "cost_amounts") == [(1, "5,1"), (2, "9,2"), (3, "13,4")]

    for query, options, expected in (
        ("Cold Prism", (), {"PrismCold": cold}),
        (BASE_ID, ("--effect", "HotPrismPlayer"), {"PrismHot": hot}),
    ):
        selected = exporter_cli(*args, *(["--id"] if query == BASE_ID else []), query, *options)
        assert selected.returncode == 0, selected.stderr
        assert _pages(selected.stdout) == expected
        request = (
            export(gem_id=BASE_ID, effect="HotPrismPlayer") if query == BASE_ID else export(query)
        )
        assert exporter_cli(*request.argv) == selected

    wrong = exporter_cli(*export("Prism", effect="PrismHot").argv)
    assert wrong.returncode == 1 and not wrong.stdout and "PrismHot" in wrong.stderr


@pytest.mark.parametrize("effect", ["", " \t"])
@pytest.mark.parametrize("action", ["export", "package"])
def test_empty_effect_does_not_expand_to_every_variant(
    exporter_cli, prism_client, action, effect, tmp_path
):
    target = tmp_path / "draft"
    destination = "--output-dir" if action == "package" else "-o"
    result = exporter_cli(
        "gem",
        action,
        "Prism",
        "--data-dir",
        prism_client,
        "--patch",
        DEFAULT_BUILD.value,
        "--effect",
        effect,
        destination,
        target,
    )
    assert result.returncode == 2 and not result.stdout
    assert "--effect" in result.stderr and "non-blank" in result.stderr
    assert not target.exists()


def test_package_keeps_primary_and_secondary_icons_when_a_bound_name_is_normalized(
    exporter_cli, build_prism_client, tmp_path, monkeypatch
):
    client = build_prism_client(base_name="Prism: {0}")
    out = tmp_path / "package"
    texture = BytesIO()
    Image.new("RGBA", (4, 4), "red").save(texture, format="DDS")

    def lookup(_, path):
        if path not in {"Art/HotPrism.dds", "Art/ColdPrism.dds", "Art/Pulse.dds"}:
            raise FileNotFoundError(path)
        return SimpleNamespace(bundle=SimpleNamespace(contents=b""), get_file=texture.getvalue)

    monkeypatch.setattr(Index, "read_local", lambda *_: None)
    monkeypatch.setattr(Index, "get_file_record", lookup)
    result = exporter_cli(
        "gem",
        "package",
        "Prism",
        "--data-dir",
        client,
        "--patch",
        DEFAULT_BUILD.value,
        "--output-dir",
        out,
    )
    assert result.returncode == 0, result.stderr
    variants = json.loads((out / "manifest.json").read_bytes())["variants"]
    icons = {
        row["infobox"]: [(art["effect"], art["game_path"]) for art in row["images"]]
        for row in variants
    }
    assert icons == {
        "Prism.wiki": [("HotPrismPlayer", "Art/HotPrism.dds"), ("PulsePlayer", "Art/Pulse.dds")],
        "Cold Prism.wiki": [("ColdPrismPlayer", "Art/ColdPrism.dds")],
    }
    assert all((out / art["file"]).is_file() for row in variants for art in row["images"])
    hot = _pages((out / "Prism.wiki").read_text(encoding="utf-8"))["PrismHot"]
    assert hot["skill_icon"] == "Prism"


@pytest.mark.parametrize(
    ("styles", "expected"),
    [
        pytest.param({}, {"PrismHot", "PrismCold"}, id="regular-includes-other-colours"),
        pytest.param({"vaal": True}, {"PrismHot"}, id="vaal-unnamed-only"),
        pytest.param(
            {"vaal": True, "cold_style": GEM_STYLES.DEFAULT, "hot_style": GEM_STYLES.UNUSED_2},
            {"PrismCold"},
            id="vaal-named-only",
        ),
        pytest.param({"vaal": True, "hot_style": GEM_STYLES.UNUSED_2}, set(), id="vaal-no-draft"),
    ],
)
def test_discovery_only_offers_renderable_gems(exporter_cli, build_prism_client, styles, expected):
    client = build_prism_client(**styles)
    args = ("--data-dir", client, "--patch", DEFAULT_BUILD.value)
    result = exporter_cli("gem", "find", *args)
    if not expected:
        assert result.returncode == 1 and "No gem names available" in result.stderr
        assert not result.stdout
        return

    names = ["Cold Prism", "Prism"] if "PrismCold" in expected else ["Prism"]
    assert result.returncode == 0 and result.stdout.splitlines() == names
    for name in names:
        draft = exporter_cli("gem", "export", name, *args)
        assert draft.returncode == 0, draft.stderr
        assert set(_pages(draft.stdout)) == (expected if name == "Prism" else {"PrismCold"})
    if "PrismCold" not in expected:
        target = client / "draft.wiki"
        target.write_text("manual edits")
        for query in (("Cold Prism",), ("--id", BASE_ID, "--effect", "ColdPrismPlayer")):
            rejected = exporter_cli("gem", "export", *query, *args, "-o", target)
            assert rejected.returncode == 1 and "No matching PoE 2 gem" in rejected.stderr
            assert query[-1] in rejected.stderr and not rejected.stdout
            assert target.read_text() == "manual edits"


def test_gem_check_rejects_a_filtered_baseline_that_would_hide_a_removed_variant(
    exporter_cli, build_prism_client, tmp_path
):
    client = build_prism_client(vaal=True, cold_style=GEM_STYLES.DEFAULT)
    check = (
        "gem",
        "check",
        "--data-dir",
        client,
        "--patch",
        DEFAULT_BUILD.value,
        "--format",
        "json",
    )
    baseline = tmp_path / "reviewed.json"
    assert exporter_cli(*check, "-o", baseline).returncode == 0
    report = json.loads(baseline.read_bytes())
    assert report["counts"] == {"checked": 1, "review": 1}

    build_prism_client(vaal=True)  # Only the hot variant still renders.
    candidate = tmp_path / "candidate.json"
    compare = (*check, "--baseline", baseline, "--fail-on-change", "-o", candidate)
    assert exporter_cli(*compare).returncode == 1
    saved = candidate.read_bytes()
    diff = json.loads(saved)["comparison"]
    assert [row["variant"] for row in diff["removed"]] == ["PrismCold"]
    assert not diff["added"] and not diff["changed"]

    # A review-only extract still claims it contains the checked variant.
    report["records"] = [row for row in report["records"] if row["status"] == "review"]
    baseline.write_text(json.dumps(report), encoding="utf-8")
    rejected = exporter_cli(*compare)
    assert rejected.returncode == 1 and "baseline counts" in rejected.stderr
    assert candidate.read_bytes() == saved


def test_audit_catches_validly_encoded_values_from_the_wrong_effect(
    exporter_cli, prism_client, monkeypatch
):
    def audit(status, counts):
        result = exporter_cli(
            "gem",
            "check",
            "--data-dir",
            prism_client,
            "--patch",
            DEFAULT_BUILD.value,
            "--format",
            "json",
            "-o",
            "-",
        )
        assert result.returncode == status, result.stdout + result.stderr
        report = json.loads(result.stdout)
        assert report["counts"] == counts
        return {record["variant"]: record for record in report["records"]}

    records = audit(0, {"review": 1, "checked": 1})
    assert records["PrismHot"]["findings"] == [
        {"severity": "review", "check": "unprojected_primary_levels", "levels": [5]}
    ]
    cold = records["PrismCold"]
    cost = "gem_levels[2].cost_amounts"
    assert cold["findings"] == []
    assert cold["fields"][cost] == "9,2"
    assert records["PrismHot"]["fields"][cost] == "11,7"

    pack = items.compact_gem

    def crosswire(fields):
        if fields["gem_effect_id"] == "PrismHot":
            fields = fields | {"level2_cost_amounts": "9,2"}  # Cold Prism's level 2 cost.
        return pack(fields)

    monkeypatch.setattr(items, "compact_gem", crosswire)
    records = audit(1, {"error": 1, "checked": 1})
    assert records["PrismCold"] == cold
    assert records["PrismHot"]["fields"][cost] == "9,2"
    assert [f for f in records["PrismHot"]["findings"] if f["severity"] == "error"] == [
        {
            "severity": "error",
            "check": "wrong_progression_value",
            "field": "cost_amounts",
            "rows": [{"level": 2, "expected": [11, 7], "actual": "9,2"}],
        },
    ]


def test_gem_inspect_pipe_preserves_the_hashed_source(tmp_path, ascii_pipe_cli, monkeypatch):
    (tmp_path / "Bundles2").mkdir()
    (tmp_path / "Bundles2" / "_.index.bin").write_bytes(b"fixture")
    source = {"item": {"Id": BASE_ID, "Name": "Prï雪m"}}
    monkeypatch.setattr("PyPoE.wiki.poe2.gems.source.read_gem_source", lambda *_: source)
    result, output = ascii_pipe_cli(
        "gem",
        "inspect",
        "--id",
        BASE_ID,
        "--data-dir",
        tmp_path,
        "--patch",
        DEFAULT_BUILD.value,
        errors="replace",
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(output)
    assert report["source"] == source
    canonical = json.dumps(source, ensure_ascii=False, sort_keys=True, indent=2)
    assert report["source_sha256"] == hashlib.sha256(canonical.encode()).hexdigest()


@pytest.mark.parametrize("destination", ["-", "report.json"])
def test_gem_audit_preserves_unicode_when_stdout_is_ascii(
    ascii_pipe_cli, build_prism_client, tmp_path, destination
):
    client = build_prism_client(base_name="Prï雪m")
    result, output = ascii_pipe_cli(
        "gem",
        "check",
        "--data-dir",
        client,
        "--patch",
        DEFAULT_BUILD.value,
        "--format",
        "json",
        "-o",
        destination,
    )
    assert result.returncode == 0, result.stderr
    payload = output if destination == "-" else (tmp_path / destination).read_bytes()
    assert "Prï雪m" in {row["name"] for row in json.loads(payload)["records"]}
