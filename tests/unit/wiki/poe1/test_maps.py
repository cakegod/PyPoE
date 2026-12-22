"""Map export cases that don't require an installed game."""

from collections import UserDict
from dataclasses import dataclass, field
from io import BytesIO
from types import SimpleNamespace
from typing import TYPE_CHECKING, ClassVar, cast

import pytest
from PIL import Image

from pypoe.export.options import BuilderOptions
from pypoe.wiki.poe1.maps import MapsParser
lazy from tests._native import Native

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


@pytest.mark.shared_native
def test_harbinger_map_name_falls_back_to_english_labels(
    native: Native | None, parser: _TestMapsParser
) -> None:
    parser.lang = "French"
    item: dict[str, object] = {
        "Id": "Metadata/Items/Maps/MapWorldsHarbingerLow",
        "Name": "Carte Harbinger",
    }
    assert parser.format_map_name(item) == "Carte Harbinger (Low Tier)"
    if native is not None:
        assert native("maps.name", parser.lang, item) == "Carte Harbinger (Low Tier)"


@pytest.mark.shared_native
def test_map_tablet_images_decode_dds_for_non_png_conversion(
    native: Native | None, parser: _TestMapsParser, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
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
    if native is not None:
        out = tmp_path / "native"
        out.mkdir()
        assert native("maps.tablets", row, {"base.dds": data}, "md5sum", str(out)) == [
            ["base.dds"],
            {key: (image.tobytes().hex() if image else None) for key, image in images.items()},
        ]
        assert (out / "Base.md5sum").read_bytes() == (tmp_path / "Base.md5sum").read_bytes()


@pytest.mark.shared_native
def test_map_tablet_images_decode_once_for_png_conversion(
    native: Native | None, parser: _TestMapsParser, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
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
    if native is not None:
        out = tmp_path / "native"
        out.mkdir()
        assert native("maps.tablets", row, {"base.dds": data}, "png", str(out)) == [
            ["base.dds"],
            {key: (image.tobytes().hex() if image else None) for key, image in images.items()},
        ]
        with Image.open(out / "Base.png") as converted:
            assert converted.tobytes() == base_image.tobytes()


@dataclass(frozen=True, slots=True)
class _MapExportCase:
    mode: str
    item_id: str
    tier: int
    color: bool = field(kw_only=True)
    composite: bool = field(kw_only=True)


def _skip_row(row: dict[str, object]) -> bool:
    return row["Id"] == "skipped"


def _noop(*_: object) -> None:
    return None


@dataclass(slots=True)
class _MapExportHarness:
    parser: _TestMapsParser
    monkeypatch: pytest.MonkeyPatch
    tmp_path: Path
    case: _MapExportCase
    store_images: bool
    events: list[tuple[object, ...]] = field(default_factory=list)
    tablets: dict[str, Image.Image | None] = field(default_factory=lambda: {"Base": None})
    series: dict[str, object] = field(
        default_factory=lambda: {"Id": "Sample", "Name": "Sample Series"}
    )
    item: dict[str, object] = field(default_factory=dict)
    missing_icon: dict[str, object] = field(default_factory=dict)
    expected_titles: tuple[str, ...] = ()

    def configure(self) -> None:
        parser = self.parser
        parser.parsed_args = BuilderOptions(game=1, store_images=self.store_images)
        parser.lang = "English"
        self.monkeypatch.setattr(parser, "_img_path", self.tmp_path, raising=False)
        self.item = {"Id": self.case.item_id, "Name": "Example"}
        if self.store_images:
            self.item["ItemVisualIdentity"] = {"DDSFile": "example.dds"}
        self.missing_icon = {"Id": "missing", "Name": "Missing"}
        if self.store_images:
            self.missing_icon["ItemVisualIdentity"] = {"DDSFile": ""}
        self._install_base_mocks()
        if self.case.mode == "map_key":
            self._configure_map_keys()
        else:
            self._configure_legacy()

    def _install_base_mocks(self) -> None:
        parser = self.parser
        events = self.events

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
            return self.tablets

        def no_op(*_: object) -> None:
            return None

        monkeypatch = self.monkeypatch
        monkeypatch.setattr(
            parser, "file_system", SimpleNamespace(get_file=file_data), raising=False
        )
        monkeypatch.setattr(parser, "_image_init", image_init)
        monkeypatch.setattr(parser, "_get_map_tablet_images", get_tablets)
        monkeypatch.setattr(parser, "_get_map_icon_process", icon_process)
        monkeypatch.setattr(parser, "_write_dds", write_dds)
        monkeypatch.setattr(parser, "_process_base_item_type", no_op)

    def _configure_map_keys(self) -> None:
        parser = self.parser
        key: dict[str, object] = {"BaseItemType": self.item}
        if self.store_images:
            key["MapTier"] = _LEGACY_TIER
        self.monkeypatch.setattr(
            parser,
            "rr",
            {
                "MapKeys.dat64": [
                    key,
                    {"BaseItemType": self.missing_icon},
                    {"BaseItemType": {"Id": "skipped", "Name": "Skipped"}},
                ],
            },
            raising=False,
        )
        self.monkeypatch.setattr(parser, "_in_skip_list", _skip_row)

        def type_map_key(data: dict[str, object], _: object) -> None:
            data.update(map_tier=_LEGACY_TIER, map_area_level=83)

        self.monkeypatch.setattr(parser, "_type_map_key", type_map_key)
        self.expected_titles = ("Example",)

    def _configure_legacy(self) -> None:
        parser = self.parser
        legacy_rows: list[dict[str, object]] = [
            {
                "BaseItemTypesKey": self.item,
                "Tier": 1,
                "Unique_WorldAreasKey": {"Id": "unique"},
            },
            {
                "BaseItemTypesKey": self.missing_icon,
                "Tier": 1,
                "Unique_WorldAreasKey": None,
            },
            {
                "BaseItemTypesKey": {"Id": "duplicate", "Name": "Duplicate"},
                "Tier": 1,
            },
        ]

        def is_legacy(_: dict[str, object]) -> bool:
            return self.case.mode == "legacy"

        def series_tier(*_: object) -> int:
            return _NECROPOLIS_TIER

        def conflict_name(_: object, row: dict[str, object], _lang: str) -> str | None:
            return None if row["Id"] == "duplicate" else str(row["Name"]) + " page"

        monkeypatch = self.monkeypatch
        for row in legacy_rows:
            row["MapGeneration"] = 4
        monkeypatch.setattr(parser, "rr", {"Maps.dat64": legacy_rows}, raising=False)
        monkeypatch.setattr(parser, "_in_skip_list", _skip_row)
        monkeypatch.setattr(parser, "_is_legacy_series", is_legacy)
        monkeypatch.setattr(parser, "_get_map_series_tier", series_tier)
        monkeypatch.setattr(parser, "_type_map", _noop)
        monkeypatch.setattr(parser, "_process_name_conflicts", conflict_name)
        self.expected_titles = ("Map:Example (Sample Series)", "Map:Example page")

    def export(self) -> ExporterResult:
        if self.case.mode == "map_key":
            export = self.parser.export_map_keys
        else:
            export = self.parser.export_legacy_maps
        if self.store_images:
            with pytest.warns(UserWarning, match='Missing inventory icon for "Missing"'):
                return export(self.series)
        return export(self.series)

    def assert_pages(self, result: ExporterResult) -> None:
        assert [page.out_file for page in result] == ["map_Example.txt", "map_Missing.txt"]
        page = result[0]
        case = self.case
        assert page.game == 1
        assert page.identity == ("maps", f"{case.item_id}#Sample")
        assert page.titles == self.expected_titles
        is_skipped = self.parser.skips_compositing(case.item_id)
        icon_name = "Example" if is_skipped else "Example (Sample Series)"
        icon_field = "inventory_icon" if is_skipped else "map_series_icon"
        fields = page.fields
        assert fields
        assert (fields["map_tier"], fields["map_area_level"]) == (case.tier, 67 + case.tier)
        assert fields["map_series"] == "Sample Series"
        assert fields[icon_field] == icon_name
        if case.mode != "map_key":
            assert fields["unique_map_area_level"] == 67 + case.tier
            assert fields["drop_level"] == (58 if case.tier == 1 else 66 + case.tier)

    def assert_events(self) -> None:
        if not self.store_images:
            assert self.events == []
            return
        case = self.case
        is_skipped = self.parser.skips_compositing(case.item_id)
        icon_name = "Example" if is_skipped else "Example (Sample Series)"
        prefix: list[tuple[object, ...]] = [("init", self.parser.parsed_args)]
        if case.mode != "legacy":
            prefix.append(("tablets", self.series))
        assert self.events == [
            *prefix,
            ("read", "example.dds"),
            (
                "process",
                case.tier,
                self.item,
                case.color,
                case.composite,
                None if case.mode == "legacy" else self.tablets,
            ),
            (
                "write",
                str(self.tmp_path / f"{icon_name} inventory icon.dds"),
                b"dds",
                "icon processor",
            ),
        ]


@pytest.mark.parametrize(
    "case",
    [
        _MapExportCase("legacy", "example", 1, color=False, composite=False),
        _MapExportCase("series", "example", 12, color=True, composite=True),
        _MapExportCase(
            "series",
            "Metadata/Items/Maps/MapWorldsSynthesisedWorld",
            12,
            color=False,
            composite=False,
        ),
        _MapExportCase(
            "series", "Metadata/Items/Maps/MapWorldsVaalTemple", 12, color=False, composite=True
        ),
        _MapExportCase(
            "series", "Metadata/Items/Maps/MapWorldsTrialmaster", 12, color=False, composite=False
        ),
        _MapExportCase(
            "series", "Metadata/Items/Maps/MapWorldsSanctuary", 12, color=True, composite=True
        ),
        _MapExportCase(
            "series",
            "Metadata/Items/Maps/MapWorldsCourtyardOfWasting",
            12,
            color=False,
            composite=True,
        ),
        _MapExportCase("map_key", "example", 16, color=False, composite=True),
        _MapExportCase(
            "map_key", "Metadata/Items/Maps/MapKeyVaalTemple", 16, color=False, composite=False
        ),
    ],
)
@pytest.mark.parametrize("store_images", [True, False])
@pytest.mark.shared_native
def test_map_export(
    native: Native | None,
    parser: _TestMapsParser,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    case: _MapExportCase,
    *,
    store_images: bool,
) -> None:
    harness = _MapExportHarness(parser, monkeypatch, tmp_path, case, store_images)
    harness.configure()
    result = harness.export()
    harness.assert_pages(result)
    harness.assert_events()
    if native is not None:
        from tests._native import _transport

        actual = native(
            "maps.export",
            case.mode,
            case.tier,
            harness.series,
            [harness.item, harness.missing_icon],
            store_images,
            str(tmp_path),
        )
        page = result[0]
        assert page.fields
        keys = [
            "map_series",
            "map_tier",
            "map_area_level",
            "drop_level",
            "unique_map_area_level",
            "inventory_icon",
            "map_series_icon",
        ]
        assert actual == _transport(
            [
                [r.out_file for r in result],
                page.game,
                page.identity,
                page.titles,
                {k: page.fields[k] for k in keys if k in page.fields},
                harness.events,
            ]
        )


@pytest.mark.shared_native
def test_map_series_tier_uses_metadata_columns_and_carries_forward_off_atlas(
    native: Native | None, parser: _TestMapsParser, monkeypatch: pytest.MonkeyPatch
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
    if native is not None:
        assert native(
            "maps.tiers",
            list(Spec.fields),
            "Selected",
            42,
            [
                [None, [16, 0]],
                [sanctuary, [16, 0]],
                [beach, [16, 0]],
                [beach, [16, 12]],
                [sanctuary, None],
            ],
        ) == [[0, 16, 0, 12, 0], [list(pair) for pair in lookups]]
