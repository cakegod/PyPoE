"""Public PoE 2 gem export contracts, including held and internal variants."""

from typing import TYPE_CHECKING

import pytest

from tests.conftest import write_bytes

from .gem_client import gem_client

if TYPE_CHECKING:
    from pathlib import Path

    from ._typing import ExporterCli

_ID = "Metadata/Items/Gems/SkillGemPrism"


@pytest.fixture
def gems(tmp_path: Path) -> Path:
    return gem_client(tmp_path / "1.0.0.5.3")


@pytest.mark.shared_cli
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
    assert "|base_item_id = " + _ID in cold.stdout
    assert "|gem_effect_id = PrismCold\n|skill_id = Cold\n" in cold.stdout
    assert "|inventory_icon = Cold Prism\n" in cold.stdout
    assert "|gem_description = Chill {{!}} freeze.\n" in cold.stdout
    assert "|skill_section1_text =\nPower (4-7)\n" in cold.stdout
    assert "|quality_type1_stat_text =\n(0-5)% bonus damage\n" in cold.stdout
    assert "2     ; intelligence_requirement ; 19" in cold.stdout
    fire = exporter_cli(*args, "Prism", "--effect", "Fire")
    assert fire.returncode == 0
    assert fire.stderr == both.stderr
    assert "|metadata_id = " + _ID in fire.stdout
    assert "|gem_effect_id = PrismFire\n" in fire.stdout
    assert both.stdout == cold.stdout + "\n" + fire.stdout
    mismatch = exporter_cli(*args, "Cold: Prism", "--effect", "Fire")
    assert mismatch.returncode == 1
    assert not mismatch.stdout
    assert "with granted effect 'Fire'" in mismatch.stderr


@pytest.mark.shared_cli
def test_internal_gem_can_be_inspected_without_clobbering_files(
    gems: Path, exporter_cli: ExporterCli, tmp_path: Path
) -> None:
    target = tmp_path / "test draft.wiki"
    args = ("--offline", "gem", "export", "--data-dir", gems, "Test Prism", "-o", target)
    first = exporter_cli(*args)
    assert first.returncode == 0
    assert not first.stdout
    assert "Review Test Prism (PrismTest) · Playtest skill" in first.stderr
    assert "|skill_id = PlaytestSpell\n" in target.read_text(encoding="utf-8")
    assert target.write_text("Edited", encoding="utf-8")
    second = exporter_cli(*args)
    assert second.returncode == 1
    assert not second.stdout
    assert "already exists" in second.stderr
    assert target.read_text(encoding="utf-8") == "Edited"


@pytest.mark.shared_cli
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


@pytest.mark.shared_cli
def test_active_skill_does_not_read_an_unrelated_support_family(
    gems: Path, exporter_cli: ExporterCli
) -> None:
    write_bytes(gems / "Data" / "Balance" / "SupportGemFamily.datc64", b"unreadable")
    result = exporter_cli("--offline", "gem", "export", "--data-dir", gems, "Cold: Prism")
    assert result.returncode == 0, result.stderr
    assert "|gem_effect_id = PrismCold\n" in result.stdout
