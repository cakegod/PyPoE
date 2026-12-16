"""Resolve PoE 1 images by game identity, including variant-specific names."""

from io import BytesIO
from unittest.mock import Mock

import pytest
from PIL import Image

from PyPoE.export.context import DataContext
from PyPoE.export.options import BuilderOptions
from PyPoE.game.constants.poe1 import ATTRIBUTES, GEM_STYLES, ITEM_VISUAL_COMPOSITIONS
from PyPoE.game.formats.identity import Language
from PyPoE.wiki.artwork import _render
from PyPoE.wiki.assets import Artwork, article_art
from PyPoE.wiki.poe1.incursion import IncursionRoomParser
from PyPoE.wiki.poe1.items import GEM_OVERLAYS, ItemsParser


@pytest.fixture
def client(tmp_path, dat_tables):
    context = DataContext(str(tmp_path), Language("English"), game=1)
    context.rr = dat_tables(context.specification)
    context.file_system = Mock()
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
    client, name, table, row, field, stem, role
):
    client.rr.add(table + ".dat64", {"Id": "ice", **row})
    text = "{{" + name + "|id=ice|" + field + "=" + stem + "}}"
    [icon] = article_art(client, text)
    assert icon.path.endswith("/Cold.dds") and icon.role == role
    suffix = "passive skill icon" if role == "passive_icon" else role.replace("_", " ")
    assert icon.name == f"{stem} {suffix}.png"
    with pytest.raises(ValueError, match="differs"):
        list(article_art(client, text.replace(stem, "Other")))


def test_transfigured_skill_reuses_the_base_icon_only_for_the_same_texture(client):
    active = {
        "DisplayedName": "Ice Nova of Frostbolts",
        "Icon_DDSFile": "Art/Ice.dds",
        "TransfigureBase": {"DisplayedName": "Ice Nova", "Icon_DDSFile": "Art/Ice.dds"},
    }
    client.rr.add("GrantedEffects.dat64", {"Id": "Nova1", "ActiveSkill": active})
    page = "{{Skill|skill_id=Nova1|skill_icon=Ice Nova}}"
    assert list(article_art(client, page)) == [
        Artwork("Ice Nova skill icon.png", "Art/Ice.dds", "skill_icon")
    ]
    active["Icon_DDSFile"] = "Art/Other.dds"
    with pytest.raises(ValueError, match="differs"):
        list(article_art(client, page))
    [icon] = article_art(client, "{{Skill|skill_id=Nova1}}")
    assert icon.name == "Ice Nova of Frostbolts skill icon.png"


def dds(image):
    buf = BytesIO()
    image.save(buf, format="DDS")
    return buf.getvalue()


def add_item(client, kind, comp):
    [item] = client.rr.add(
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
    client, comp, dimensions
):
    item = add_item(client, "Flask", comp)
    image = Image.new("RGBA", (640, 320), "green")
    image.paste((50, 80, 40, 120), (78, 0, 156, 156))
    client.file_system.dds.return_value = dds(image)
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
        list(article_art(client, text[:-2] + "|rarity_id=unique}}"))


@pytest.mark.parametrize("style", list(GEM_STYLES))
def test_gem_art_rebuilds_the_exact_style_from_the_reviewed_variant(client, style, tmp_path):
    item = add_item(client, "Active Skill Gem", ITEM_VISUAL_COMPOSITIONS.GEM)
    name = "" if style == GEM_STYLES.DEFAULT else "Ice of Winter"
    grant = {"Id": "IceA", "Attribute": ATTRIBUTES.INTELLIGENCE, "ActiveSkill": None}
    effect = {"Name": name, "GrantedEffect": grant, "ItemColor": style}
    client.rr.add("SkillGems.dat64", {"BaseItemTypesKey": 0, "GemVariants": [effect]})
    texture = Image.new("RGBA", (234, 78))
    texture.paste((20, 40, 75, 180), (156, 0, 234, 78))
    texture.paste((18, 200, 30, 222), (5, 5, 20, 20))
    overlay = Image.new("RGBA", (78, 78), "red")
    if style in GEM_OVERLAYS:
        filename = GEM_OVERLAYS[style].split("/")[-1].replace(".dds", ".png")
        overlay.save(tmp_path / filename)
    client.file_system.dds.side_effect = lambda path: dds(
        texture if path == "Art/Ice.dds" else overlay
    )
    field = "base_item_id" if name else "metadata_id"
    text = "{{Item|class_id=Active Skill Gem|" + field + "=Metadata/Ice|skill_id=IceA}}"
    [art] = article_art(client, text)
    assert art.name == (name or "Ice") + " inventory icon.png"
    assert art.source == ("Art/Ice.dds", "inventory_icon", "Metadata/Ice#IceA")
    data, size = _render(client, Artwork(art.name, *art.source))
    assert size == (78, 78)
    parser = object.__new__(ItemsParser)
    parser._img_path = tmp_path
    local = parser._get_icon_process(
        {"primary_attribute": grant["Attribute"], "gem_style": style}, item
    )
    assert local is not None
    assert Image.open(BytesIO(data)).tobytes() == local(texture).tobytes()
    with pytest.raises(ValueError, match="unique client gem"):
        list(article_art(client, text.replace("IceA", "IceB")))


def test_card_art_is_separate_from_inventory_and_never_uses_an_editor_alias(client):
    add_item(client, "DivinationCard", ITEM_VISUAL_COMPOSITIONS.DIVCARD)
    client.rr.add("DivinationCardArt.dat64", {"BaseItemTypesKey": 0, "ArtFile": "Art/Test"})
    text = "{{Item|metadata_id=Metadata/Ice|class_id=DivinationCard}}"
    card, icon = article_art(client, text)
    assert card == Artwork(
        "Ice card art.png", "Art/Textures/Interface/2D/DivinationCards/Test.dds", "card_art"
    )
    assert icon.name == "Ice inventory icon.png"
    client.file_system.dds.return_value = dds(Image.new("RGBA", (512, 512), "green"))
    assert _render(client, card)[1] == (390, 280)
    assert list(article_art(client, text[:-2] + "|card_art=Other}}")) == [icon]


def test_incursion_review_crops_the_same_rectangle_as_local_export(client, tmp_path):
    path = "Art/2DArt/UIImages/InGame/Incursion/Rooms/Palace"
    [room] = client.rr.add("IncursionRooms.dat64", {"Id": "Room", "Name": "Room", "UIIcon": path})
    atlas = Image.new("RGBA", (18, 30))
    atlas.paste("red", (1, 2, 12, 16))
    fs = client.file_system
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
        list(article_art(client, draft.text.replace("Palace", "Other")))
    fs.dds.return_value = dds(Image.new("RGBA", (11, 14)))
    with pytest.raises(ValueError, match="outside"):
        _render(client, art)
