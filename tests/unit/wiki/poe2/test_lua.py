from argparse import Namespace

import pytest

from PyPoE.wiki.poe2 import lua


def test_keyword_modules_keep_lua_offsets_and_nested_links(monkeypatch):
    class Keyword(dict):
        rowid = 0

    builder = object.__new__(lua.KeywordParser)
    rows = [Keyword(Id="Armour", Term="Armour", Definition="A\nB")]
    monkeypatch.setattr(builder, "rr", {"KeywordPopups.dat64": rows}, raising=False)
    monkeypatch.setattr(lua, "_KEYWORD_LINK_MAP", {"Armour": {"links": [("Hard", "Armour")]}})
    keywords, lookup = builder.main(Namespace())

    assert keywords.candidates[0].title == "Module:Keyword/keywords"
    assert keywords.out_file == "lua_module_keywords.lua"
    assert " ".join(keywords.render().split()) == (
        "local data = { { id = 'Armour', title = 'Armour', desc = 'A<br>B', "
        "links = { { 'Hard', 'Armour' } }, } } return data"
    )
    assert lookup.candidates[0].title == "Module:Keyword/keywords_lookup"
    assert lookup.render() == "local data = {\n\tArmour = 1,\n}\nreturn data"


def test_duplicate_ids_and_display_labels_cannot_replace_lookup_targets(monkeypatch):
    with pytest.raises(ValueError, match=r"duplicate lookup ID.*Armour"):
        lua._indexed_rows([{"Id": "Armour"}] * 2, ())

    class Tag(dict):
        rowid = 0

    builder = object.__new__(lua.GemTagsParser)
    rows = [Tag(Id="a", Name="[Cold]"), Tag(Id="b", Name="Cold")]
    monkeypatch.setattr(builder, "rr", {"GemTags.dat64": rows}, raising=False)
    with pytest.raises(ValueError, match=r"duplicate gem tag label.*Cold"):
        builder.main(Namespace())


def test_packs_keep_all_areas_and_do_not_infer_counts_from_unrelated_columns(monkeypatch):
    class Pack(dict):
        __hash__ = object.__hash__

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
    builder = object.__new__(lua.MonsterPackParser)
    monkeypatch.setattr(builder, "rr", {"MonsterPacks.dat64": [pack]}, raising=False)
    entries = [
        {"MonsterVarietiesKey": None, "Id": "missing", "Weight": 37},
        {"MonsterVarietiesKey": wolf, "Weight": 0},
    ]
    monkeypatch.setattr(builder, "_index_for", lambda *_: {pack: entries})
    pages = builder.main(Namespace())
    text = " ".join(pages[0].render().split())
    assert "min_count = 2, max_count = 4, boss_count = 1, boss_chance = 33" in text
    assert "area_id = 'A', name = 'One', }, { area_id = 'B', name = 'Two'" in text
    assert "weight = 0" in text and "weight = 9" not in text and "NULL" not in text
    assert "boss_monsters = { { monster_id = 'Wolf'" in text
    assert "additional_monsters = { { monster_id = 'Wolf', name = 'Hungry Wolf', } }" in text
    assert "unresolved_monsters = { { position = 1, entry_id = 'missing', weight = 37," in text
    assert "unpaired_additional_counts = { 1, 2 }" in text
    assert pages.skipped == [
        ("wolves", "Missing monster in pack entry missing"),
        ("wolves", "Mismatched additional monster counts. Stored without pairing."),
    ]


def test_renamed_keyword_requires_the_client_id_and_term(monkeypatch):
    builder = object.__new__(lua.KeywordParser)
    row = {"Id": "Hit", "Term": "Hit Damage", "Definition": ""}
    monkeypatch.setattr(builder, "rr", {"KeywordPopups.dat64": [row]}, raising=False)
    monkeypatch.setattr(lua, "_KEYWORD_LINK_MAP", {"HitDamage": {"default": "Hit"}})
    result = builder.main(Namespace())
    assert not result.skipped and "default = 'Hit'" in result[0].render()
    assert "HitDamage" not in result[1].render()
    row["Term"] = "Different"
    assert builder.main(Namespace()).skipped


def test_tag_patch_only_adds_missing_keys_and_preserves_wiki_labels():
    from PyPoE.wiki.poe2.site.tags import merge_tags, tag_rows

    render = lua.LuaFormatter.format_module
    existing = {"fire": {"name": "Editor's label"}, "old": {}, "2h_sword": {}}
    old = render(existing).replace("\n", "\r\n") + "\r\n"
    new = render({"fire": {"name": "Fire"}, "2h_sword": {}, "aldurs_legacy_str": {}})
    patch = merge_tags(old, new)
    assert patch == render({**existing, "aldurs_legacy_str": {}}).replace("\n", "\r\n") + "\r\n"
    assert tag_rows(patch).keys() == {*existing, "aldurs_legacy_str"}
    assert merge_tags(patch, new) == patch
    with pytest.raises(ValueError, match="manual merge"):
        merge_tags("local data = {\n\tfoo = custom(),\n}\nreturn data", new)
    with pytest.raises(ValueError, match="duplicate tag"):
        merge_tags("local data = {\n\tfoo = {},\n\t['foo'] = {},\n}\nreturn data", new)


def test_module_preview_uses_an_additive_diff_and_never_queues_a_tag_edit(tmp_path):
    import json

    from PyPoE.wiki.poe2.publishing.release.compare import compare_wiki
    from PyPoE.wiki.poe2.publishing.release.contracts import Projection
    from PyPoE.wiki.poe2.publishing.release.log import ReleaseLog
    from PyPoE.wiki.poe2.publishing.update_api import Snapshot
    from PyPoE.wiki.poe2.publishing.wiki_snapshot import SnapshotWiki

    title = "Module:Game/tags"
    render = lua.LuaFormatter.format_module
    page = Snapshot(title, 12, 27, render({"old": {}}), "now", 828, "Scribunto")
    source = Projection("modules", title, render({"fire_implicit_skill": {}}))
    with ReleaseLog(tmp_path, "1.0.0.4.3", False) as log:
        assert not compare_wiki(SnapshotWiki([page]), log, [source], {"modules"}, create=True)
    issue = json.loads((log.directory / "todos.jsonl").read_bytes())
    assert issue["revision"] == 27 and "+\tfire_implicit_skill = {}," in issue["diff"]
    assert (log.directory / issue["file"]).read_text() == render(
        {"old": {}, "fire_implicit_skill": {}}
    )
    assert not (log.directory / "plan.jsonl").read_bytes()
