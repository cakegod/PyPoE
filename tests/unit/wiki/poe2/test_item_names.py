"""The base item name map is built once per language and reader."""

from PyPoE.wiki.poe2.items import ItemsParser


def test_name_items_are_cached_per_language_and_reader():
    parser = object.__new__(ItemsParser)
    parser._in_skip_list = lambda item: item.get("skip", False)
    rows = [
        {"Name": "Alpha"},
        {"Name": "Beta"},
        {"Name": "Alpha", "skip": True},
    ]
    rr = {"BaseItemTypes.dat64": rows}

    first = parser._name_items_for(rr, "English")

    assert list(first) == ["Alpha", "Beta"]
    assert len(first["Alpha"]) == 1
    assert parser._name_items_for(rr, "English") is first
    assert parser._name_items_for({"BaseItemTypes.dat64": []}, "English") is not first
