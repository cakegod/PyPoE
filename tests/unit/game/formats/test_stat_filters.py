"""Tests for PyPoE.game.formats.stat_filters"""

from PyPoE.game.formats import stat_filters


def test_stat_filter_file():
    # The parser needs UTF-16 and brace sections. This is the minimal file
    # syntax, so the test runs without the game text asset.
    text = (
        "group damage\r\n{\r\nbase_damage\r\nmore_damage\r\n}\r\n"
        'skill_id "stats.txt"\r\n{\r\n$damage\r\nfinal_damage\r\n}\r\n'
    )
    raw = text.encode("utf-16")

    f = stat_filters.StatFilterFile()
    f.read(raw)
    assert f.groups["damage"] == ["base_damage", "more_damage"]
    assert f.skills["skill_id"].translation_file_path == "stats.txt"
    assert f.skills["skill_id"].stats == [
        "base_damage",
        "more_damage",
        "final_damage",
    ]
