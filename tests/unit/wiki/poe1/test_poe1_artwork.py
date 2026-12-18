"""Resolve PoE 1 images by game identity, including variant-specific names."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Protocol
from unittest.mock import Mock

import pytest
from PIL import Image

from PyPoE.export.context import DataContext
from PyPoE.export.options import BuilderOptions
from PyPoE.game.constants.poe1 import ATTRIBUTES, GEM_STYLES, ITEM_VISUAL_COMPOSITIONS
from PyPoE.game.formats.dat import DatRecord, Table
from PyPoE.game.formats.identity import Language
from PyPoE.game.schemas.fields import Specification
from PyPoE.game.source.cdn_filesystem import CdnFileSystem
from PyPoE.wiki.artwork import _render
from PyPoE.wiki.assets import article_art
from PyPoE.wiki.images import Artwork
from PyPoE.wiki.poe1.incursion import IncursionRoomParser
from PyPoE.wiki.poe1.items import GEM_OVERLAYS, ItemsParser
from PyPoE.wiki.poe1.maps import MapsParser


class _TableFactory(Protocol):
    def __call__(self, specification: Specification) -> object: ...


def _add(client: DataContext, name: str, *rows: object) -> Table:
    add = getattr(client.rr, "add", None)
    if not callable(add):
        msg = "The test table factory has no add method"
        raise TypeError(msg)
    table = add(name, *rows)
    if not isinstance(table, Table):
        msg = "The test table factory did not return a Table"
        raise TypeError(msg)
    return table


def _fs(client: DataContext) -> Mock:
    fs = client.file_system
    if not isinstance(fs, Mock):
        msg = "The test client has no mock file system"
        raise TypeError(msg)
    return fs


@pytest.fixture
def client(tmp_path: Path, dat_tables: _TableFactory) -> DataContext:
    context = DataContext(str(tmp_path), Language("English"), game=1)
    context.rr = dat_tables(context.specification)
    context.file_system = Mock(spec=CdnFileSystem)
    _fs(context).index = Mock()
    return context


@pytest.mark.parametrize(
    ("name", "table", "row", "field", "stem", "role"),
    [
        (
            "Mastery",
            "PassiveSkillMasteryGroups",
            {"Art": {"InactiveIcon": "Art/Cold.dds"}},
            "icon",
            "Cold",
            "mastery_icon",
        ),
        (
            "Area",
            "WorldAreas",
            {"LoadingScreens": ["Art/Cold.dds"]},
            "loading_screen",
            "Cold",
            "loading_screen",
        ),
        (
            "Passive skill",
            "PassiveSkills",
            {"Icon_DDSFile": "Art/Cold.dds"},
            "icon",
            "Cold",
            "passive_icon",
        ),
        (
            "Passive skill|alternate_tree=Old",
            "AlternatePassiveSkills",
            {"DDSIcon": "Art/2DArt/SkillIcons/passives/Old/Cold.dds"},
            "icon",
            "Cold (Old)",
            "passive_icon",
        ),
    ],
)
def test_direct_art_uses_the_matching_template_and_client_filename(
    client: DataContext,
    name: str,
    table: str,
    row: dict[str, object],
    field: str,
    stem: str,
    role: str,
) -> None:
    _ = _add(client, table + ".dat64", {"Id": "ice", **row})
    text = "{{" + name + "|id=ice|" + field + "=" + stem + "}}"
    [icon] = article_art(client, text)
    assert icon.path.endswith("/Cold.dds")
    assert icon.role == role
    suffix = "passive skill icon" if role == "passive_icon" else role.replace("_", " ")
    assert icon.name == f"{stem} {suffix}.png"
    with pytest.raises(ValueError, match="differs"):
        _ = list(article_art(client, text.replace(stem, "Other")))


def test_transfigured_skill_reuses_the_base_icon_only_for_the_same_texture(
    client: DataContext,
) -> None:
    active: dict[str, object] = {
        "DisplayedName": "Ice Nova of Frostbolts",
        "Icon_DDSFile": "Art/Ice.dds",
        "TransfigureBase": {"DisplayedName": "Ice Nova", "Icon_DDSFile": "Art/Ice.dds"},
    }
    _ = _add(client, "GrantedEffects.dat64", {"Id": "Nova1", "ActiveSkill": active})
    page = "{{Skill|skill_id=Nova1|skill_icon=Ice Nova}}"
    assert list(article_art(client, page)) == [
        Artwork("Ice Nova skill icon.png", "Art/Ice.dds", "skill_icon")
    ]
    active["Icon_DDSFile"] = "Art/Other.dds"
    with pytest.raises(ValueError, match="differs"):
        _ = list(article_art(client, page))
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
def test_client_inventory_layers_match_the_local_png_and_ignore_editor_aliases(
    client: DataContext, comp: int, dimensions: tuple[int, int]
) -> None:
    item = add_item(client, "Flask", comp)
    image = Image.new("RGBA", (640, 320), "green")
    image.paste((50, 80, 40, 120), (78, 0, 156, 156))
    _fs(client).dds.return_value = dds(image)
    text = "{{Item|metadata_id=Metadata/Ice|class_id=Flask}}"
    [icon] = article_art(client, text)
    assert icon.name == "Ice inventory icon.png"
    data, size = _render(client, icon)
    assert size == dimensions
    parser = object.__new__(ItemsParser)
    local = parser._get_icon_process({}, item)
    assert local is not None
    assert Image.open(BytesIO(data)).tobytes() == local(image).tobytes()
    assert not list(article_art(client, text[:-2] + "|inventory_icon=Shared}}"))
    with pytest.raises(ValueError, match="rarity"):
        _ = list(article_art(client, text[:-2] + "|rarity_id=unique}}"))


@pytest.mark.parametrize("style", list(GEM_STYLES))
def test_gem_art_rebuilds_the_exact_style_from_the_reviewed_variant(
    client: DataContext, style: GEM_STYLES
) -> None:
    item = add_item(client, "Active Skill Gem", ITEM_VISUAL_COMPOSITIONS.GEM)
    name = "" if style == GEM_STYLES.DEFAULT else "Ice of Winter"
    grant = {"Id": "IceA", "Attribute": ATTRIBUTES.INTELLIGENCE, "ActiveSkill": None}
    effect = {"Name": name, "GrantedEffect": grant, "ItemColor": int(style)}
    _ = _add(client, "SkillGems.dat64", {"BaseItemTypesKey": 0, "GemVariants": [effect]})
    texture = Image.new("RGBA", (234, 78))
    texture.paste((20, 40, 75, 180), (156, 0, 234, 78))
    texture.paste((18, 200, 30, 222), (5, 5, 20, 20))
    overlay = Image.new("RGBA", (78, 78), "red")
    _fs(client).dds.side_effect = lambda path: dds(texture if path == "Art/Ice.dds" else overlay)
    field = "base_item_id" if name else "metadata_id"
    text = "{{Item|class_id=Active Skill Gem|" + field + "=Metadata/Ice|skill_id=IceA}}"
    [art] = article_art(client, text)
    assert art.name == (name or "Ice") + " inventory icon.png"
    assert art.source == ("Art/Ice.dds", "inventory_icon", "Metadata/Ice#IceA")
    data, size = _render(client, Artwork(art.name, *art.source))
    assert size == (78, 78)
    parser = object.__new__(ItemsParser)
    parser.file_system = client.file_system
    client.file_system.dds.reset_mock()
    local = parser._get_icon_process(
        {"primary_attribute": grant["Attribute"], "gem_style": style}, item
    )
    assert local is not None
    assert Image.open(BytesIO(data)).tobytes() == local(texture).tobytes()
    if style in GEM_OVERLAYS:
        _fs(client).dds.assert_called_once_with(GEM_OVERLAYS[style])
    else:
        _fs(client).dds.assert_not_called()
    with pytest.raises(ValueError, match="unique client gem"):
        _ = list(article_art(client, text.replace("IceA", "IceB")))


def test_unknown_inventory_and_gem_codes_do_not_fall_back_to_default_art(
    client: DataContext,
) -> None:
    item = add_item(client, "Active Skill Gem", 99)
    grant = {"Id": "IceA", "Attribute": ATTRIBUTES.INTELLIGENCE, "ActiveSkill": None}
    effect = {"Name": "", "GrantedEffect": grant, "ItemColor": 98}
    _ = _add(client, "SkillGems.dat64", {"BaseItemTypesKey": 0, "GemVariants": [effect]})
    text = "{{Item|class_id=Active Skill Gem|metadata_id=Metadata/Ice|skill_id=IceA}}"
    with pytest.raises(ValueError, match="99"):
        _ = list(article_art(client, text))
    visual = item["ItemVisualIdentity"]
    assert isinstance(visual, dict)
    visual["Composition"] = ITEM_VISUAL_COMPOSITIONS.GEM
    [art] = article_art(client, text)
    _fs(client).dds.return_value = dds(Image.new("RGBA", (234, 78)))
    with pytest.raises(ValueError, match="98"):
        _ = _render(client, art)


def test_card_art_is_separate_from_inventory_and_never_uses_an_editor_alias(
    client: DataContext,
) -> None:
    add_item(client, "DivinationCard", ITEM_VISUAL_COMPOSITIONS.DIVCARD)
    _ = _add(client, "DivinationCardArt.dat64", {"BaseItemTypesKey": 0, "ArtFile": "Art/Test"})
    text = "{{Item|metadata_id=Metadata/Ice|class_id=DivinationCard}}"
    card, icon = article_art(client, text)
    assert card == Artwork(
        "Ice card art.png", "Art/Textures/Interface/2D/DivinationCards/Test.dds", "card_art"
    )
    assert icon.name == "Ice inventory icon.png"
    _fs(client).dds.return_value = dds(Image.new("RGBA", (512, 512), "green"))
    assert _render(client, card)[1] == (390, 280)
    assert list(article_art(client, text[:-2] + "|card_art=Other}}")) == [icon]


def test_incursion_review_crops_the_same_rectangle_as_local_export(
    client: DataContext, tmp_path: Path
) -> None:
    path = "Art/2DArt/UIImages/InGame/Incursion/Rooms/Palace"
    [room] = _add(client, "IncursionRooms.dat64", {"Id": "Room", "Name": "Room", "UIIcon": path})
    atlas = Image.new("RGBA", (18, 30))
    atlas.paste("red", (1, 2, 12, 16))
    fs = _fs(client)
    fs.get_file.side_effect = {
        "Art/UIImages1.txt": f'"{path}" "Art/Atlas.dds" 1 2 12 16'.encode("utf-16"),
        "Art/Atlas.dds": dds(atlas),
    }.__getitem__
    fs.extract_dds.side_effect = lambda value: value
    fs.dds.return_value = dds(atlas)

    source = object.__new__(IncursionRoomParser)
    source.data_context = client
    source.base_path = tmp_path
    source.file_system = fs
    [draft] = source.export(BuilderOptions(store_images=True), [room])
    [art] = article_art(client, draft.text)
    assert art == Artwork("Palace incursion room icon.png", "Art/Atlas.dds", "incursion_icon", path)
    png, size = _render(client, art)
    assert size == (11, 14)
    assert png == (tmp_path / "img" / art.name).read_bytes()
    assert fs.get_file.call_count == 2
    with pytest.raises(ValueError, match="differs"):
        _ = list(article_art(client, draft.text.replace("Palace", "Other")))
    fs.dds.return_value = dds(Image.new("RGBA", (11, 14)))
    with pytest.raises(ValueError, match="outside"):
        _ = _render(client, art)


@pytest.mark.parametrize(
    ("kind", "generation", "series", "plate"),
    [
        ("Map", 2, "Map2", ""),
        ("Map", 3, "MapAtlas", ""),
        ("Map", 4, "Necropolis", "Shaper"),
        ("MapKey", None, "Faridun", "Base"),
    ],
)
def test_map_review_uses_the_client_generation_tier_and_plate(
    client: DataContext, kind: str, generation: int | None, series: str, plate: str
) -> None:
    label = "Archive" if generation in (2, 3) else "Mirage" if kind == "MapKey" else series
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
    _ = _add(
        client,
        "MapSeries.dat64",
        {"Id": "Map2", "Name": "Archive"},
        {"Id": "MapAtlas", "Name": "Archive"},
        {"Id": "Necropolis", "Name": "Necropolis", **plates},
        {"Id": "Faridun", "Name": "Mirage", **plates},
    )
    _ = _add(client, "Maps.dat64", {"BaseItemTypesKey": 0, "MapGeneration": generation, "Tier": 1})
    _ = _add(client, "MapKeys.dat64", {"BaseItemType": 0, "MapTier": 14})
    _ = _add(client, "MapSeriesTiers.dat64", {"MapsKey": 0, "NecropolisTier": 12})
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
    _fs(client).dds.side_effect = {
        "Art/Ice.dds": dds(sigil),
        "Art/Base.dds": dds(base),
        "Art/Shaper.dds": dds(shaper),
    }.__getitem__
    png, size = _render(client, art)
    assert size == (78, 78)
    processor = MapsParser(client.base_path, context=client)._get_map_icon_process(
        12, item, generation == 4, bool(plate), {"Shaper": shaper, "Base": base}
    )
    actual = Image.open(BytesIO(png))
    assert actual.tobytes() == processor(sigil).tobytes()
    assert (actual.getpixel((5, 5)) != (255, 255, 255, 255)) == (generation == 4)
    assert _fs(client).dds.call_count == 1 + bool(plate)
    with pytest.raises(ValueError, match="differs"):
        _ = list(article_art(client, text.replace("Ice (", "Other (")))
    with pytest.raises(ValueError, match="unique map series"):
        _ = list(article_art(client, text.replace(label, "Unknown")))
    if kind == "MapKey":
        _ = _add(
            client,
            "MapSeries.dat64",
            {"Id": "Faridun", "Name": label},
            {"Id": "Another", "Name": label},
        )
        with pytest.raises(ValueError, match="unique map series"):
            _ = list(article_art(client, text))


def test_current_atlas_carries_node_files_without_reading_textures(
    client: DataContext,
) -> None:
    _ = _add(client, "MapSeries.datc64", {"Id": "Faridun", "Name": "Mirage"})
    _ = _add(client, "MapSeriesTiers.dat64")
    _ = _add(
        client,
        "AtlasNode.dat64",
        {"Id": "Ice", "Tier": 12, "Node_DDSFile": "Art/Cold.dds"},
        {"Id": "Old", "Tier": 0},
    )
    parser = MapsParser(client.base_path, context=client)
    [module] = parser.export_atlas_nodes(BuilderOptions(game=1))
    assert module.title == "Module:Atlas/nodes_Faridun"
    assert module.files == (("Ice.png", "Art/Cold.dds"),)
    _fs(client).dds.assert_not_called()
    _fs(client).get_file.assert_not_called()
