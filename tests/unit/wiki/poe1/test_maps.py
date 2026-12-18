"""Map export cases that don't require an installed game."""

from io import BytesIO
from types import SimpleNamespace

import pytest
from PIL import Image

from PyPoE.export.options import BuilderOptions
from PyPoE.wiki.poe1.maps import MapsParser


@pytest.fixture
def parser():
    return object.__new__(MapsParser)


def test_harbinger_map_name_falls_back_to_english_labels(parser):
    parser.lang = "French"
    item = {"Id": "Metadata/Items/Maps/MapWorldsHarbingerLow", "Name": "Carte Harbinger"}
    assert parser._format_map_name(item) == "Carte Harbinger (Low Tier)"


def test_map_tablet_images_decode_dds_for_non_png_conversion(parser, tmp_path):
    parser.parsed_args = BuilderOptions(game=1, store_images=True, convert_images="md5sum")
    parser.lang = "English"
    parser._img_path = tmp_path
    original = Image.new("RGBA", (80, 80), (10, 20, 30, 40))
    original.putpixel((1, 2), (1, 2, 3, 4))
    buffer = BytesIO()
    original.save(buffer, format="DDS")
    data = buffer.getvalue()
    parser.file_system = SimpleNamespace(get_file=lambda path: data, extract_dds=lambda raw: raw)
    row = dict.fromkeys(parser._PLATES.values())
    row[parser._PLATES["Base"]] = "base.dds"
    images = parser._get_map_tablet_images(row)
    assert images["Base"].size == (78, 78)
    assert images["Base"].getpixel((1, 2)) == (1, 2, 3, 4)
    assert images["Shaper"] is None
    assert (tmp_path / "Base.md5sum").is_file()


def test_map_tablet_images_decode_once_for_png_conversion(parser, tmp_path):
    parser.parsed_args = BuilderOptions(game=1, store_images=True, convert_images=".png")
    parser.lang = "English"
    parser._img_path = tmp_path
    original = Image.new("RGBA", (80, 80), (10, 20, 30, 40))
    original.putpixel((1, 2), (1, 2, 3, 4))
    buffer = BytesIO()
    original.save(buffer, format="DDS")
    data = buffer.getvalue()
    calls = []

    def extract(raw):
        calls.append(raw)
        return raw

    parser.file_system = SimpleNamespace(get_file=lambda path: data, extract_dds=extract)
    row = dict.fromkeys(parser._PLATES.values())
    row[parser._PLATES["Base"]] = "base.dds"
    images = parser._get_map_tablet_images(row)
    assert calls == [data]
    assert images["Base"].size == (78, 78)
    assert images["Base"].getpixel((1, 2)) == (1, 2, 3, 4)
    with Image.open(tmp_path / "Base.png") as exported:
        assert exported.tobytes() == images["Base"].tobytes()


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
    parser, monkeypatch, tmp_path, mode, item_id, tier, color, composite, store_images
):
    parser.parsed_args = BuilderOptions(game=1, store_images=store_images)
    parser.lang = "English"
    parser._img_path = tmp_path

    series = {"Id": "Sample", "Name": "Sample Series"}
    item = {"Id": item_id, "Name": "Example"}
    if store_images:
        item["ItemVisualIdentity"] = {"DDSFile": "example.dds"}
    missing_icon = {"Id": "missing", "Name": "Missing"}
    if store_images:
        missing_icon["ItemVisualIdentity"] = {"DDSFile": ""}
    events = []
    tablets = {"Base": None}

    def file_data(path):
        events.append(("read", path))
        return b"dds"

    def write_dds(**kwargs):
        assert kwargs["parsed_args"] is parser.parsed_args
        events.append(("write", kwargs["out_path"], kwargs["data"], kwargs["process"]))

    def icon_process(*args):
        events.append(("process", *args))
        return "icon processor"

    parser.file_system = SimpleNamespace(get_file=file_data)
    monkeypatch.setattr(parser, "_image_init", lambda args: events.append(("init", args)))
    monkeypatch.setattr(
        parser, "_get_map_tablet_images", lambda row: events.append(("tablets", row)) or tablets
    )
    monkeypatch.setattr(parser, "_get_map_icon_process", icon_process)
    monkeypatch.setattr(parser, "_write_dds", write_dds)
    monkeypatch.setattr(parser, "_process_base_item_type", lambda *_: None)
    if mode == "map_key":
        export = parser._export_map_keys
        key = {"BaseItemType": item}
        if store_images:
            key["MapTier"] = 16
        parser.rr = {
            "MapKeys.dat64": [
                key,
                {"BaseItemType": missing_icon},  # No icon means no extra MapTier read.
                {"BaseItemType": {"Id": "skipped", "Name": "Skipped"}},
            ],
        }
        monkeypatch.setattr(parser, "_in_skip_list", lambda item: item["Id"] == "skipped")
        monkeypatch.setattr(
            parser, "_type_map_key", lambda data, _: data.update(map_tier=16, map_area_level=83)
        )
        expected_titles = ("Example",)
    else:
        export = parser._export_legacy_maps
        legacy_rows = [
            {"BaseItemTypesKey": item, "Tier": 1, "Unique_WorldAreasKey": {"Id": "unique"}},
            {"BaseItemTypesKey": missing_icon, "Tier": 1, "Unique_WorldAreasKey": None},
            {"BaseItemTypesKey": {"Id": "duplicate", "Name": "Duplicate"}, "Tier": 1},
        ]
        monkeypatch.setattr(parser, "_is_legacy_series", lambda _: mode == "legacy")
        monkeypatch.setattr(parser, "_get_maps_in_series", lambda _: legacy_rows)
        monkeypatch.setattr(parser, "_get_map_series_tier", lambda *_: 12)
        monkeypatch.setattr(parser, "_type_map", lambda *_: None)
        monkeypatch.setattr(
            parser,
            "_process_name_conflicts",
            lambda _, row, _lang: None if row["Id"] == "duplicate" else row["Name"] + " page",
        )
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
    is_skipped = item_id in parser._MAPS_TO_SKIP_COMPOSITING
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
    prefix = [("init", parser.parsed_args)]
    if mode != "legacy":
        prefix.append(("tablets", series))
    assert events == [
        *prefix,
        ("read", "example.dds"),
        ("process", tier, item, color, composite, None if mode == "legacy" else tablets),
        ("write", str(tmp_path / f"{icon_name} inventory icon.dds"), b"dds", "icon processor"),
    ]


def test_map_series_tier_uses_metadata_columns_and_carries_forward_off_atlas(parser, monkeypatch):
    class Row(dict):
        rowid = 42

    class Spec:
        fields = {"MapsKey": None, "EarlierTier": None, "SelectedTier": None}
        virtual_fields = {}

    class Table:
        specification = Spec()

    parser.rr = {"MapSeriesTiers.dat64": Table()}
    index = {42: {"EarlierTier": 16, "SelectedTier": 0}}
    lookups = []

    def index_for(table, column):
        lookups.append((table, column))
        return index

    monkeypatch.setattr(parser, "_index_for", index_for)

    assert parser._get_map_series_tier(Row(), {"Id": "Selected"}) == 0
    sanctuary = {"Id": "Metadata/Items/Maps/MapWorldsSanctuary"}
    assert parser._get_map_series_tier(Row(BaseItemTypesKey=sanctuary), {"Id": "Selected"}) == 16
    beach = {"Id": "Metadata/Items/Maps/MapWorldsBeach"}
    assert parser._get_map_series_tier(Row(BaseItemTypesKey=beach), {"Id": "Selected"}) == 0
    index[42]["SelectedTier"] = 12
    assert parser._get_map_series_tier(Row(BaseItemTypesKey=beach), {"Id": "Selected"}) == 12
    # A missing row wins even for an off-atlas map.
    index.clear()
    assert parser._get_map_series_tier(Row(BaseItemTypesKey=sanctuary), {"Id": "Selected"}) == 0
    assert lookups == [("MapSeriesTiers.dat64", "MapsKey")] * 5
