"""Resolve PoE 1 images by game identity, including variant-specific names."""

from dataclasses import dataclass
from io import BytesIO
from typing import TYPE_CHECKING, Protocol, TypeGuard, cast, override

import pytest
from PIL import Image

from pypoe.cli.frontend import main_cli
from pypoe.export.context import DataContext
from pypoe.export.options import BuilderOptions
from pypoe.game.constants.poe1 import ATTRIBUTES, GemStyles, ItemVisualCompositions
from pypoe.game.formats.dat import DatRecord, Table
from pypoe.game.formats.identity import Language
from pypoe.game.storage.filesystem import FileSystem
from pypoe.wiki import artwork
from pypoe.wiki.assets import article_art
from pypoe.wiki.images import Artwork
from pypoe.wiki.poe1.incursion import IncursionRoomParser
from pypoe.wiki.poe1.items import GEM_OVERLAYS, ItemsParser
from pypoe.wiki.poe1.maps import MapsParser
lazy from tests._native import Native

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from pypoe.game.schemas.fields import Specification
    from pypoe.game.storage.bundle import Index


def _render_artwork(client: DataContext, art: Artwork) -> tuple[bytes, tuple[int, int]]:
    render = cast(
        "Callable[[DataContext, Artwork], tuple[bytes, tuple[int, int]]]",
        vars(artwork)["_render"],
    )
    return render(client, art)


@dataclass(frozen=True, slots=True)
class _ArtCase:
    name: str
    table: str
    row: dict[str, object]
    field: str
    stem: str
    role: str


_GET_FILE_CALL_COUNT = 2
_NECROPOLIS_GENERATION = 4
_OVERLAY_STYLES = frozenset(GEM_OVERLAYS)


class _TableFactory(Protocol):
    def __call__(self, specification: Specification) -> object: ...


class _BytesCall:
    def __init__(self) -> None:
        self.return_value: bytes | None = None
        self.side_effect: Callable[[str], bytes] | None = None
        self.calls: list[str] = []

    @property
    def call_count(self) -> int:
        return len(self.calls)

    def __call__(self, path: str) -> bytes:
        self.calls.append(path)
        if self.side_effect is not None:
            return self.side_effect(path)
        return self.return_value if self.return_value is not None else b""

    def reset_mock(self) -> None:
        self.calls.clear()

    def assert_called_once_with(self, path: str) -> None:
        if self.calls != [path]:
            raise AssertionError(f"Expected one call with {path!r}, got {self.calls!r}")

    def assert_not_called(self) -> None:
        if self.calls:
            raise AssertionError(f"Expected no calls, got {self.calls!r}")


class _RawCall:
    def __init__(self) -> None:
        self.side_effect: Callable[[bytes], bytes] | None = None

    def __call__(self, value: bytes) -> bytes:
        return self.side_effect(value) if self.side_effect is not None else value


class _FakeIndex:
    @staticmethod
    def get_file_record(path: str) -> object:
        del path
        return None


class _FakeFS(FileSystem):
    index: Index | None
    dds_call: _BytesCall
    get_file_call: _BytesCall
    extract_dds_call: _RawCall

    def __init__(self) -> None:
        super().__init__("")
        self.index = None
        self.dds_call = _BytesCall()
        self.get_file_call = _BytesCall()
        self.extract_dds_call = _RawCall()

    @override
    def dds(self, path: str) -> bytes:
        return self.dds_call(path)

    @override
    def get_file(self, path: str) -> bytes:
        return self.get_file_call(path)

    @override
    def extract_dds(self, data: bytes) -> bytes:
        return self.extract_dds_call(data)


def _is_object_dict(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


def _add(client: DataContext, name: str, *rows: object) -> Table:
    add = getattr(client.rr, "add", None)
    if not callable(add):
        raise TypeError("The test table factory has no add method")
    table = add(name, *rows)
    if not isinstance(table, Table):
        raise TypeError("The test table factory did not return a Table")
    return table


def _fs(client: DataContext) -> _FakeFS:
    fs = client.file_system
    if not isinstance(fs, _FakeFS):
        raise TypeError("The test client has no fake file system")
    return fs


@pytest.fixture
def client(
    tmp_path: Path, dat_tables: _TableFactory, monkeypatch: pytest.MonkeyPatch
) -> DataContext:
    context = DataContext(str(tmp_path), Language("English"), game=1)
    monkeypatch.setattr(context, "rr", dat_tables(context.specification), raising=False)
    fs = _FakeFS()
    monkeypatch.setattr(context, "file_system", fs, raising=False)
    monkeypatch.setattr(fs, "index", _FakeIndex())
    return context


class _TestItemsParser(ItemsParser):
    def icon_process(
        self, infobox: dict[str, object], item: DatRecord
    ) -> Callable[[Image.Image], Image.Image] | None:
        return self._get_icon_process(infobox, item)


class _TestMapsParser(MapsParser):
    def map_icon_process(
        self,
        map_tier: int,
        item: object,
        *,
        do_coloring: bool,
        do_compositing: bool,
        tablet_images: dict[str, Image.Image | None],
    ) -> Callable[[Image.Image], Image.Image]:
        return self._get_map_icon_process(
            map_tier,
            item,
            do_coloring=do_coloring,
            do_compositing=do_compositing,
            tablet_images=tablet_images,
        )


@pytest.mark.parametrize(
    "case",
    [
        _ArtCase(
            "Mastery",
            "PassiveSkillMasteryGroups",
            {"Art": {"InactiveIcon": "Art/Cold.dds"}},
            "icon",
            "Cold",
            "mastery_icon",
        ),
        _ArtCase(
            "Area",
            "WorldAreas",
            {"LoadingScreens": ["Art/Cold.dds"]},
            "loading_screen",
            "Cold",
            "loading_screen",
        ),
        _ArtCase(
            "Passive skill",
            "PassiveSkills",
            {"Icon_DDSFile": "Art/Cold.dds"},
            "icon",
            "Cold",
            "passive_icon",
        ),
        _ArtCase(
            "Passive skill|alternate_tree=Old",
            "AlternatePassiveSkills",
            {"DDSIcon": "Art/2DArt/SkillIcons/passives/Old/Cold.dds"},
            "icon",
            "Cold (Old)",
            "passive_icon",
        ),
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("art_backend")
def test_direct_art_uses_the_matching_template_and_client_filename(
    client: DataContext,
    case: _ArtCase,
) -> None:
    assert _add(client, case.table + ".dat64", {"Id": "ice", **case.row}) is not None
    text = "{{" + case.name + "|id=ice|" + case.field + "=" + case.stem + "}}"
    [icon] = article_art(client, text)
    assert icon.path.endswith("/Cold.dds")
    assert icon.role == case.role
    suffix = "passive skill icon" if case.role == "passive_icon" else case.role.replace("_", " ")
    assert icon.name == f"{case.stem} {suffix}.png"
    with pytest.raises(ValueError, match="differs"):
        pytest.fail(str(list(article_art(client, text.replace(case.stem, "Other")))))


@pytest.mark.shared_native
@pytest.mark.usefixtures("art_backend")
def test_transfigured_skill_reuses_the_base_icon_only_for_the_same_texture(
    client: DataContext,
) -> None:
    active: dict[str, object] = {
        "DisplayedName": "Ice Nova of Frostbolts",
        "Icon_DDSFile": "Art/Ice.dds",
        "TransfigureBase": {"DisplayedName": "Ice Nova", "Icon_DDSFile": "Art/Ice.dds"},
    }
    assert _add(client, "GrantedEffects.dat64", {"Id": "Nova1", "ActiveSkill": active}) is not None
    page = "{{Skill|skill_id=Nova1|skill_icon=Ice Nova}}"
    assert list(article_art(client, page)) == [
        Artwork("Ice Nova skill icon.png", "Art/Ice.dds", "skill_icon")
    ]
    active["Icon_DDSFile"] = "Art/Other.dds"
    with pytest.raises(ValueError, match="differs"):
        pytest.fail(str(list(article_art(client, page))))
    [icon] = article_art(client, "{{Skill|skill_id=Nova1}}")
    assert icon.name == "Ice Nova of Frostbolts skill icon.png"


def dds(image: Image.Image) -> bytes:
    buf = BytesIO()
    image.save(buf, format="DDS")
    return buf.getvalue()


def add_item(client: DataContext, kind: str, comp: int) -> DatRecord:
    [item] = _add(
        client,
        "BaseItemTypes.dat64",
        {
            "Id": "Metadata/Ice",
            "Name": "Ice",
            "ItemClassesKey": {"Id": kind},
            "ItemVisualIdentity": {"DDSFile": "Art/Ice.dds", "Composition": comp},
        },
    )
    return item


@pytest.mark.parametrize(("comp", "dimensions"), [(0, (312, 156)), (1, (78, 156))])
@pytest.mark.shared_native
@pytest.mark.usefixtures("art_backend")
def test_client_inventory_layers_match_the_local_png_and_ignore_editor_aliases(
    client: DataContext, comp: int, dimensions: tuple[int, int]
) -> None:
    item = add_item(client, "Flask", comp)
    image = Image.new("RGBA", (640, 320), "green")
    image.paste((50, 80, 40, 120), (78, 0, 156, 156))
    _fs(client).dds_call.return_value = dds(image)
    text = "{{Item|metadata_id=Metadata/Ice|class_id=Flask}}"
    [icon] = article_art(client, text)
    assert icon.name == "Ice inventory icon.png"
    data, size = _render_artwork(client, icon)
    assert size == dimensions
    parser = object.__new__(_TestItemsParser)
    local = parser.icon_process({}, item)
    assert local is not None
    assert Image.open(BytesIO(data)).tobytes() == local(image).tobytes()
    assert not list(article_art(client, text[:-2] + "|inventory_icon=Shared}}"))
    with pytest.raises(ValueError, match="rarity"):
        pytest.fail(str(list(article_art(client, text[:-2] + "|rarity_id=unique}}"))))


@pytest.mark.parametrize("style", list(GemStyles))
@pytest.mark.shared_native
@pytest.mark.usefixtures("art_backend")
def test_gem_art_rebuilds_the_exact_style_from_the_reviewed_variant(
    client: DataContext, style: GemStyles, monkeypatch: pytest.MonkeyPatch
) -> None:
    item = add_item(client, "Active Skill Gem", ItemVisualCompositions.GEM)
    name = "" if style == GemStyles.DEFAULT else "Ice of Winter"
    grant = {"Id": "IceA", "Attribute": ATTRIBUTES.INTELLIGENCE, "ActiveSkill": None}
    effect = {"Name": name, "GrantedEffect": grant, "ItemColor": int(style)}
    assert (
        _add(client, "SkillGems.dat64", {"BaseItemTypesKey": 0, "GemVariants": [effect]})
        is not None
    )
    texture = Image.new("RGBA", (234, 78))
    texture.paste((20, 40, 75, 180), (156, 0, 234, 78))
    texture.paste((18, 200, 30, 222), (5, 5, 20, 20))
    overlay = Image.new("RGBA", (78, 78), "red")
    _fs(client).dds_call.side_effect = lambda path: dds(
        texture if path == "Art/Ice.dds" else overlay
    )
    field = "base_item_id" if name else "metadata_id"
    text = "{{Item|class_id=Active Skill Gem|" + field + "=Metadata/Ice|skill_id=IceA}}"
    [art] = article_art(client, text)
    assert art.name == (name or "Ice") + " inventory icon.png"
    assert art.source == ("Art/Ice.dds", "inventory_icon", "Metadata/Ice#IceA")
    data, size = _render_artwork(client, Artwork(art.name, *art.source))
    assert size == (78, 78)
    parser = object.__new__(_TestItemsParser)
    monkeypatch.setattr(parser, "file_system", client.file_system, raising=False)
    _fs(client).dds_call.reset_mock()
    local = parser.icon_process({"primary_attribute": grant["Attribute"], "gem_style": style}, item)
    assert local is not None
    assert Image.open(BytesIO(data)).tobytes() == local(texture).tobytes()
    if style in _OVERLAY_STYLES:
        _fs(client).dds_call.assert_called_once_with(GEM_OVERLAYS[style])
    else:
        _fs(client).dds_call.assert_not_called()
    with pytest.raises(ValueError, match="unique client gem"):
        pytest.fail(str(list(article_art(client, text.replace("IceA", "IceB")))))


@pytest.mark.shared_native
@pytest.mark.usefixtures("art_backend")
def test_unknown_inventory_and_gem_codes_do_not_fall_back_to_default_art(
    client: DataContext,
) -> None:
    item = add_item(client, "Active Skill Gem", 99)
    grant = {"Id": "IceA", "Attribute": ATTRIBUTES.INTELLIGENCE, "ActiveSkill": None}
    effect = {"Name": "", "GrantedEffect": grant, "ItemColor": 98}
    assert (
        _add(client, "SkillGems.dat64", {"BaseItemTypesKey": 0, "GemVariants": [effect]})
        is not None
    )
    text = "{{Item|class_id=Active Skill Gem|metadata_id=Metadata/Ice|skill_id=IceA}}"
    with pytest.raises(ValueError, match="99"):
        pytest.fail(str(list(article_art(client, text))))
    visual = item["ItemVisualIdentity"]
    assert _is_object_dict(visual)
    visual["Composition"] = ItemVisualCompositions.GEM
    [art] = article_art(client, text)
    _fs(client).dds_call.return_value = dds(Image.new("RGBA", (234, 78)))
    with pytest.raises(ValueError, match="98"):
        pytest.fail(str(_render_artwork(client, art)))


@pytest.mark.shared_native
@pytest.mark.usefixtures("art_backend")
def test_card_art_is_separate_from_inventory_and_never_uses_an_editor_alias(
    client: DataContext,
) -> None:
    assert add_item(client, "DivinationCard", ItemVisualCompositions.DIVCARD) is not None
    assert (
        _add(client, "DivinationCardArt.dat64", {"BaseItemTypesKey": 0, "ArtFile": "Art/Test"})
        is not None
    )
    text = "{{Item|metadata_id=Metadata/Ice|class_id=DivinationCard}}"
    card, icon = article_art(client, text)
    assert card == Artwork(
        "Ice card art.png", "Art/Textures/Interface/2D/DivinationCards/Test.dds", "card_art"
    )
    assert icon.name == "Ice inventory icon.png"
    _fs(client).dds_call.return_value = dds(Image.new("RGBA", (512, 512), "green"))
    assert _render_artwork(client, card)[1] == (390, 280)
    assert list(article_art(client, text[:-2] + "|card_art=Other}}")) == [icon]


@pytest.mark.shared_native
@pytest.mark.usefixtures("art_backend")
def test_incursion_review_crops_the_same_rectangle_as_local_export(
    client: DataContext, tmp_path: Path
) -> None:
    path = "Art/2DArt/UIImages/InGame/Incursion/Rooms/Palace"
    [room] = _add(client, "IncursionRooms.dat64", {"Id": "Room", "Name": "Room", "UIIcon": path})
    atlas = Image.new("RGBA", (18, 30))
    atlas.paste("red", (1, 2, 12, 16))
    fs = _fs(client)
    fs.get_file_call.side_effect = {
        "Art/UIImages1.txt": f'"{path}" "Art/Atlas.dds" 1 2 12 16'.encode("utf-16"),
        "Art/Atlas.dds": dds(atlas),
    }.__getitem__
    fs.extract_dds_call.side_effect = lambda value: value
    fs.dds_call.return_value = dds(atlas)

    source = object.__new__(IncursionRoomParser)
    source.data_context = client
    source.base_path = tmp_path
    source.file_system = fs
    [draft] = source.export(BuilderOptions(store_images=True), [room])
    [art] = article_art(client, draft.text)
    assert art == Artwork("Palace incursion room icon.png", "Art/Atlas.dds", "incursion_icon", path)
    png, size = _render_artwork(client, art)
    assert size == (11, 14)
    assert png == (tmp_path / "img" / art.name).read_bytes()
    assert fs.get_file_call.call_count == _GET_FILE_CALL_COUNT
    with pytest.raises(ValueError, match="differs"):
        pytest.fail(str(list(article_art(client, draft.text.replace("Palace", "Other")))))
    fs.dds_call.return_value = dds(Image.new("RGBA", (11, 14)))
    with pytest.raises(ValueError, match="outside"):
        pytest.fail(str(_render_artwork(client, art)))


@pytest.mark.shared_native
def test_incursion_cli_exports_distinct_rectangles_from_one_atlas(
    native: Native | None, client: DataContext, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = "Art/2DArt/UIImages/InGame/Incursion/Rooms/"
    filename = "Art/Atlas.dds"
    _ = _add(
        client,
        "IncursionRooms.dat64",
        *({"Id": name, "Name": name, "UIIcon": base + name} for name in ("Palace", "Garden")),
    )
    atlas = Image.new("RGBA", (16, 20))
    atlas.paste("red", (0, 0, 7, 9))
    atlas.paste("green", (7, 9, 14, 18))
    fs = _fs(client)
    fs.get_file_call.side_effect = {
        "Art/UIImages1.txt": (
            f'"{base}Palace" "{filename}" 0 0 7 9\r\n"{base}Garden" "{filename}" 7 9 14 18\r\n'
        ).encode("utf-16"),
        filename: dds(atlas),
    }.__getitem__
    monkeypatch.setattr(client, "quantifiers", {})

    def context(*_args: object, **_kwargs: object) -> DataContext:
        return client

    monkeypatch.setattr("pypoe.export.context.DataContext", context)
    image_dir = tmp_path / "icons"
    assert (
        main_cli(
            [
                "incursion",
                "export",
                "--offline",
                "--all",
                "--data-dir",
                str(tmp_path),
                "--images-dir",
                str(image_dir),
                "--image-format",
                "png",
            ]
        )
        == 0
    )
    assert fs.get_file_call.calls == ["Art/UIImages1.txt", filename]
    for name, colour in (("Palace", "red"), ("Garden", "green")):
        with Image.open(image_dir / f"{name} incursion room icon.png") as icon:
            assert icon.tobytes() == Image.new("RGBA", (7, 9), colour).tobytes()
    if native is not None:
        from tests._native import _transport
        from tests.unit.wiki._projection import client as describe

        out = tmp_path / "native"
        assert fs.get_file_call.side_effect
        files = {key: fs.get_file_call.side_effect(key) for key in ["Art/UIImages1.txt", filename]}
        assert (
            native("art.incursion", _transport(describe(client)), files, str(out))
            == fs.get_file_call.calls
        )
        for path in image_dir.iterdir():
            with Image.open(out / path.name) as actual, Image.open(path) as expected:
                assert actual.tobytes() == expected.tobytes()


@pytest.mark.parametrize(
    ("kind", "generation", "series", "plate"),
    [
        ("Map", 2, "Map2", ""),
        ("Map", 3, "MapAtlas", ""),
        ("Map", 4, "Necropolis", "Shaper"),
        ("MapKey", None, "Faridun", "Base"),
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("art_backend")
def test_map_review_uses_the_client_generation_tier_and_plate(
    client: DataContext, kind: str, generation: int | None, series: str, plate: str
) -> None:
    label = "Archive" if generation in {2, 3} else "Mirage" if kind == "MapKey" else series
    modifiers = [{"Id": "MapShaperInfluence"}] if plate == "Shaper" else []
    [item] = _add(
        client,
        "BaseItemTypes.dat64",
        {
            "Id": "Metadata/Ice",
            "Name": "Ice",
            "ItemClassesKey": {"Id": kind},
            "ItemVisualIdentity": {"DDSFile": "Art/Ice.dds"},
            "Implicit_ModsKeys": modifiers,
        },
    )
    plates = {"BaseIcon_DDSFile": "Art/Base.dds", "Shaper_DDSFile": "Art/Shaper.dds"}
    assert (
        _add(
            client,
            "MapSeries.dat64",
            {"Id": "Map2", "Name": "Archive"},
            {"Id": "MapAtlas", "Name": "Archive"},
            {"Id": "Necropolis", "Name": "Necropolis", **plates},
            {"Id": "Faridun", "Name": "Mirage", **plates},
        )
        is not None
    )
    assert (
        _add(client, "Maps.dat64", {"BaseItemTypesKey": 0, "MapGeneration": generation, "Tier": 1})
        is not None
    )
    assert _add(client, "MapKeys.dat64", {"BaseItemType": 0, "MapTier": 14}) is not None
    assert _add(client, "MapSeriesTiers.dat64", {"MapsKey": 0, "NecropolisTier": 12}) is not None
    text = (
        "{{Item|metadata_id=Metadata/Ice"
        f"|class_id={kind}|map_series={label}|map_series_icon=Ice ({label})"
        "}}"
    )
    [art] = article_art(client, text)
    assert art == Artwork(
        f"Ice ({label}) inventory icon.png", "Art/Ice.dds", "map_icon", f"Metadata/Ice#{series}"
    )
    sigil = Image.new("RGBA", (78, 78))
    sigil.paste("white", (5, 5, 10, 10))
    base = Image.new("RGBA", (78, 78), "blue")
    shaper = Image.new("RGBA", (78, 78), "green")
    _fs(client).dds_call.side_effect = {
        "Art/Ice.dds": dds(sigil),
        "Art/Base.dds": dds(base),
        "Art/Shaper.dds": dds(shaper),
    }.__getitem__
    png, size = _render_artwork(client, art)
    assert size == (78, 78)
    processor = _TestMapsParser(client.base_path, context=client).map_icon_process(
        12,
        item,
        do_coloring=generation == _NECROPOLIS_GENERATION,
        do_compositing=bool(plate),
        tablet_images={"Shaper": shaper, "Base": base},
    )
    actual = Image.open(BytesIO(png))
    assert actual.tobytes() == processor(sigil).tobytes()
    assert (actual.getpixel((5, 5)) != (255, 255, 255, 255)) == (
        generation == _NECROPOLIS_GENERATION
    )
    assert _fs(client).dds_call.call_count == 1 + bool(plate)
    with pytest.raises(ValueError, match="differs"):
        pytest.fail(str(list(article_art(client, text.replace("Ice (", "Other (")))))
    with pytest.raises(ValueError, match="unique map series"):
        pytest.fail(str(list(article_art(client, text.replace(label, "Unknown")))))
    if kind == "MapKey":
        assert (
            _add(
                client,
                "MapSeries.dat64",
                {"Id": "Faridun", "Name": label},
                {"Id": "Another", "Name": label},
            )
            is not None
        )
        with pytest.raises(ValueError, match="unique map series"):
            pytest.fail(str(list(article_art(client, text))))


@pytest.mark.shared_native
def test_current_atlas_carries_node_files_without_reading_textures(
    native: Native | None,
    client: DataContext,
) -> None:
    assert _add(client, "MapSeries.datc64", {"Id": "Faridun", "Name": "Mirage"}) is not None
    assert _add(client, "MapSeriesTiers.dat64") is not None
    assert (
        _add(
            client,
            "AtlasNode.dat64",
            {"Id": "Ice", "Tier": 12, "Node_DDSFile": "Art/Cold.dds"},
            {"Id": "Old", "Tier": 0},
        )
        is not None
    )
    parser = MapsParser(client.base_path, context=client)
    [module] = parser.export_atlas_nodes(BuilderOptions(game=1))
    assert module.title == "Module:Atlas/nodes_Faridun"
    assert module.files == (("Ice.png", "Art/Cold.dds"),)
    _fs(client).dds_call.assert_not_called()
    _fs(client).get_file_call.assert_not_called()
    if native is not None:
        from tests._native import _transport
        from tests.unit.wiki._projection import client as describe

        assert native("art.nodes", _transport(describe(client))) == [
            module.title,
            [list(row) for row in module.files],
            [],
        ]
