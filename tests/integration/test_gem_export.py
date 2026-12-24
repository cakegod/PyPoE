"""Public PoE 2 gem export contracts, including held and internal variants."""

import hashlib
import json
from typing import TYPE_CHECKING

import pytest

from pypoe import __version__
from tests.conftest import write_bytes, write_text

from ._typing import decode_object, object_dict, object_list
from .gem_client import gem_client

if TYPE_CHECKING:
    from pathlib import Path

    from ._typing import ExporterCli

_AUDIT_VERSION = 2
_ID = "Metadata/Items/Gems/SkillGemPrism"


def _item_field(key: str, value: str) -> str:
    return f"|{key:<40}= {value}\n"


@pytest.fixture
def gems(tmp_path: Path) -> Path:
    return gem_client(tmp_path / "1.0.0.5.3")


@pytest.mark.ported("replay.goose")
def test_gem_variants_keep_source_order_and_review_only_the_missing_level(
    gems: Path, exporter_cli: ExporterCli
) -> None:
    args = ("--offline", "--quiet", "gem", "export", "--data-dir", gems)
    both = exporter_cli(*args, "prism")
    assert both.returncode == 0, both.stderr
    assert both.stderr == "Review Prism (PrismFire) · Missing playable effect rows: 2\n"
    assert exporter_cli(*args, "--id", _ID) == both
    cold = exporter_cli(*args, "cold: PRISM")
    assert cold.returncode == 0
    assert not cold.stderr
    assert cold == exporter_cli(*args, "--id", _ID, "--effect", "Cold")
    assert _item_field("base_item_id", _ID) in cold.stdout
    assert (
        _item_field("gem_effect_id", "PrismCold") + _item_field("skill_id", "Cold") in cold.stdout
    )
    assert _item_field("inventory_icon", "Cold Prism") in cold.stdout
    assert _item_field("gem_description", "Chill {{!}} freeze.") in cold.stdout
    assert _item_field("stat_text", "Power (4-7)") in cold.stdout
    assert _item_field("quality_type1_stat_text", "(0-5)% bonus damage") in cold.stdout
    assert _item_field("level2", "2") in cold.stdout
    assert _item_field("level2_intelligence_requirement", "19") in cold.stdout
    fire = exporter_cli(*args, "Prism", "--effect", "Fire")
    assert fire.returncode == 0
    assert fire.stderr == both.stderr
    assert _item_field("metadata_id", _ID) in fire.stdout
    assert _item_field("gem_effect_id", "PrismFire") in fire.stdout
    assert both.stdout == cold.stdout + "\n" + fire.stdout
    mismatch = exporter_cli(*args, "Cold: Prism", "--effect", "Fire")
    assert mismatch.returncode == 1
    assert not mismatch.stdout
    assert "with granted effect 'Fire'" in mismatch.stderr


@pytest.mark.ported("replay.goose")
def test_internal_gem_can_be_inspected_without_clobbering_files(
    gems: Path, exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    target = tmp_path / "test draft.wiki"
    args = ("--offline", "gem", "export", "--data-dir", gems, "Test Prism", "-o", target)
    first = exporter_cli(*args)
    assert first.returncode == 0
    assert not first.stdout
    assert "Review Test Prism (PrismTest) · Playtest skill" in first.stderr
    assert _item_field("skill_id", "PlaytestSpell") in target.read_text(encoding="utf-8")
    assert target.write_text("Edited", encoding="utf-8")
    second = exporter_cli(*args)
    assert second.returncode == 1
    assert not second.stdout
    assert "already exists" in second.stderr
    assert target.read_text(encoding="utf-8") == "Edited"


@pytest.mark.ported("replay.goose")
def test_gem_export_rejects_a_name_lost_during_rendering(
    tmp_path: Path, exporter_cli: ExporterCli
) -> None:
    root = gem_client(tmp_path / "1.0.0.5.3", fire_name="Compagnon : {0}")
    target = tmp_path / "prism.wiki"
    result = exporter_cli("--offline", "gem", "export", "--data-dir", root, "Prism", "-o", target)
    assert result.returncode == 1
    assert "Wrong granted effect or name for PrismFire" in result.stderr
    assert not result.stdout
    assert not target.exists()


@pytest.mark.ported("replay.goose")
def test_active_skill_does_not_read_an_unrelated_support_family(
    gems: Path, exporter_cli: ExporterCli
) -> None:
    write_bytes(gems / "Data" / "Balance" / "SupportGemFamily.datc64", b"unreadable")
    result = exporter_cli("--offline", "gem", "export", "--data-dir", gems, "Cold: Prism")
    assert result.returncode == 0, result.stderr
    assert _item_field("gem_effect_id", "PrismCold") in result.stdout


@pytest.mark.ported("replay.goose")
def test_gem_export_resolves_each_table_per_locale_without_masking_damage(
    gems: Path, exporter_cli: ExporterCli
) -> None:
    data = gems / "Data" / "Balance"
    french = data / "French"
    french.mkdir()
    # Only the gem name is translated. Other tables must resolve independently.
    name = "GemEffects.datc64"
    translated = (
        (data / name)
        .read_bytes()
        .replace("Cold: Prism".encode("utf-16-le"), "Gel: Prisme".encode("utf-16-le"))
    )
    write_bytes(french / name, translated)
    write_bytes(french / "MonsterVarieties.datc64", b"unrelated")
    args = (
        "--offline",
        "--quiet",
        "gem",
        "export",
        "--language",
        "French",
        "--data-dir",
        gems,
        "--id",
        _ID,
        "--effect",
        "Cold",
    )
    result = exporter_cli(*args)
    assert result.returncode == 0, result.stderr
    assert _item_field("name", "Gel: Prisme") in result.stdout
    assert _item_field("active_skill_name", "Cold") in result.stdout

    # A corrupt preferred file is an error, even with a usable English copy.
    write_bytes(french / name, b"bad")
    failed = exporter_cli(*args)
    assert failed.returncode == 1
    assert not failed.stdout
    assert failed.stderr


def _index_digest(gems: Path) -> str:
    return hashlib.sha256((gems / "Bundles2/_.index.bin").read_bytes()).hexdigest()


@pytest.mark.ported("replay.goose")
def test_gem_export_pins_the_index_and_build_before_writing(
    gems: Path, tmp_path: Path, exporter_cli: ExporterCli
) -> None:
    target = tmp_path / "pinned.wiki"
    args = ("--offline", "gem", "export", "--data-dir", gems, "Cold: Prism")
    manifest = gems / "manifest.json"
    index = "Bundles2/_.index.bin"
    entry: dict[str, object] = {
        "size": (gems / index).stat().st_size,
        "sha256": _index_digest(gems),
    }
    data: dict[str, object] = {"patch": gems.name, "tables": {}, "files": {index: entry}}
    write_text(manifest, json.dumps(data))
    good = exporter_cli(*args)
    assert good.returncode == 0, good.stderr
    assert _item_field("gem_effect_id", "PrismCold") in good.stdout

    def rejected(reason: str, *extra: str) -> None:
        result = exporter_cli(*args, "-o", target, *extra)
        assert result.returncode == 1
        assert reason in result.stderr
        assert not result.stdout
        assert not target.exists()

    rejected("cache contains " + gems.name, "--patch", "1.0.0.5.2")
    for key, value in (("size", -1), ("size", True), ("sha256", "0" * 64)):
        data["files"] = {index: entry | {key: value}}
        write_text(manifest, json.dumps(data))
        rejected("Bundle index does not match the manifest")
    write_text(manifest, json.dumps({"patch": gems.name}))
    rejected("Invalid patch manifest")
    manifest.unlink()
    rejected("folder identifies " + gems.name, "--patch", "1.0.0.5.2")
    write_bytes(gems / "Content.ggpk", b"")
    rejected("contains both Content.ggpk and Bundles2/_.index.bin")


@pytest.mark.ported("replay.goose")
def test_gem_export_requires_a_known_build(gems: Path, exporter_cli: ExporterCli) -> None:
    root = gems.rename(gems.with_name("my client"))
    args = ("--offline", "gem", "export", "--data-dir", root, "Cold: Prism")
    unknown = exporter_cli(*args)
    assert unknown.returncode == 1
    assert "Unknown PoE 2 build" in unknown.stderr
    assert not unknown.stdout
    assert exporter_cli(*args, "--patch", gems.name).returncode == 0


def _records(report: dict[str, object]) -> list[dict[str, object]]:
    return [object_dict(row) for row in object_list(report["records"])]


@pytest.mark.ported("replay.goose")
def test_gem_export_all_writes_one_audit_and_only_public_variants(
    gems: Path, tmp_path: Path, exporter_cli: ExporterCli
) -> None:
    target = tmp_path / "gem drafts"
    args = ("--offline", "--quiet", "gem", "export", "--data-dir", gems)
    result = exporter_cli(*args, "--all", "--output-dir", target)
    assert result.returncode == 0, result.stderr
    assert not result.stdout
    assert result.stderr == (
        f"Review needed: 1 of 3 gem drafts. Check {target / 'gems.json'} for details.\n"
    )
    files = ("Cold_ Prism (0001).wiki", "Prism (0002) - review.wiki", "Uncut Prism (0003).wiki")
    assert {path.name for path in target.iterdir()} == {*files, "gems.json"}
    for path, single in zip(
        files, [("Cold: Prism",), ("Prism", "--effect", "Fire"), ("Uncut Prism",)], strict=True
    ):
        assert (target / path).read_bytes() == exporter_cli(*args, *single).stdout.encode()
    raw = (target / "gems.json").read_bytes()
    report = decode_object(raw)
    assert raw == (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode()
    assert report["audit_version"] == _AUDIT_VERSION
    assert report["language"] == "English"
    assert report["build"] == gems.name
    assert report["pypoe_version"] == __version__
    assert report["bundle_index_sha256"] == _index_digest(gems)
    assert report["excluded_internal_or_unnamed"] == 1
    assert report["counts"] == {"checked": 2, "review": 1, "internal": 1}
    cold, fire, internal, uncut = _records(report)
    assert [row["variant"] for row in (cold, fire, internal, uncut)] == [
        "PrismCold",
        "PrismFire",
        "PrismTest",
        None,
    ]
    assert cold["id"] == fire["id"] == _ID
    assert cold["status"] == "checked"
    assert cold["findings"] == []
    fields = object_dict(cold["fields"])
    assert fields["gem_description"] == "Chill | freeze."
    assert fields["gem_static[cost_types]"] == "Mana"
    assert fields["gem_levels[2]"] == "True"
    assert fields["gem_levels[2].intelligence_requirement"] == "19"
    assert fields["gem_stats[2].prism_power"] == "7"
    assert fields["gem_quality_stats[1].prism_quality"] == "250"
    assert fields["gem_level_text[1]"] == "Power 4"
    assert "gem_level_count" not in fields
    assert fire["status"] == "review"
    assert fire["findings"] == [
        {"severity": "review", "check": "missing_playable_effect_rows", "levels": [2]}
    ]
    assert internal["status"] == "internal"
    assert internal["internal_reason"] == "Playtest skill"
    assert uncut["status"] == "checked"
    assert uncut["effect"] is None
    write_text(target / files[0], "edited")
    repeat = exporter_cli(*args, "--all", "--output-dir", target)
    assert repeat.returncode == 1
    assert "Gem output already exists" in repeat.stderr
    assert (target / files[0]).read_text() == "edited"
    assert (target / "gems.json").read_bytes() == raw


@pytest.mark.ported("replay.goose")
def test_gem_export_all_omits_siblings_of_failed_variants_and_publishes_the_failure(
    tmp_path: Path, exporter_cli: ExporterCli
) -> None:
    root = gem_client(tmp_path / "1.0.0.5.3", fire_name="Compagnon : {0}")
    target = tmp_path / "incomplete"
    result = exporter_cli(
        "--offline", "gem", "export", "--data-dir", root, "--all", "--output-dir", target
    )
    assert result.returncode == 1
    assert not result.stdout
    assert "Incomplete export." in result.stderr
    assert {path.name for path in target.iterdir()} == {"Uncut Prism (0001).wiki", "gems.json"}
    report = decode_object((target / "gems.json").read_bytes())
    assert report["counts"] == {"checked": 1, "error": 1, "internal": 1}
    failed, internal, uncut = _records(report)
    assert failed == {
        "name": "Prism",
        "id": _ID,
        "variant": None,
        "effect": None,
        "game_class": "Active Skill Gem",
        "findings": [
            {
                "severity": "error",
                "check": "projection_failed",
                "message": "ValueError: Wrong granted effect or name for PrismFire",
            }
        ],
        "status": "error",
    }
    assert internal["status"] == "internal"
    assert uncut["status"] == "checked"


@pytest.mark.ported("replay.goose")
def test_gem_export_all_counts_characters_in_portable_filenames(
    tmp_path: Path, exporter_cli: ExporterCli
) -> None:
    name = "..." + "é" * 50 + "/:*?<long>"
    root = gem_client(tmp_path / "1.0.0.5.3", fire_name=name)
    target = tmp_path / "accents"
    result = exporter_cli(
        "--offline", "gem", "export", "--data-dir", root, "--all", "--output-dir", target
    )
    assert result.returncode == 0, result.stderr
    assert (target / ("é" * 50 + "_____ (0002) - review.wiki")).exists()
    assert _records(decode_object((target / "gems.json").read_bytes()))[1]["name"] == name


@pytest.mark.ported("replay.goose")
@pytest.mark.parametrize(
    ("variants", "reason"),
    [
        ((1, 1), "Ambiguous source variant PrismCold"),
        ((1, 98), "Unresolved gem variant or granted effect"),
        ((), "No generated infobox"),
    ],
)
@pytest.mark.filterwarnings("ignore:No row at index 98 in GemEffects.dat64")
def test_gem_export_all_reports_broken_variant_lists(
    tmp_path: Path, exporter_cli: ExporterCli, variants: tuple[int, ...], reason: str
) -> None:
    root = gem_client(tmp_path / "1.0.0.5.3", variants=variants)
    target = tmp_path / "partial"
    result = exporter_cli(
        "--offline", "gem", "export", "--data-dir", root, "--all", "--output-dir", target
    )
    assert result.returncode == 1
    first = _records(decode_object((target / "gems.json").read_bytes()))[0]
    assert first["id"] == _ID
    assert first["status"] == "error"
    assert reason in str(first["findings"])
