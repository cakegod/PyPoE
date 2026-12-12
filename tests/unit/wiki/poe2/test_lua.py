from argparse import Namespace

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
