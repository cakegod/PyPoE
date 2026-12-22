from collections import UserDict
from typing import TYPE_CHECKING, cast, override
lazy from pathlib import Path

import pytest

from pypoe.export.options import BuilderOptions
from pypoe.wiki.lua_tables import indexed_rows
from pypoe.wiki.poe2 import lua
lazy from tests._native import Native

from ._checks import expect_result

if TYPE_CHECKING:
    from pypoe.game.formats.dat import DatRecord

REVISION = 27


@pytest.mark.shared_native("lua.Lua.keywords")
@pytest.mark.usefixtures("compare_builders")
def test_keyword_modules_keep_lua_offsets_and_nested_links(monkeypatch: pytest.MonkeyPatch) -> None:
    class Keyword(UserDict[str, object]):
        rowid: int = 0

    builder = object.__new__(lua.Lua)
    rows = [Keyword(Id="Armour", Term="Armour", Definition="A\nB")]
    monkeypatch.setattr(builder, "rr", {"KeywordPopups.dat64": rows}, raising=False)
    monkeypatch.setattr(lua, "_KEYWORD_LINK_MAP", {"Armour": {"links": [("Hard", "Armour")]}})
    keywords, lookup = builder.keywords(BuilderOptions())

    assert keywords.title == "Module:Keyword/keywords"
    assert keywords.out_file == "lua_module_keywords.lua"
    assert " ".join(keywords.text.split()) == (
        "local data = { { id = 'Armour', title = 'Armour', desc = 'A<br>B', "
        "links = { { 'Hard', 'Armour' } }, } } return data"
    )
    assert lookup.title == "Module:Keyword/keywords_lookup"
    assert lookup.text == "local data = {\n\tArmour = 1,\n}\nreturn data"


@pytest.mark.shared_native("lua.Lua.gemtags")
@pytest.mark.usefixtures("compare_builders")
def test_duplicate_ids_and_display_labels_cannot_replace_lookup_targets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(ValueError, match=r"duplicate lookup ID.*Armour"):
        expect_result(indexed_rows(cast("list[DatRecord]", [{"Id": "Armour"}] * 2), ()))

    class Tag(UserDict[str, object]):
        rowid: int = 0

    builder = object.__new__(lua.Lua)
    rows = [Tag(Id="a", Name="[Cold]"), Tag(Id="b", Name="Cold")]
    monkeypatch.setattr(builder, "rr", {"GemTags.dat64": rows}, raising=False)
    with pytest.raises(ValueError, match=r"duplicate gem tag label.*Cold"):
        expect_result(builder.gemtags(BuilderOptions()))


@pytest.mark.shared_native("lua.Lua.packs")
@pytest.mark.usefixtures("compare_builders")
def test_packs_keep_all_areas_and_do_not_infer_counts_from_unrelated_columns(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Pack(UserDict[str, object]):
        @override
        def __hash__(self) -> int:
            return id(self)

    wolf = {"Id": "Wolf", "Name": "Hungry Wolf"}
    pack = Pack(
        Id="wolves",
        MinCount=2,
        MaxCount=4,
        BossCount=1,
        BossMonsterSpawnChance=33,
        Unknown1="unrelated",
        Data0=[9],
        BossMonsters=[wolf],
        WorldAreas=[{"Id": "A", "Name": "One"}, {"Id": "B", "Name": "Two"}, {"Id": "NULL"}],
        AdditionalMonsters=[wolf],
        AdditionalCounts=[1, 2],
    )
    builder = object.__new__(lua.Lua)
    monkeypatch.setattr(builder, "rr", {"MonsterPacks.dat64": [pack]}, raising=False)
    entries = [
        {"MonsterVarietiesKey": None, "Id": "missing", "Weight": 37},
        {"MonsterVarietiesKey": wolf, "Weight": 0},
    ]

    def index_for(*_args: object) -> dict[object, object]:
        return {pack: entries}

    monkeypatch.setattr(builder, "_index_for", index_for)
    pages = builder.packs(BuilderOptions())
    text = " ".join(pages[0].text.split())
    assert "min_count = 2, max_count = 4, boss_count = 1, boss_chance = 33" in text
    assert "area_id = 'A', name = 'One', }, { area_id = 'B', name = 'Two'" in text
    assert "weight = 0" in text
    assert "weight = 9" not in text
    assert "NULL" not in text
    assert "boss_monsters = { { monster_id = 'Wolf'" in text
    assert "additional_monsters = { { monster_id = 'Wolf', name = 'Hungry Wolf', } }" in text
    assert "unresolved_monsters = { { position = 1, entry_id = 'missing', weight = 37," in text
    assert "unpaired_additional_counts = { 1, 2 }" in text
    assert pages.skipped == [
        ("wolves", "Missing monster in pack entry missing"),
        ("wolves", "Mismatched additional monster counts. Stored without pairing."),
    ]


@pytest.mark.shared_native("lua.Lua.keywords")
@pytest.mark.usefixtures("compare_builders")
def test_renamed_keyword_requires_the_client_id_and_term(monkeypatch: pytest.MonkeyPatch) -> None:
    builder = object.__new__(lua.Lua)
    row = {"Id": "Hit", "Term": "Hit Damage", "Definition": ""}
    monkeypatch.setattr(builder, "rr", {"KeywordPopups.dat64": [row]}, raising=False)
    monkeypatch.setattr(lua, "_KEYWORD_LINK_MAP", {"HitDamage": {"default": "Hit"}})
    result = builder.keywords(BuilderOptions())
    assert not result.skipped
    assert "default = 'Hit'" in result[0].text
    assert "HitDamage" not in result[1].text
    row["Term"] = "Different"
    assert builder.keywords(BuilderOptions()).skipped


@pytest.mark.shared_native
def test_tag_patch_only_adds_missing_keys_and_preserves_wiki_labels(native: Native | None) -> None:
    from pypoe.wiki.poe2.site.tags import merge_tags, tag_rows

    render = lua.LuaFormatter.format_module
    existing = {"fire": {"name": "Editor's label"}, "old": {}, "2h_sword": {}}
    old = render(existing).replace("\n", "\r\n") + "\r\n"
    new = render({"fire": {"name": "Fire"}, "2h_sword": {}, "aldurs_legacy_str": {}})
    patch = merge_tags(old, new)
    assert patch == render({**existing, "aldurs_legacy_str": {}}).replace("\n", "\r\n") + "\r\n"
    assert tag_rows(patch).keys() == {*existing, "aldurs_legacy_str"}
    assert merge_tags(patch, new) == patch
    with pytest.raises(ValueError, match="manual merge"):
        expect_result(merge_tags("local data = {\n\tfoo = custom(),\n}\nreturn data", new))
    with pytest.raises(ValueError, match="duplicate tag"):
        expect_result(
            merge_tags("local data = {\n\tfoo = {},\n\t['foo'] = {},\n}\nreturn data", new)
        )
    if native is not None:
        assert native("site.tags", old, new) == patch
        assert native("site.tags", patch, new) == patch
        assert "manual merge" in native.reject(
            "site.tags", "local data = {\n\tfoo = custom(),\n}\nreturn data", new
        )
        assert "duplicate tag" in native.reject(
            "site.tags", "local data = {\n\tfoo = {},\n\t['foo'] = {},\n}\nreturn data", new
        )


@pytest.mark.shared_native
def test_module_preview_only_proposes_a_reviewable_additive_tag_edit(
    native: Native | None, tmp_path: Path
) -> None:
    import json

    from pypoe.export.draft import Draft
    from pypoe.wiki.api import Snapshot
    from pypoe.wiki.release.compare import compare_wiki
    from pypoe.wiki.release.log import ReleaseLog
    from pypoe.wiki.snapshot import SnapshotWiki

    title = "Module:Game/tags"
    render = lua.LuaFormatter.format_module
    page = Snapshot(title, 12, 27, render({"old": {}}), "now", 828, "Scribunto")
    source = Draft("modules", title, render({"fire_implicit_skill": {}}))
    with ReleaseLog(tmp_path, "1.0.0.4.3", publish=False) as log:
        edits = compare_wiki(SnapshotWiki([page]), log, [source], {"modules"}, create=True)
        assert edits["modules"][0].base == page
        assert not log.history.exists()
    row = cast("dict[str, object]", json.loads((log.directory / "plan.jsonl").read_bytes()))
    assert row["revision"] == REVISION
    assert row["before"] == page.text
    assert row["after"] == render({"old": {}, "fire_implicit_skill": {}})
    if native is not None:
        assert native("site.preview_tags", page, source) == [
            page.revid,
            page.text,
            row["after"],
            False,
        ]
