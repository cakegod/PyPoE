from types import SimpleNamespace
from typing import cast
from unittest.mock import Mock
lazy from collections.abc import Iterator

import pytest

from pypoe.export.context import DataContext
from pypoe.game.formats.identity import Language
from pypoe.wiki.assets import article_art as resolve_art
from pypoe.wiki.images import Artwork, file_name
from pypoe.wiki.poe2 import assets
lazy from tests._native import Native

from ._access import set_attribute
from ._checks import expect_result


def article_art(rr: object, index: object, text: str) -> Iterator[Artwork]:
    context = DataContext(".", Language("English"))
    set_attribute(context, "rr", rr)
    context.file_system = Mock(index=index)
    return resolve_art(context, text)


def table(**values: object) -> SimpleNamespace:
    return SimpleNamespace(index={"Id": {k: [v] for k, v in values.items()}}, ensure_index=Mock())


@pytest.mark.shared_native
@pytest.mark.usefixtures("art_backend")
def test_areas_and_passives_use_article_identity_and_client_filenames() -> None:
    rr = {
        "WorldAreas.dat64": table(a={"LoadingScreens": ["Art/Forest.dds", "Art/Other.dds"]}),
        "AlternatePassiveSkills.dat64": table(
            b={"Icon_DDSFile": "Art/2DArt/SkillIcons/passives/Old/B.dds"}
        ),
    }
    assert list(article_art(rr, Mock(), "{{Area|id=a}}")) == [
        Artwork("Forest loading screen.png", "Art/Forest.dds", "loading_screen")
    ]
    path = "Art/2DArt/SkillIcons/passives/Old/4k/B.dds"
    assert list(article_art(rr, Mock(), "{{Passive skill|id=b|alternate_tree=Old}}")) == [
        Artwork("B (Old) passive skill icon.png", path, "passive_icon")
    ]
    with pytest.raises(ValueError, match="differs"):
        expect_result(list(article_art(rr, Mock(), "{{Area|id=a|loading_screen=Atlas}}")))


@pytest.mark.shared_native
@pytest.mark.usefixtures("art_backend")
def test_item_art_respects_overrides_and_gem_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    rr = {
        "BaseItemTypes.dat64": table(
            **{
                "Metadata/A": {
                    "Name": "Key",
                    "ItemVisualIdentity": {"Composition": 0, "DDSFile": "Art/A.dds"},
                }
            }
        )
    }
    fields = "{{Item|metadata_id=Metadata/A|rarity_id=normal"

    def no_variants(*_args: object) -> tuple[dict[str, object], ...]:
        return ()

    monkeypatch.setattr(assets, "gem_variants", no_variants)
    assert list(article_art(rr, None, fields + "}}")) == [
        Artwork("Key inventory icon.png", "Art/A.dds", "inventory_icon")
    ]
    assert not list(article_art(rr, None, fields + "|inventory_icon=Item}}"))
    with pytest.raises(ValueError, match="differs"):
        expect_result(list(article_art(rr, None, fields + "|name=Other}}")))
    with pytest.raises(ValueError, match="unique art"):
        expect_result(list(article_art(rr, None, fields.replace("normal", "unique") + "}}")))
    variants = [
        {
            "Id": i,
            "Name": f"Key {i}",
            "GrantedEffect": {
                "Id": i,
                "ActiveSkill": {"Id": i, "DisplayedName": "Fire", "Icon_DDSFile": f"Art/{i}.dds"},
            },
        }
        for i in ("a", "b")
    ]

    def fake_variants(*_args: object) -> list[dict[str, object]]:
        return cast("list[dict[str, object]]", variants)

    monkeypatch.setattr(assets, "gem_variants", fake_variants)
    with pytest.raises(ValueError, match="ambiguous"):
        expect_result(list(article_art(rr, None, fields + "}}")))
    result = list(article_art(rr, Mock(), fields + "|gem_effect_id=b|skill_id=b}}"))
    assert result[1] == Artwork("Fire skill icon.png", "Art/4k/b.dds", "skill_card_icon")
    package = fields + "|name=Key b|skill_icon=Key b|gem_effect_id=b|skill_id=b}}"
    for draft in (
        package.replace("|gem_effect_id=b", ""),
        package.replace("|skill_id=b", ""),
        package.replace("Key b", "Editor alias"),
        package.replace("skill_icon=Key b", "skill_icon=Shared"),
    ):
        assert [a.role for a in article_art(rr, Mock(), draft)] == [
            "inventory_icon",
            "skill_card_cover",
        ]
    variants[0]["Name"] = "Key_b"
    assert [a.role for a in article_art(rr, Mock(), package)] == [
        "inventory_icon",
        "skill_card_cover",
    ]


@pytest.mark.parametrize("alias", ["snow_orb", "Sno:w orb"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("art_backend")
def test_item_icon_checks_canonical_names_and_composition_without_blocking_shared_art(
    monkeypatch: pytest.MonkeyPatch, alias: str
) -> None:
    def no_variants(*_args: object) -> tuple[dict[str, object], ...]:
        return ()

    monkeypatch.setattr(assets, "gem_variants", no_variants)
    icon = {"Composition": 0, "DDSFile": "Art/Snow.dds"}
    other: dict[str, object] = {"Name": alias, "ItemVisualIdentity": icon.copy()}
    rr = {
        "BaseItemTypes.dat64": table(
            **{
                "Metadata/Snow": {"Name": "Snow orb", "ItemVisualIdentity": icon},
                "Metadata/Cold": other,
                "Metadata/Empty": {"Name": "", "ItemVisualIdentity": None},
                "Metadata/Items/Gems/SkillGemUncut1": {"Name": "Uncut", "ItemVisualIdentity": icon},
                "Metadata/Items/Gems/SkillGemUncutQuest1": {
                    "Name": "Uncut",
                    "ItemVisualIdentity": {"Composition": 0, "DDSFile": "Art/Quest.dds"},
                },
            }
        )
    }
    item = "{{Item|metadata_id=Metadata/Snow|rarity_id=normal"
    assert list(article_art(rr, None, item + "}}")) == [
        Artwork("Snow orb inventory icon.png", "Art/Snow.dds", "inventory_icon")
    ]
    uncut = "{{Item|metadata_id=Metadata/Items/Gems/SkillGemUncut1|name=Uncut Skill Gem|rarity_id=normal}}"
    assert [a.name for a in article_art(rr, None, uncut)] == ["Uncut Skill Gem inventory icon.png"]
    visual = cast("dict[str, object]", other["ItemVisualIdentity"])
    visual["Composition"] = 1
    with pytest.raises(ValueError, match="Ambiguous"):
        expect_result(list(article_art(rr, None, item + "}}")))
    assert not list(article_art(rr, None, item + "|inventory_icon=Shared}}"))


@pytest.mark.shared_native
def test_normalize_wiki_names_and_reject_non_client_paths(native: Native | None) -> None:
    assert file_name("a_key.png") == "A key.png"
    for path in ("Art/../A.dds", "/Art/A.dds", "Art/A.svg"):
        with pytest.raises(ValueError, match="indexed Art"):
            expect_result(Artwork("A.png", path, "manual"))
    with pytest.raises(ValueError, match="Invalid asset filename"):
        expect_result(file_name("../A.png"))
    if native is not None:
        assert native("art.filename", "a_key.png") == "A key.png"
        for path in ("Art/../A.dds", "/Art/A.dds", "Art/A.svg"):
            assert "indexed Art" in native.reject("art.source", "A.png", path, "manual")
        assert "Invalid asset filename" in native.reject("art.filename", "../A.png")
