"""Tests for pypoe.game.formats.stat_filters"""

import pytest

from pypoe.game.formats import stat_filters
from pypoe.game.storage.common import ParserError
lazy from tests._native import Native


@pytest.mark.shared_native
def test_stat_filter_file(native: Native | None) -> None:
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
    if native is not None:
        assert native("filters", raw) == {
            "groups": f.groups,
            "skills": {"skill_id": ["stats.txt", ["base_damage", "more_damage", "final_damage"]]},
        }


@pytest.mark.shared_native
def test_nested_groups_expand_and_unknown_groups_fail_clearly(native: Native | None) -> None:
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
    if native is not None:
        assert native("filters", text.encode("utf-16")) == {
            "groups": f.groups,
            "skills": {"skill_id": ["stats.txt", ["base_input", "fire", "final_damage"]]},
        }
        assert "Unknown stat filter group 'missing'" in native.reject(
            "filters", unknown.encode("utf-16")
        )
        assert "Cyclic stat filter group" in native.reject("filters", cycle.encode("utf-16"))


@pytest.mark.shared_native
def test_unmatched_text_is_reported_as_malformed(native: Native | None) -> None:
    prefix = "garbage\r\ngroup damage\r\n{\r\nfire\r\n}\r\n"
    with pytest.raises(ParserError, match="Malformed stat filter section"):
        stat_filters.StatFilterFile().read(prefix.encode("utf-16"))
    trailing = "group damage\r\n{\r\nfire\r\n}\r\ngarbage\r\n"
    with pytest.raises(ParserError, match="Malformed stat filter section"):
        stat_filters.StatFilterFile().read(trailing.encode("utf-16"))
    if native is not None:
        for invalid in (prefix, trailing):
            assert "Malformed stat filter section" in native.reject(
                "filters", invalid.encode("utf-16")
            )


@pytest.mark.shared_native
def test_copies_resolve_forward_references_and_keep_client_spelling(native: Native | None) -> None:
    text = """
        copy third second
        copy second first
        copy second first // repeated by the game
        first   "metadata/skill-stats.txt"
        {
            $damage
            bonus_+% #supports_all
        }
        group damage
        {
            power
        }
    """
    parsed = stat_filters.StatFilterFile()
    parsed.read(text.encode("utf-16"))
    for name in ("first", "second", "third"):
        assert parsed.skills[name] == stat_filters.SkillEntry(
            name, "metadata/skill-stats.txt", ["power", "bonus_+%", "#supports_all"]
        )
    assert parsed.skills["third"].stats is not parsed.skills["first"].stats
    if native is not None:
        assert native("filters", text.encode("utf-16")) == {
            "groups": parsed.groups,
            "skills": {
                key: ["metadata/skill-stats.txt", ["power", "bonus_+%", "#supports_all"]]
                for key in ("first", "second", "third")
            },
        }


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("copy a b", "Unknown stat filter skill 'b'"),
        ("copy a b\ncopy b a", "Cyclic stat filter copy"),
        ("copy a b\ncopy a c", "Conflicting stat filter copy 'a'"),
        ('copy a b\na "x"\n{\n}', "Conflicting stat filter copy 'a'"),
        ('a "x"\n{\n}\na "y"\n{\n}', "Duplicate stat filter skill 'a'"),
        ("group g\n{\n}\ngroup g\n{\n}", "Duplicate stat filter group 'g'"),
        ("group g\n{\nstat", "Unclosed stat filter block"),
        ("group g\n{\n$\n}", "Malformed stat filter token"),
    ],
)
@pytest.mark.shared_native
def test_invalid_filters_fail_before_publishing_partial_state(
    native: Native | None, text: str, message: str
) -> None:
    parsed = stat_filters.StatFilterFile()
    with pytest.raises(ParserError, match=message):
        parsed.read(text.encode("utf-16"))
    assert not parsed.skills
    assert not parsed.groups
    if native is not None:
        assert message in native.reject("filters", text.encode("utf-16"))
