"""Equipment batch lookups preserve operand order without publishing partial output."""

import re
from typing import TYPE_CHECKING

import pytest

from .test_item_components import write_equipment

if TYPE_CHECKING:
    from pathlib import Path

    from ._typing import ExporterCli, PoeTables


@pytest.mark.ported("replay.goose")
@pytest.mark.parametrize("game", [1, 2])
def test_ordered_equipment_batch(
    game: int,
    poe1_tables: PoeTables,
    poe2_tables: PoeTables,
    exporter_cli: ExporterCli,
    tmp_path: Path,
) -> None:
    root, table = poe1_tables if game == 1 else poe2_tables
    shield = write_equipment(game, root, table)
    bow = "Metadata/Items/FixtureBow"
    common = ("item", "export", "--game", str(game), "--patch", root.name, "--quiet")
    for operands in (
        ("Test Shield", "Test Bow", "Test Shield"),
        ("--id", shield, "--id", bow, "--id", shield),
    ):
        result = exporter_cli(*common, *operands)
        assert result.returncode == 0, result.stderr
        assert re.findall(r"^\|metadata_id\s*= (.+)$", result.stdout, re.MULTILINE) == [
            shield,
            bow,
            shield,
        ]

    path = tmp_path / "drafts"
    missing = exporter_cli(*common, "Test Bow", "Missing", "--output-dir", path)
    assert missing.returncode
    assert "Missing" in missing.stderr
    assert not path.exists()
