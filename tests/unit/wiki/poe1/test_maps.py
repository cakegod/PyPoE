"""Map export cases that don't require an installed game."""

from __future__ import annotations

from collections import UserDict
from io import BytesIO
from types import SimpleNamespace
from typing import TYPE_CHECKING, ClassVar, cast

import pytest
from PIL import Image

from pypoe.export.options import BuilderOptions
from pypoe.wiki.poe1.maps import MapsParser

if TYPE_CHECKING:
    from pathlib import Path

    from pypoe.export.render import ExporterResult

_LEGACY_TIER = 16
_NECROPOLIS_TIER = 12


class _TestMapsParser(MapsParser):
    def format_map_name(self, item: object) -> str:
        return self._format_map_name(item)

    def plates(self) -> dict[str, str]:
        return self._PLATES

    def tablet_images(self, row: object) -> dict[str, Image.Image | None]:
        return self._get_map_tablet_images(row)

    def export_map_keys(self, series: object) -> ExporterResult:
        return self._export_map_keys(series)

    def export_legacy_maps(self, series: object) -> ExporterResult:
        return self._export_legacy_maps(series)

    def skips_compositing(self, item_id: str) -> bool:
        return item_id in self._MAPS_TO_SKIP_COMPOSITING

    def map_series_tier(self, map_data: object, series: object) -> int:
        return self._get_map_series_tier(map_data, series)


def _image(images: dict[str, Image.Image | None], key: str) -> Image.Image:
    image = images[key]
    if image is None:
        raise AssertionError(f"Expected decoded image {key}")
    return image


@pytest.fixture
def parser() -> _TestMapsParser:
    return object.__new__(_TestMapsParser)


def test_harbinger_map_name_falls_back_to_english_labels(parser: _TestMapsParser) -> None:
    parser.lang = "French"
    item: dict[str, object] = {
        "Id": "Metadata/Items/Maps/MapWorldsHarbingerLow",
        "Name": "Carte Harbinger",
    }
    assert parser.format_map_name(item) == "Carte Harbinger (Low Tier)"


def test_map_tablet_images_decode_dds_for_non_png_conversion(
    parser: _TestMapsParser, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    parser.parsed_args = BuilderOptions(game=1, store_images=True, convert_images="md5sum")
    parser.lang = "English"
    monkeypatch.setattr(parser, "_img_path", tmp_path, raising=False)
    original = Image.new("RGBA", (80, 80), (10, 20, 30, 40))
    original.putpixel((1, 2), (1, 2, 3, 4))
    buffer = BytesIO()
    original.save(buffer, format="DDS")
    data = buffer.getvalue()

    def get_file(_path: str) -> bytes:
        return data

    def extract_dds(raw: bytes) -> bytes:
        return raw

    monkeypatch.setattr(
        parser,
        "file_system",
        SimpleNamespace(get_file=get_file, extract_dds=extract_dds),
        raising=False,
    )
    plates = parser.plates()
    row: dict[str, object] = dict.fromkeys(plates.values(), cast("object", None))
    row[plates["Base"]] = "base.dds"
    images = parser.tablet_images(row)
    base_image = _image(images, "Base")
    assert base_image.size == (78, 78)
    assert base_image.getpixel((1, 2)) == (1, 2, 3, 4)
    assert images["Shaper"] is None
    assert (tmp_path / "Base.md5sum").is_file()


def test_map_tablet_images_decode_once_for_png_conversion(
    parser: _TestMapsParser, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    parser.parsed_args = BuilderOptions(game=1, store_images=True, convert_images=".png")
    parser.lang = "English"
    monkeypatch.setattr(parser, "_img_path", tmp_path, raising=False)
    original = Image.new("RGBA", (80, 80), (10, 20, 30, 40))
    original.putpixel((1, 2), (1, 2, 3, 4))
    buffer = BytesIO()
    original.save(buffer, format="DDS")
    data = buffer.getvalue()
    calls: list[bytes] = []

    def get_file(_path: str) -> bytes:
        return data

    def extract(raw: bytes) -> bytes:
        calls.append(raw)
        return raw

    monkeypatch.setattr(
        parser,
        "file_system",
        SimpleNamespace(get_file=get_file, extract_dds=extract),
        raising=False,
    )
    plates = parser.plates()
    row: dict[str, object] = dict.fromkeys(plates.values(), cast("object", None))
    row[plates["Base"]] = "base.dds"
    images = parser.tablet_images(row)
    assert calls == [data]
    base_image = _image(images, "Base")
    assert base_image.size == (78, 78)
    assert base_image.getpixel((1, 2)) == (1, 2, 3, 4)
    with Image.open(tmp_path / "Base.png") as exported:
        assert exported.tobytes() == base_image.tobytes()


@pytest.mark.parametrize(
    ("mode", "item_id", "tier", "color", "composite"),
    [
        ("legacy", "example", 1, False, False),
        ("series", "example", 12, True, True),
        ("series", "Metadata/Items/Maps/MapWorldsSynthesisedWorld", 12, False, False),
        ("series", "Metadata/Items/Maps/MapWorldsVaalTemple", 12, False, True),
        ("series", "Metadata/Items/Maps/MapWorldsTrialmaster", 12, False, False),
        ("series", "Metadata/Items/Maps/MapWorldsSanctuary", 12, True, True),
        ("series", "Metadata/Items/Maps/MapWorldsCourtyardOfWasting", 12, False, True),
        ("map_key", "example", 16, False, True),
        ("map_key", "Metadata/Items/Maps/MapKeyVaalTemple", 16, False, False),
    ],
)
@pytest.mark.parametrize("store_images", [True, False])
def test_map_export(
    parser: _TestMapsParser,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    mode: str,
    item_id: str,
    tier: int,
    *,
    color: bool,
    composite: bool,
    store_images: bool,
) -> None:
    parser.parsed_args = BuilderOptions(game=1, store_images=store_images)
    parser.lang = "English"
    monkeypatch.setattr(parser, "_img_path", tmp_path, raising=False)

    series: dict[str, object] = {"Id": "Sample", "Name": "Sample Series"}
    item: dict[str, object] = {"Id": item_id, "Name": "Example"}
    if store_images:
        item["ItemVisualIdentity"] = {"DDSFile": "example.dds"}
    missing_icon: dict[str, object] = {"Id": "missing", "Name": "Missing"}
    if store_images:
        missing_icon["ItemVisualIdentity"] = {"DDSFile": ""}
    events: list[tuple[object, ...]] = []
    tablets: dict[str, Image.Image | None] = {"Base": None}

    def file_data(path: str) -> bytes:
        events.append(("read", path))
        return b"dds"

    def write_dds(**kwargs: object) -> None:
        assert kwargs["parsed_args"] is parser.parsed_args
        events.append(("write", kwargs["out_path"], kwargs["data"], kwargs["process"]))

    def icon_process(
        map_tier: int,
        item: object,
        *,
        do_coloring: bool,
        do_compositing: bool,
        tablet_images: dict[str, Image.Image | None] | None,
    ) -> str:
        events.append(("process", map_tier, item, do_coloring, do_compositing, tablet_images))
        return "icon processor"

    def image_init(args: BuilderOptions) -> None:
        events.append(("init", args))

    def get_tablets(row: dict[str, object]) -> dict[str, Image.Image | None]:
        events.append(("tablets", row))
        return tablets

    def no_op(*_: object) -> None:
        return None

    def in_skip(row: dict[str, object]) -> bool:
        return row["Id"] == "skipped"

    def type_map_key(data: dict[str, object], _: object) -> None:
        data.update(map_tier=_LEGACY_TIER, map_area_level=83)

    def is_legacy(_: dict[str, object]) -> bool:
        return mode == "legacy"

    def legacy_series_rows(_: dict[str, object]) -> list[dict[str, object]]:
        return legacy_rows

    def series_tier(*_: object) -> int:
        return _NECROPOLIS_TIER

    def conflict_name(_: object, row: dict[str, object], _lang: str) -> str | None:
        return None if row["Id"] == "duplicate" else str(row["Name"]) + " page"

    monkeypatch.setattr(parser, "file_system", SimpleNamespace(get_file=file_data), raising=False)
    monkeypatch.setattr(parser, "_image_init", image_init)
    monkeypatch.setattr(parser, "_get_map_tablet_images", get_tablets)
    monkeypatch.setattr(parser, "_get_map_icon_process", icon_process)
    monkeypatch.setattr(parser, "_write_dds", write_dds)
    monkeypatch.setattr(parser, "_process_base_item_type", no_op)
    if mode == "map_key":
        export = parser.export_map_keys
        key: dict[str, object] = {"BaseItemType": item}
        if store_images:
            key["MapTier"] = _LEGACY_TIER
        monkeypatch.setattr(
            parser,
            "rr",
            {
                "MapKeys.dat64": [
                    key,
                    {"BaseItemType": missing_icon},  # No icon means no extra MapTier read.
                    {"BaseItemType": {"Id": "skipped", "Name": "Skipped"}},
                ],
            },
            raising=False,
        )
        monkeypatch.setattr(parser, "_in_skip_list", in_skip)
        monkeypatch.setattr(parser, "_type_map_key", type_map_key)
        expected_titles = ("Example",)
    else:
        export = parser.export_legacy_maps
        legacy_rows: list[dict[str, object]] = [
            {"BaseItemTypesKey": item, "Tier": 1, "Unique_WorldAreasKey": {"Id": "unique"}},
            {"BaseItemTypesKey": missing_icon, "Tier": 1, "Unique_WorldAreasKey": None},
            {"BaseItemTypesKey": {"Id": "duplicate", "Name": "Duplicate"}, "Tier": 1},
        ]
        monkeypatch.setattr(parser, "_is_legacy_series", is_legacy)
        monkeypatch.setattr(parser, "_get_maps_in_series", legacy_series_rows)
        monkeypatch.setattr(parser, "_get_map_series_tier", series_tier)
        monkeypatch.setattr(parser, "_type_map", no_op)
        monkeypatch.setattr(parser, "_process_name_conflicts", conflict_name)
        expected_titles = ("Map:Example (Sample Series)", "Map:Example page")

    if store_images:
        with pytest.warns(UserWarning, match='Missing inventory icon for "Missing"'):
            result = export(series)
    else:
        result = export(series)

    assert [page.out_file for page in result] == ["map_Example.txt", "map_Missing.txt"]
    page = result[0]
    assert page.game == 1
    assert page.identity == ("maps", f"{item_id}#Sample")
    assert page.titles == expected_titles
    is_skipped = parser.skips_compositing(item_id)
    icon_name = "Example" if is_skipped else "Example (Sample Series)"
    icon_field = "inventory_icon" if is_skipped else "map_series_icon"
    fields = page.fields
    assert fields
    assert (fields["map_tier"], fields["map_area_level"]) == (tier, 67 + tier)
    assert fields["map_series"] == "Sample Series"
    assert fields[icon_field] == icon_name
    if mode != "map_key":
        assert fields["unique_map_area_level"] == 67 + tier
        assert fields["drop_level"] == (58 if tier == 1 else 66 + tier)
    if not store_images:
        assert events == []
        return
    prefix: list[tuple[object, ...]] = [("init", parser.parsed_args)]
    if mode != "legacy":
        prefix.append(("tablets", series))
    assert events == [
        *prefix,
        ("read", "example.dds"),
        ("process", tier, item, color, composite, None if mode == "legacy" else tablets),
        ("write", str(tmp_path / f"{icon_name} inventory icon.dds"), b"dds", "icon processor"),
    ]


def test_map_series_tier_uses_metadata_columns_and_carries_forward_off_atlas(
    parser: _TestMapsParser, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Row(UserDict[str, object]):
        rowid: int = 42

    class Spec:
        fields: ClassVar[dict[str, object]] = {
            "MapsKey": None,
            "EarlierTier": None,
            "SelectedTier": None,
        }
        virtual_fields: ClassVar[dict[str, object]] = {}

    class Table:
        specification: Spec = Spec()

    monkeypatch.setattr(parser, "rr", {"MapSeriesTiers.dat64": Table()}, raising=False)
    index: dict[int, dict[str, int]] = {42: {"EarlierTier": _LEGACY_TIER, "SelectedTier": 0}}
    lookups: list[tuple[str, str]] = []

    def index_for(table: str, column: str) -> dict[int, dict[str, int]]:
        lookups.append((table, column))
        return index

    monkeypatch.setattr(parser, "_index_for", index_for)

    assert parser.map_series_tier(Row(), {"Id": "Selected"}) == 0
    sanctuary: dict[str, object] = {"Id": "Metadata/Items/Maps/MapWorldsSanctuary"}
    assert (
        parser.map_series_tier(Row(BaseItemTypesKey=sanctuary), {"Id": "Selected"}) == _LEGACY_TIER
    )
    beach: dict[str, object] = {"Id": "Metadata/Items/Maps/MapWorldsBeach"}
    assert parser.map_series_tier(Row(BaseItemTypesKey=beach), {"Id": "Selected"}) == 0
    index[42]["SelectedTier"] = _NECROPOLIS_TIER
    assert (
        parser.map_series_tier(Row(BaseItemTypesKey=beach), {"Id": "Selected"}) == _NECROPOLIS_TIER
    )
    # A missing row wins even for an off-atlas map.
    index.clear()
    assert parser.map_series_tier(Row(BaseItemTypesKey=sanctuary), {"Id": "Selected"}) == 0
    assert lookups == [("MapSeriesTiers.dat64", "MapsKey")] * 5
