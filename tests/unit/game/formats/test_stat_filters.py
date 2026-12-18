"""Tests for PyPoE.game.formats.stat_filters"""

import pytest

from PyPoE.game.formats import stat_filters
from PyPoE.game.formats.common import ParserError


def test_stat_filter_file() -> None:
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


def test_nested_groups_expand_and_unknown_groups_fail_clearly() -> None:
    text = (
        "group base\r\n{\r\nfire\r\n}\r\n"
        "group damage\r\n{\r\nbase_input\r\n$base\r\n}\r\n"
        'skill_id "stats.txt"\r\n{\r\n$damage\r\nfinal_damage\r\n}\r\n'
    )
    f = stat_filters.StatFilterFile()
    f.read(text.encode("utf-16"))
    assert f.groups["damage"] == ["base_input", "fire"]
    assert f.skills["skill_id"].stats == ["base_input", "fire", "final_damage"]

    unknown = 'skill_id "stats.txt"\r\n{\r\n$missing\r\n}\r\n'
    with pytest.raises(ParserError, match="Unknown stat filter group 'missing'"):
        stat_filters.StatFilterFile().read(unknown.encode("utf-16"))

    cycle = "group first\r\n{\r\n$second\r\n}\r\ngroup second\r\n{\r\n$first\r\n}\r\n"
    with pytest.raises(ParserError, match="Cyclic stat filter group"):
        stat_filters.StatFilterFile().read(cycle.encode("utf-16"))


def test_unmatched_text_is_reported_as_malformed() -> None:
    prefix = "garbage\r\ngroup damage\r\n{\r\nfire\r\n}\r\n"
    with pytest.raises(ParserError, match="Malformed stat filter section"):
        stat_filters.StatFilterFile().read(prefix.encode("utf-16"))
    trailing = "group damage\r\n{\r\nfire\r\n}\r\ngarbage\r\n"
    with pytest.raises(ParserError, match="Malformed stat filter section"):
        stat_filters.StatFilterFile().read(trailing.encode("utf-16"))
