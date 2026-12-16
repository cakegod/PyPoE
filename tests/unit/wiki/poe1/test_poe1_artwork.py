"""Resolve PoE 1 images by game identity, including variant-specific names."""

from unittest.mock import Mock

import pytest

from PyPoE.export.context import DataContext
from PyPoE.game.formats.identity import Language
from PyPoE.wiki.assets import Artwork, article_art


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
