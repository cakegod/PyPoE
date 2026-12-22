"""Shield drafts with untrustworthy component numbers must be marked for review."""

from typing import TYPE_CHECKING

import pytest

from .test_item_components import write_equipment

if TYPE_CHECKING:
    from pathlib import Path

    from ._typing import ExporterCli, PoeTables


@pytest.mark.ported("replay.goose")
@pytest.mark.parametrize("case", [(1, "wikitext"), (1, "lua"), (2, "wikitext"), (2, "lua")])
def test_equipment_numeric_review(
    case: tuple[int, str],
    poe1_tables: PoeTables,
    poe2_tables: PoeTables,
    exporter_cli: ExporterCli,
    tmp_path: Path,
) -> None:
    game, output = case
    extension = "txt" if output == "wikitext" else "lua"
    root, table = poe1_tables if game == 1 else poe2_tables
    shield = write_equipment(game, root, table)
    args = ("item", "export", "--game", game, "--patch", root.name, "--format", output, "--quiet")
    folder = tmp_path / "drafts"
    result = exporter_cli(*args, "Test Bow", "Test Shield", "--output-dir", folder)
    assert result.returncode == 0, result.stderr
    assert {p.name for p in folder.iterdir()} == {
        f"item_Test Bow.{extension}",
        f"item_Test Shield - review.{extension}",
    }
    reason = "Invalid client value for required_strength: -1"
    if game == 1:
        reason += (
            ". Invalid client value for evasion_min: -1. Invalid client value for ward_min: -2"
            ". Incomplete evasion range"
        )
    assert result.stderr.strip() == f"Review item_Test Shield.txt · {reason}"

    # A missing signed value is not a negative value, nor evidence of a zero.
    null = -0x1010102
    if game == 1:
        table("ComponentAttributeRequirements", "Qiii", (shield, null, 0, 0))
        table("ArmourTypes", "Q8x9i8x", (1, 3, 2, 0, 8, 0, 16, -131, 0, 0))
    else:
        table("AttributeRequirements", "Q8xiii", (1, null, 0, 0))
    again = exporter_cli(*args, "Test Shield", "--output-dir", tmp_path / "missing")
    assert again.returncode == 0, again.stderr
    assert "Missing client value for required_strength" in again.stderr
    if game == 1:
        assert "Review armour range before replacing it" in again.stderr

    if game == 1:
        table("ComponentAttributeRequirements", "Qiii", (shield, 0, 0, 0))
        table("ArmourTypes", "Q8x9i8x", (1, 0, 2, 0, 8, 0, 16, -131, 0, 0))
    else:
        table("AttributeRequirements", "Q8xiii", (1, 0, 0, 0))
    clean = tmp_path / "clean"
    final = exporter_cli(*args, "Test Shield", "--output-dir", clean)
    assert final.returncode == 0, final.stderr
    assert not final.stderr
    assert (clean / f"item_Test Shield.{extension}").is_file()

    if game != 1:
        table("AttributeRequirements", "Q8xiii")
        missing = tmp_path / "missing_requirements"
        result = exporter_cli(*args, "Test Shield", "--output-dir", missing)
        assert result.returncode == 0, result.stderr
        assert result.stderr.strip() == (
            "Review item_Test Shield.txt · No matching AttributeRequirements.dat64 record"
        )
        assert (missing / f"item_Test Shield - review.{extension}").is_file()


@pytest.mark.ported("replay.goose")
@pytest.mark.parametrize("game", [1, 2])
def test_unrelated_component_rows_do_not_hold_draft(
    game: int,
    poe1_tables: PoeTables,
    poe2_tables: PoeTables,
    exporter_cli: ExporterCli,
    tmp_path: Path,
) -> None:
    root, table = poe1_tables if game == 1 else poe2_tables
    _ = write_equipment(game, root, table)
    table(
        "ItemClasses",
        "QQ137x" if game == 1 else "QQ134x",
        ("Amulet", "Amulets"),
        ("Shield", "Shields"),
    )
    if game == 1:
        table("WeaponTypes", "Q8x5i4x")
        table("ComponentAttributeRequirements", "Qiii", ("Metadata/Items/FixtureBow", -3, 0, 0))
        table("ArmourTypes", "Q8x9i8x", (0, 3, 9, -1, 8, 0, 16, -131, -2, 0))
    else:
        table("WeaponTypes", "Q8xiQ8x5i")
        table("AttributeRequirements", "Q8xiii", (0, -3, 0, 0))
        table("ArmourTypes", "Q8x5i4x", (0, -52, 0, 24, -131, 12))
    out = tmp_path / "amulet"
    result = exporter_cli(
        "item",
        "export",
        "--game",
        game,
        "--patch",
        root.name,
        "--quiet",
        "Test Bow",
        "--output-dir",
        out,
    )
    assert result.returncode == 0, result.stderr
    assert not result.stderr
    assert [file.name for file in out.iterdir()] == ["item_Test Bow.txt"]
