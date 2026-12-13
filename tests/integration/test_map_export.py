"""PoE 1 draft selection through the CLI against synthetic DATC64 tables."""

import struct

import pytest
from mwparserfromhell import parse

from PyPoE.game.formats.dat import DAT_FILE_MAGIC_NUMBER
from PyPoE.game.source.builds import DEFAULT_CACHE_POE1


@pytest.fixture
def map_patch(tmp_path):
    root = tmp_path / DEFAULT_CACHE_POE1 / "3.30.0.6"
    data = root / "Data"
    data.mkdir(parents=True)

    def table(name, layout, *rows):
        # String pointers are relative to the start of the variable section.
        payload = bytearray(DAT_FILE_MAGIC_NUMBER)

        def cell(value):
            if not isinstance(value, str):
                return value
            offset = len(payload)
            payload.extend(value.encode("utf-16-le") + bytes(4))
            return offset

        records = b"".join(struct.pack("<" + layout, *map(cell, row)) for row in rows)
        (data / f"{name}.datc64").write_bytes(struct.pack("<I", len(rows)) + records + payload)

    table(
        "MapSeries",
        "QQ88x",
        ("Map", "Original"),
        ("Necropolis", "Necropolis"),
        ("Mercenaries", "Mercenaries"),
        ("Faridun", "Mirage"),
    )
    table("ItemClasses", "QQ137x", ("MapKey", "Maps"), ("Map", "Maps"))
    # Id, class, size, name, inherited definition, drop level, null flavour reference.
    null = 0xFEFEFEFEFEFEFEFE
    table(
        "BaseItemTypes",
        "QQ8xiiQQiQ313x",
        ("Metadata/Items/Maps/MapKeyVaalTemple", 0, 1, 1, "Vaal Temple Map", "Base", 82, null),
        ("Metadata/Items/Maps/MapKeyBeach", 0, 1, 1, "Beach Map", "Base", 59, null),
        ("Metadata/Items/Maps/MapWorldsVaalTemple", 1, 1, 1, "Vaal Temple Map", "Base", 71, null),
        ("Metadata/Items/Maps/MapArcade", 1, 1, 1, "Arcade Map", "Base", 60, null),
    )
    (root / "Base.it").write_text(
        'version 1\nextends "nothing"\nBase\n{\n tag = "map"\n}\n', encoding="utf-16"
    )
    # Key order differs from both base-item and tier order.
    table("MapKeys", "Q8xii?", (1, 2, 9, False), (0, 16, 5, True))
    table("MapTiers", "iii", (16, 83, 98), (2, 69, 87))
    # Older series use Maps: base, regular area, unique area, tier, generation.
    table("Maps", "Q8xQ8xQ56xi36xi3x", (2, 0, 1, 9, 4), (3, 2, null, 1, 1))
    # The Necropolis tier is 12, unlike the base tier of 9.
    table("MapSeriesTiers", "Q84xi24x", (0, 12))
    table("WorldAreas", "Q30xi604x", ("Temple", 68), ("UniqueTemple", 85), ("Arcade", 60))
    return root.name


@pytest.mark.parametrize(
    ("series", "name", "base", "tier", "level"),
    [
        ("Mirage", "Vaal Temple Map", "MapKeyVaalTemple", "16", "83"),
        ("Mirage", "Beach Map", "MapKeyBeach", "2", "69"),
        ("Necropolis", "Vaal Temple Map", "MapWorldsVaalTemple", "12", "79"),
        ("Original", "Arcade Map", "MapArcade", "1", "68"),
    ],
)
def test_map_export_joins_the_selected_series_and_tier(
    map_patch, exporter_cli, series, name, base, tier, level
):
    result = exporter_cli(
        "export", "map", name, "--patch", map_patch, "--series", series, "--quiet"
    )
    assert result.returncode == 0, result.stderr
    [item] = parse(result.stdout).filter_templates()
    assert item.name.matches("Item")
    fields = {str(p.name).strip(): str(p.value).strip() for p in item.params}
    assert fields["metadata_id"] == "Metadata/Items/Maps/" + base
    assert fields["map_series"] == series
    assert (fields["map_tier"], fields["map_area_level"]) == (tier, level)


def test_complete_map_selection_keeps_each_requested_key_once(map_patch, exporter_cli):
    names = ("Vaal Temple Map", "Beach Map", "Vaal Temple Map")
    result = exporter_cli("export", "map", *names, "--patch", map_patch, "--quiet")
    assert result.returncode == 0, result.stderr
    items = parse(result.stdout).filter_templates()
    assert sorted(str(item.get("name").value).strip() for item in items) == sorted(set(names))


@pytest.mark.parametrize(
    ("series", "valid", "missing"),
    [
        ("Mirage", "Vaal Temple Map", "Beaach Map"),
        ("Necropolis", "Vaal Temple Map", "Beach Map"),
        ("Original", "Arcade Map", "Vaal Temple Map"),
    ],
)
def test_incomplete_map_selection_preserves_the_previous_draft(
    map_patch, exporter_cli, tmp_path, series, valid, missing
):
    target = tmp_path / "maps.wiki"
    target.write_text("complete draft", encoding="utf-8")
    args = ("--patch", map_patch, "--series", series, "--quiet")
    result = exporter_cli("export", "map", valid, missing, *args, "-o", target)
    assert result.returncode == 1 and not result.stdout
    assert missing in result.stderr and series in result.stderr
    assert target.read_text(encoding="utf-8") == "complete draft"


def test_missing_map_is_reported_before_any_images_or_split_files(
    map_patch, exporter_cli, tmp_path
):
    output = tmp_path / "drafts"
    images = tmp_path / "images"
    args = ("--images", images, "--split", "-o", output, "--patch", map_patch, "--quiet")
    result = exporter_cli("export", "map", "Vaal Temple Map", "Absent Map", *args)
    assert result.returncode == 1 and not result.stdout
    assert "Absent Map" in result.stderr
    assert not images.exists() and not output.exists()
