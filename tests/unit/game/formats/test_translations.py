"""Tests for pypoe.game.formats.translations."""

from collections import OrderedDict, UserDict
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import TYPE_CHECKING, ClassVar, Literal, TypedDict, cast
from unittest.mock import patch as patch_object

import pytest

from pypoe.game.formats import translation_quantifiers, translations
from pypoe.game.formats.dat import RelationalReader
from pypoe.game.formats.identity import TranslationId
from pypoe.game.schemas.fields import Specification
from pypoe.game.storage.common import ParserError
lazy from pypoe.game.storage.filesystem import FileSystem
lazy from tests._native import Native

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

cur_dir = Path(__file__).resolve().parent
data_dir = cur_dir / "fixtures"
dbase_path = data_dir / "Metadata" / "StatDescriptions" / "descriptions_base.txt"
dextended_path = data_dir / "Metadata" / "StatDescriptions" / "descriptions_extended.txt"
_SAMPLE_STAT_VALUE = 10
_BASE_QUANTIFIER_COUNT = 19
_POE2_QUANTIFIER_COUNT = 10
_INCLUDED_TRANSLATION_COUNT = 3


@pytest.fixture(scope="module")
def dbase() -> translations.TranslationFile:
    tf = translations.TranslationFile()
    tf.read(str(dbase_path))
    return tf


@pytest.fixture(scope="module")
def dextended() -> translations.TranslationFile:
    tf = translations.TranslationFile(base_dir=str(data_dir))
    tf.read(str(dextended_path))
    return tf


@pytest.fixture(scope="module")
def tcache() -> translations.TranslationFileCache:
    return translations.TranslationFileCache(
        path_or_file_system=str(data_dir),
    )


@pytest.fixture(scope="module")
def ggpk_tc(file_system: FileSystem) -> translations.TranslationFileCache:
    return translations.TranslationFileCache(
        path_or_file_system=file_system,
    )


@pytest.fixture(scope="module")
def tf_data(rr: RelationalReader) -> translations.TranslationFile:
    translation_quantifiers.install_data_dependant_quantifiers(rr)
    tf = translations.TranslationFile()
    tf.read(str(dbase_path))
    return tf


@pytest.fixture(scope="module")
def ts(dbase: translations.TranslationFile) -> translations.TranslationString:
    t = dbase.translations_hash[TranslationId("test_multiple_values")][0]
    tl = t.get_language("English")
    assert tl is not None
    # This only has one entry
    return tl.strings[0]


class TranslationKwargs(TypedDict, total=False):
    use_placeholder: bool | Callable[[int], str]


type FunctionalityCase = tuple[
    list[str],
    list[translations.StatInput],
    list[str],
    str,
    TranslationKwargs,
    TranslationKwargs | None,
]


def _write_csd(path: Path, *parts: str) -> None:
    assert path.write_text("".join(parts), encoding="utf-16") is not None


def _csd_bytes(*parts: str) -> bytes:
    return "".join(parts).encode("utf-16")


def get_test(
    size: int, unid: int, nresults: int, values: Sequence[tuple[int, ...]]
) -> tuple[list[str], list[str]]:
    tags = [f"tag_size{size}_uq{unid}_no{i}" for i in range(1, size + 1)]
    results = [f"tag_size{size}_uq{unid}_v{i}:" + " %s" * size for i in range(1, nresults + 1)]

    for i, v in enumerate(results):
        results[i] = v % values[i]

    return tags, results


def _double_placeholder(index: int) -> str:
    return str(index * 2 + 2)


def _angle_index(index: int) -> str:
    return f"<{index}>"


def _noop_index(column: str) -> None:
    del column


def _translation_test_data(
    data: dict[str, tuple[tuple[int, int, tuple[tuple[int, ...], ...]], ...]],
) -> list[tuple[list[str], object, str]]:
    result: list[tuple[list[str], object, str]] = []
    for size, unique_id, values in data["base"]:
        tags, results = get_test(size, unique_id, len(values), values)
        for i, value in enumerate(values):
            result.append((tags, value, results[i]))
    return result


# Move it up here so install_data_dependant_quantifiers doesn't mess this test
# up
@pytest.mark.shared_native
def test_init(native: Native | None, tcache: translations.TranslationFileCache) -> None:
    assert tcache is not None
    if native is not None:
        assert native("csd.cache", str(data_dir), []) == 0


@pytest.mark.shared_native
def test_get_file(
    native: Native | None,
    tcache: translations.TranslationFileCache,
    dbase: translations.TranslationFile,
    dextended: translations.TranslationFile,
) -> None:
    assert tcache.get_file("Metadata/StatDescriptions/descriptions_base.txt") == dbase, (
        "Files should be identical"
    )
    assert tcache.get_file("Metadata/StatDescriptions/descriptions_extended.txt") == dextended, (
        "Files should be identical"
    )
    if native is not None:
        assert (
            native(
                "csd.cache",
                str(data_dir),
                [
                    "Metadata/StatDescriptions/descriptions_base.txt",
                    "Metadata/StatDescriptions/descriptions_extended.txt",
                ],
            )
            == 2
        )


@pytest.mark.shared_native
def test_getitem(
    native: Native | None,
    tcache: translations.TranslationFileCache,
    dbase: translations.TranslationFile,
    dextended: translations.TranslationFile,
) -> None:
    assert tcache["descriptions_base.txt"] == dbase, "Files should be identical"
    assert tcache["descriptions_extended.txt"] == dextended, "Files should be identical"
    if native is not None:
        assert (
            native(
                "csd.cache",
                str(data_dir),
                ["descriptions_extended.txt", "descriptions_base.txt", "descriptions_extended.txt"],
            )
            == 2
        )


@pytest.mark.shared_native
def test_is_cache_working(native: Native | None, tcache: translations.TranslationFileCache) -> None:
    a = tcache["descriptions_extended.txt"]
    # Should have cached the included file
    tcache.open_files["Metadata/StatDescriptions/descriptions_base.txt"]

    assert tcache["descriptions_extended.txt"] is a, "Cache should return identical object"
    if native is not None:
        assert (
            native(
                "csd.cache",
                str(data_dir),
                ["descriptions_extended.txt", "descriptions_base.txt", "descriptions_extended.txt"],
            )
            == 2
        )


class TestTranslationResults:
    #
    # Data for this section
    #
    data: ClassVar[dict[str, tuple[tuple[int, int, tuple[tuple[int, ...], ...]], ...]]] = {
        "base": (
            # Size, Unique ID,  values
            (1, 1, ((1,),)),
            (1, 2, ((40,), (1,))),
            (1, 3, ((1,),)),
            (1, 4, ((1,),)),
            (2, 1, ((1, 99), (99, 1), (99, 99))),
            (3, 1, ((50, 1, 1), (100, 1, 1))),
        ),
        "quantifier": (),
    }

    functionality_tests: tuple[FunctionalityCase, ...] = (
        # Tags, values, result, message, trr, unused trailing keyargs
        (
            [
                "tag_size1_uq1_no1",
            ],
            [
                1.0,
            ],
            ["tag_size1_uq1_v1: 1"],
            "Test whole float: 1.0 -> 1",
            {},
            {},
        ),
        (
            [
                "tag_size1_uq1_no1",
            ],
            [
                0,
            ],
            [],
            "Zero stat values",
            {},
            None,
        ),
        (
            [
                "tag_size1_uq1_no1",
            ],
            [
                translations.StatRange(0, 30),
            ],
            ["tag_size1_uq1_v1: (0-30)"],
            "Zero stat value as range minimum",
            {},
            None,
        ),
        (
            [
                "tag_size1_uq1_no1",
            ],
            [
                translations.StatRange(-30, 0),
            ],
            ["tag_size1_uq1_v1: (-30-0)"],
            "Zero stat value as range maximum",
            {},
            None,
        ),
        (
            [
                "tag_size1_uq1_no1",
            ],
            [
                translations.StatRange(-40, -30),
            ],
            ["tag_size1_uq1_v1: -(40-30)"],
            "Test double negative range fixup",
            {},
            None,
        ),
        (
            ["tag_skip_size2_uq1_no1", "tag_skip_size2_uq1_no2"],
            [1, 50],
            ["tag_skip_size2_uq1_v1: 50"],
            "Value skip",
            {},
            {},
        ),
        (
            ["test_not_body", "test_not"],
            [50, 0],
            ["Not value fails: 50"],
            "Not test: Testing !0==0",
            {},
            {},
        ),
        (
            ["test_not_body", "test_not"],
            [50, 1],
            ["Not value succeeds: 50"],
            "Not test: Testing !0==1",
            {},
            {},
        ),
        (
            [
                "test_plus",
            ],
            [
                20,
            ],
            ["Plus: +20"],
            "$+d format",
            {},
            {},
        ),
        (
            [
                "test_plus",
            ],
            [
                -20,
            ],
            ["Plus: -20"],
            "$+d format with negative value",
            {},
            {},
        ),
        # Used in skills like hypothermia
        (
            [
                "test_dollar_d",
            ],
            [
                20,
            ],
            ["Test d: 20"],
            "%1$d format",
            {},
            {},
        ),
        (
            ["test_multiple_values", "test_multiple_values2"],
            [42, 1337],
            ["Multiple: 42 1337 42 1337"],
            "multiple values",
            {},
            {},
        ),
        (
            [
                "test_value_not_in_range",
            ],
            [
                0,
            ],
            [],
            "value not in range",
            {},
            None,
        ),
        (
            ["test_placeholder1", "test_placeholder2", "test_placeholder3", "test_placeholder4"],
            [50, 100, 150, 200],
            ["Placeholder: x y z A"],
            "placeholder",
            {
                "use_placeholder": True,
            },
            None,
        ),
        (
            ["test_placeholder1", "test_placeholder2", "test_placeholder3", "test_placeholder4"],
            [50, 100, 150, 200],
            ["Placeholder: 2 4 6 8"],
            "placeholder",
            {
                "use_placeholder": _double_placeholder,
            },
            None,
        ),
        (
            [
                "test_leading_value",
            ],
            [
                50,
            ],
            ["50 to value"],
            "string starting with value",
            {},
            {},
        ),
        (
            [
                "test_uq1_empty_value1",
            ],
            [
                50,
            ],
            ["50 emp1"],
            "Test empty formatter with no positional value, i.e. {}",
            {},
            None,
        ),
        (
            ["test_uq2_empty_value1", "test_uq2_empty_value2"],
            [50, 100],
            ["50 100 emp2"],
            "Test 2 empty formatters with no positional value, i.e. {} {}",
            {},
            None,
        ),
        (
            ["test_uq3_empty_value1", "test_uq3_empty_value2", "test_uq3_empty_value3"],
            [50, 100, 150],
            ["50 100 150 emp3"],
            "Test 3 empty formatters with no positional value, i.e. {} {} {}",
            {},
            None,
        ),
        (
            [
                "test_empty_value_d",
            ],
            [
                50,
            ],
            ["50 emp_value_d"],
            "Test empty formatter with no positional value and the d format type, i.e. {:d}",
            {},
            None,
        ),
        (
            [
                "test_empty_value_plus_d",
            ],
            [
                50,
            ],
            ["+50 emp_value_plus_d"],
            "Test empty formatter with no positional value and the +d format type, i.e. {:+d}",
            {},
            None,
        ),
        #
        # Quantifier tests
        #
        (
            ["test_dollar_d_quantifier_divide_by_one_hundred"],
            [150],
            ["Quantifier /100: 1.5"],
            "Test floating point number with $d format and quantifier",
            {},
            {},
        ),
    )

    live_functionality_tests: tuple[object, ...] = ()
    """live_functionality_tests = (
        # File, Tags, values, result, message, trr, unused trailing keyargs
        (
            'skill_stat_descriptions.csd',
            ['base_number_of_projectiles_in_spiral_nova',
             'projectile_spiral_nova_angle'],
            [32, -720],
            ['Fires Projectiles at all nearby Enemies'],
            'Test partial and order',
            {},
            None,
        ),
    )"""

    test_data: list[tuple[list[str], object, str]] = _translation_test_data(data)

    #
    # Actual tests
    #

    @staticmethod
    @pytest.mark.shared_native
    def test_read(native: Native | None, dbase: translations.TranslationFile) -> None:
        del dbase
        if native is not None:
            assert native("csd.cache", str(data_dir), ["descriptions_base.txt"]) == 1

    @staticmethod
    @pytest.mark.shared_native
    def test_read_with_include(
        native: Native | None, dextended: translations.TranslationFile
    ) -> None:
        del dextended
        if native is not None:
            assert (
                native(
                    "csd.cache",
                    str(data_dir),
                    [
                        "descriptions_extended.txt",
                        "descriptions_base.txt",
                        "descriptions_extended.txt",
                    ],
                )
                == 2
            )

    @staticmethod
    @pytest.mark.parametrize(("tags", "values", "result"), test_data)
    @pytest.mark.shared_native
    def test_get_translation_simple(
        native: Native | None,
        dbase: translations.TranslationFile,
        tags: list[str],
        values: list[translations.StatInput],
        result: str,
    ) -> None:
        assert dbase.get_translation(tags, list(values)).lines[0] == result
        if native is not None:
            assert native("csd.lines", str(dbase_path), tags, values) == [result]

    @staticmethod
    @pytest.mark.parametrize("case", functionality_tests)
    @pytest.mark.shared_native
    def test_functionality(
        native: Native | None,
        dbase: translations.TranslationFile,
        case: FunctionalityCase,
    ) -> None:
        tags, values, result, message, kwargs, _rkwargs = case
        assert dbase.get_translation(tags, values, **kwargs).lines == result, (
            f"{message}: 'normal failed'"
        )
        if native is not None:
            assert (
                native(
                    "csd.lines",
                    str(dbase_path),
                    tags,
                    values,
                    "double"
                    if callable(kwargs.get("use_placeholder"))
                    else kwargs.get("use_placeholder", False),
                )
                == result
            )

    @staticmethod
    @pytest.mark.obsolete("The Python test always skips because its live case list is empty")
    def test_live_functionality(ggpk_tc: translations.TranslationFileCache) -> None:
        del ggpk_tc
        pytest.skip(
            "no live translation fixture: live_functionality_tests is empty; add a real table under tests/unit/game/formats/fixtures"
        )

    @staticmethod
    @pytest.mark.shared_native
    def test_quantifier_mod_value_to_item_class(
        native: Native | None, tf_data: translations.TranslationFile, rr: RelationalReader
    ) -> None:
        rr["ItemClasses.dat"].build_index("Id")
        row = rr["ItemClasses.dat"].index["Id"]["Bow"]
        index = row.rowid
        if (rr.specification.poe2_patch or ()) >= (1, 0, 0, 1):
            mods = rr["Mods.dat"]
            mods.ensure_index("Id")
            drop = mods.index["Id"]["DarkshrineDrop5RareBows"]
            stat_min = drop["Stat2Min"]
            assert isinstance(stat_min, int)
            index = stat_min
            assert index == drop["Stat2Max"] != row.rowid
        assert tf_data.get_translation(
            ["test_quantifier_mod_value_to_item_class"], [index]
        ).lines == [
            "Item class: {}".format(row["Name"]),
        ]
        if native is not None:
            assert native(
                "csd.lookup",
                dbase_path.read_text(encoding="utf-16"),
                {"ItemClasses.dat64": {index: row["Name"]}},
                ["test_quantifier_mod_value_to_item_class"],
                [index],
            ) == [f"Item class: {row['Name']}"]

    @staticmethod
    @pytest.mark.shared_native
    def test_quantifier_tempest_mod_text(
        native: Native | None, tf_data: translations.TranslationFile, rr: RelationalReader
    ) -> None:
        rr["Mods.dat"].build_index("Id")
        row = rr["Mods.dat"].index["Id"]["MapEclipseItemsDropCorrupted"]
        tags = [
            "test_quantifier_tempest_mod_text",
        ]
        values: list[translations.StatInput] = [
            int(row.rowid),
        ]
        result = [
            f"Mod: {row['Name']}",
        ]

        assert tf_data.get_translation(tags, values).lines == result, "normal failed"
        if native is not None:
            assert (
                native(
                    "csd.lookup",
                    dbase_path.read_text(encoding="utf-16"),
                    {"Mods.dat64": {row.rowid: row["Name"]}},
                    tags,
                    values,
                )
                == result
            )

    @staticmethod
    @pytest.mark.shared_native
    def test_reminderstring(
        native: Native | None, tf_data: translations.TranslationFile, rr: RelationalReader
    ) -> None:
        table = rr["ClientStrings.dat"]
        table.build_index("Id")
        try:
            row = table.index["Id"]["ReminderTextLowLife"]
        except KeyError:
            pytest.skip("ClientStrings has no ReminderTextLowLife row in this game version")
        if not row:
            pytest.skip("ClientStrings has no ReminderTextLowLife row in this game version")
        row = row[0]
        tags = [
            "test_quantifier_reminderstring",
        ]
        values: list[translations.StatInput] = [
            1,
        ]
        result = OrderedDict((("reminderstring", row["Text"]),))

        tr = tf_data.get_translation(tags, values)
        output = tr.matches[0].output
        assert output is not None
        assert output.extra_strings == result
        if native is not None:
            assert (
                native(
                    "csd.extras",
                    dbase_path.read_text(encoding="utf-16"),
                    {"ClientStrings.dat64": {"ReminderTextLowLife": row["Text"]}},
                    tags,
                    values,
                )
                == result
            )


class TestTranslation:
    pass


class TestTranslationLanguage:
    pass


class TestTranslationString:
    @staticmethod
    @pytest.mark.shared_native
    def test_original_string(native: Native | None, ts: translations.TranslationString) -> None:
        assert ts.string == "Multiple: {0} {1} {0} {1}"
        if native is not None:
            assert native("csd.template", str(dbase_path), "test_multiple_values") == ts.string

    @staticmethod
    @pytest.mark.shared_native
    def test_formats_range_and_custom_placeholders(
        native: Native | None,
        ts: translations.TranslationString,
    ) -> None:
        formatted = ts.format_string([translations.StatRange(1, 3), 5], [True, False])
        assert formatted.string == "Multiple: (1-3) 5 (1-3) 5"
        assert formatted.formatted_values == [("1", "3"), ("5", "5")]

        placeholders = ts.format_string([1, 2], [False, False], _angle_index)
        assert placeholders.string == "Multiple: <0> <1> <2> <3>"
        assert placeholders.formatted_values == [None, None]
        if native is not None:
            assert native("csd.format", ts.string, [translations.StatRange(1, 3), 5], False) == [
                formatted.string,
                [["1", "3"], ["5", "5"]],
            ]
            assert native("csd.format", ts.string, [1, 2], "angle") == [
                placeholders.string,
                [None, None],
            ]


@pytest.mark.parametrize(("game", "other"), [(1, 2), (2, 1)])
@pytest.mark.shared_native
def test_custom_translation_override_only_replaces_the_selected_game(
    native: Native | None, dbase: translations.TranslationFile, game: int, other: int
) -> None:
    unchanged = translations.get_custom_translation_file(sequel=other)
    try:
        translations.set_custom_translation_file(str(dbase_path), sequel=game)
        assert translations.get_custom_translation_file(sequel=game) == dbase
        assert translations.get_custom_translation_file(sequel=other) is unchanged
    finally:
        translations.set_custom_translation_file(sequel=game)
    if native is not None:
        assert native("csd.override", game, other, str(dbase_path)) == [True, True]


"""def test_tag1_value1():
    t = ['life_regeneration_rate_+%']
    values = {
        'life_regeneration_rate_+%': [-2, ],
    }
    _expected_result_assert(t, values)

def test_tag2_value2():
    t = ['minimum_added_fire_damage_per_active_buff', 'maximum_added_fire_damage_per_active_buff']
    values = {
        'Adds 1 maximum Fire Damage per Buff on You': [0, 1],
        'Adds 1 minimum Fire Damage per Buff on You': [1, 0],
        'Adds 1-1 Fire Damage per Buff on You': [1, 1],
    }
    _expected_result_assert(t, values)

def test_tag2_value1():
    t = ['base_chance_to_freeze_%']
    values = {
        '50% chance to Freeze': [50, ],
        '99% chance to Freeze': [99,],
        'Always Freeze': [100,],
    }
    _expected_result_assert(t, values)"""


@pytest.mark.parametrize(
    ("language", "damage", "parsed"),
    [
        ("English", "Damage 10", ["English"]),
        ("German", "Schaden 10", ["English", "German"]),
        ("Italian", "Damage 10", ["English"]),
        (None, "Damage 10", ["English", "French", "German"]),
    ],
)
@pytest.mark.shared_native
def test_localized_cache_keeps_english_fallback_through_includes(
    native: Native | None, tmp_path: Path, language: str | None, damage: str, parsed: list[str]
) -> None:
    source = tmp_path / "Data" / "StatDescriptions"
    source.mkdir(parents=True)
    assert (source / "specific.csd").write_text(
        'include "Data/StatDescriptions/base.csd"\n', encoding="utf-16"
    ) is not None
    _write_csd(
        source / "base.csd",
        'description\n 1 damage\n 1\n # "Damage {0}"\n',
        'lang "French"\n 1\n # "Dégâts {0}"\n',
        'lang "German"\n 1\n # "Schaden {0}"\n',
        'description\n 1 life\n 1\n # "Life {0}"\n',
    )
    cache = translations.TranslationFileCache(
        path_or_file_system=str(tmp_path), sequel=2, language=language
    )
    tf = cache["specific.csd"]
    assert tf.get_translation(["damage", "life"], [10, 5], lang=language).lines == [
        damage,
        "Life 5",
    ]
    block = tf.translations_hash[TranslationId("damage")][0]
    assert [entry.language for entry in block.languages] == parsed
    if native is not None:
        assert native(
            "csd.languages", str(source / "specific.csd"), language, ["damage", "life"], [10, 5]
        ) == [[damage, "Life 5"], parsed]


@pytest.mark.parametrize("language", [None, "English", "German", "French"])
@pytest.mark.parametrize("share_includes", [False, True])
@pytest.mark.ported("translations.goose")
def test_localized_override_keeps_the_same_stat_order(
    tmp_path: Path,
    language: str | None,
    *,
    share_includes: bool,
) -> None:
    source = tmp_path / "Data" / "StatDescriptions"
    source.mkdir(parents=True)
    damage = 'description\n 1 damage\n 1\n # "Damage {0}"\nlang "French"\n 1\n # "Dégâts {0}"\n'
    life = 'description\n 1 life\n 1\n # "Life {0}"\n'
    assert (source / "base.csd").write_text(damage + life, encoding="utf-16") is not None
    assert (source / "skill.csd").write_text(
        'include "Data/StatDescriptions/base.csd"\n' + damage.replace("Dégâts", "Dommages") + life,
        encoding="utf-16",
    ) is not None
    cache = translations.TranslationFileCache(
        path_or_file_system=str(tmp_path),
        sequel=2,
        language=language,
        share_includes=share_includes,
    )
    result = cache["skill.csd"].get_translation(["damage", "life"], [1, 2])
    # Keep the new position of the changed block and the old one for an exact copy.
    assert result.tf_indices == [2, 1]


@pytest.mark.shared_native
def test_translation_error_identifies_stat_and_does_not_print_client_text(
    native: Native | None,
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = "description\r\n\t1 strength\r\n\t1\r\n\t\tbroken\r\n"
    with pytest.raises(ParserError, match="strength"):
        translations.TranslationFile().read(source.encode("utf-16"))
    assert not capsys.readouterr().out
    if native is not None:
        assert "strength" in native.reject("csd.inline", source, [], [])


@pytest.mark.shared_native
def test_missing_companion_is_zero_in_the_text_and_result(native: Native | None) -> None:
    tf = translations.TranslationFile()
    tf.read('description\n 2 low high\n 1\n # # "Range {0} to {1}"\n'.encode("utf-16"))
    with pytest.warns(translations.PartialTagMatchWarning, match="low, high"):
        result = tf.get_translation(["high"], [7])
    assert result.lines == ["Range 0 to 7"]
    assert result.matches[0].inputs == [0, 7]
    assert result.matches[0].omitted == (result.matches[0].translation.ids[0],)

    # A missing input is not the same as an explicit zero. Reusing the
    # translation cache across variants must not leak evidence between them.
    with translations.collect_partial_inputs() as first:
        with pytest.warns(translations.PartialTagMatchWarning):
            assert tf.get_translation(["high"], [7]) is not None
        with translations.collect_partial_inputs() as second:
            assert tf.get_translation(["high"], {"high": 7, "low": 0}) is not None
    assert first == {"low"}
    assert second == set()
    if native is not None:
        assert native(
            "csd.matches", 'description\n 2 low high\n 1\n # # "Range {0} to {1}"\n', ["high"], [7]
        ) == [[[0, 7], ["low"], "Range 0 to 7", [], {}]]


@pytest.mark.shared_native
def test_virtual_stat_alias_preserves_the_original_values(native: Native | None) -> None:
    key = "corrosive_shroud_maximum_stored_poison_damage"
    alias = "virtual_plague_bearer_maximum_stored_poison_damage"
    tf = translations.TranslationFile()
    tf.read(f'description\n 1 {alias}\n 1\n # "Damage {{0}}"\n'.encode("utf-16"))
    values = {key: _SAMPLE_STAT_VALUE}
    result = tf.get_translation([key], values)
    assert result.lines == [f"Damage {_SAMPLE_STAT_VALUE}"]
    assert result.source_ids == [alias]
    assert result.source_values[alias] == _SAMPLE_STAT_VALUE
    assert values == {key: _SAMPLE_STAT_VALUE}
    if native is not None:
        assert native(
            "csd.source", f'description\n 1 {alias}\n 1\n # "Damage {{0}}"\n', [key], values
        ) == [result.lines, [alias], {alias: _SAMPLE_STAT_VALUE}]


@pytest.mark.ported("translations.goose")
def test_translation_rank_keeps_first_exact_and_prefers_quality() -> None:
    dictionary = translations.TranslationFile(
        _csd_bytes(
            "description\n 1 count\n 6\n",
            ' # "Fallback {0}"\n',
            ' 5 "Exact {0}"\n',
            ' 5 "Later exact {0}"\n',
            ' # gem_quality "Quality fallback {0}"\n',
            ' 7 gem_quality "Exact quality {0}"\n',
            ' 7 gem_quality "Later exact quality {0}"\n',
        )
    )
    assert dictionary.get_translation(["count"], [5]).lines == ["Exact 5"]
    assert dictionary.get_translation(["count"], [9]).lines == ["Fallback 9"]
    assert dictionary.get_translation(["count"], [5], restriction="gem_quality").lines == [
        "Quality fallback 5"
    ]
    assert dictionary.get_translation(["count"], [7], restriction="gem_quality").lines == [
        "Exact quality 7"
    ]


@pytest.mark.shared_native
def test_matcher_deduplicates_compounds_in_first_seen_order(native: Native | None) -> None:
    source = _csd_bytes(
        'description\n 2 a b\n 1\n # # "Both {0}/{1}"\n',
        'description\n 1 solo\n 1\n # "Single {0}"\n',
        'description\n 2 b a\n 1\n # # "Reversed {0}/{1}"\n',
    )
    with pytest.warns(translations.DuplicateIdentifierWarning):
        dictionary = translations.TranslationFile(source)

    result = dictionary.get_translation(["solo", "b", "a", "a"], [4, 6, 8, 9])

    assert result.lines == ["Single 4", "Both 9/6", "Reversed 6/9"]
    assert result.tf_indices == [1, 0, 2]
    assert result.formatted_values == {"solo": ("4", "4"), "a": ("9", "9"), "b": ("6", "6")}
    if native is not None:
        assert native(
            "csd.order", source.decode("utf-16"), ["solo", "b", "a", "a"], [4, 6, 8, 9]
        ) == [
            result.lines,
            result.tf_indices,
            {k: list(pair) for k, pair in result.formatted_values.items()},
        ]


@pytest.mark.shared_native
def test_merge_offsets_each_description_once_and_keeps_cached_order(native: Native | None) -> None:
    source = translations.TranslationFile()
    source.read(
        (
            'description\n 2 str dex\n 1\n # # "Both {0} {1}"\n'
            'description\n 1 int\n 1\n # "Int {0}"\n'
        ).encode("utf-16")
    )
    for _ in range(2):
        target = translations.TranslationFile()
        target.read('description\n 1 life\n 1\n # "Life {0}"\n'.encode("utf-16"))
        target.merge(source)
        result = target.get_translation(["life", "str", "dex", "int"], [1, 2, 3, 4])
        assert result.lines == ["Life 1", "Both 2 3", "Int 4"]
        assert result.tf_indices == [0, 1, 2]
        assert [entry.tf_index for entry in source.translations] == [0, 1]
    if native is not None:
        assert (
            native(
                "csd.merge",
                'description\n 1 life\n 1\n # "Life {0}"\n',
                'description\n 2 str dex\n 1\n # # "Both {0} {1}"\ndescription\n 1 int\n 1\n # "Int {0}"\n',
                ["life", "str", "dex", "int"],
                [1, 2, 3, 4],
            )
            == [[["Life 1", "Both 2 3", "Int 4"], [0, 1, 2], [0, 1]]] * 2
        )


@pytest.mark.parametrize("share_includes", [False, True])
@pytest.mark.shared_native
def test_merged_stat_order_accounts_for_removed_entries(
    native: Native | None,
    tmp_path: Path,
    *,
    share_includes: bool,
) -> None:
    root = tmp_path / "Data" / "StatDescriptions"
    root.mkdir(parents=True)
    _write_csd(
        root / "base.csd",
        'description\n 2 old companion\n 1\n # # "Old {0} {1}"\n',
        'description\n 1 life\n 1\n # "Life {0}"\n',
        "no_description old\n",
    )
    assert (root / "child.csd").write_text(
        'include "Data/StatDescriptions/base.csd"\ndescription\n 1 mana\n 1\n # "Mana {0}"\n',
        encoding="utf-16",
    ) is not None
    cache = translations.TranslationFileCache(
        path_or_file_system=str(tmp_path), sequel=2, share_includes=share_includes
    )
    child = cache["child.csd"]
    result = child.get_translation(["life", "mana"], [5, 6])
    assert result.tf_indices == [1, 2]
    assert child.get_translation(["companion"], [1]).lines == []
    assert child.suppresses("old")
    assert not child.suppresses("companion")
    assert [entry.ids for entry in child.translations] == [["life"], ["mana"]]
    if native is not None:
        assert native(
            "csd.describe",
            str(root / "child.csd"),
            ["life", "mana", "companion"],
            [5, 6, 1],
            share_includes,
        ) == [["Life 5", "Mana 6"], [1, 2], ["old"], [["life"], ["mana"]]]


@pytest.mark.shared_native
def test_custom_hidden_is_a_marker_not_text(native: Native | None, tmp_path: Path) -> None:
    source = tmp_path / "custom.csd"
    _write_csd(
        source,
        'description\n 1 first\n 1\n # "First {0}" custom_hidden\n',
        'description\n 1 second\n 1\n # "Second {0}"\n',
    )
    translation_file = translations.TranslationFile()
    translation_file.read(str(source))

    result = translation_file.get_translation(["first", "second"], [1, 2])

    assert result.lines == ["First 1", "Second 2"]
    assert [m.output.markers for m in result.matches if m.output] == [
        frozenset({"custom_hidden"}),
        frozenset(),
    ]
    assert [m.output.extra_strings for m in result.matches if m.output] == [
        OrderedDict(),
        OrderedDict(),
    ]
    if native is not None:
        assert native("csd.matches", str(source), ["first", "second"], [1, 2]) == [
            [[1], [], "First 1", ["custom_hidden"], {}],
            [[2], [], "Second 2", [], {}],
        ]


@pytest.mark.parametrize(
    ("name", "divisor"),
    [
        ("divide_by_one_hundred", 100),
        ("milliseconds_to_seconds", 1000),
        ("per_minute_to_per_second", 60),
    ],
)
@pytest.mark.ported("translations.goose")
def test_fixed_and_optional_quantifier_decimals(name: str, divisor: int) -> None:
    source = (
        'description\n 4 a b c d\n 1\n # # # # "{0}/{1}/{2}/{3}" '
        f"{name}_0dp 1 {name}_1dp 2 {name}_2dp 3 {name}_2dp_if_required 4\n"
    )
    file = translations.TranslationFile()
    file.read(source.encode("utf-16"))
    values: list[translations.StatInput] = [divisor * 3 // 2, divisor, divisor // 2, divisor // 2]
    assert file.get_translation(["a", "b", "c", "d"], values).lines == ["1/1.0/0.50/0.5"]


@pytest.mark.shared_native
def test_reader_quantifiers_follow_client_order_and_patch_without_loading_tables(
    native: Native | None,
    tmp_path: Path,
) -> None:
    registry = translations.TranslationQuantifierHandler
    defaults = dict(registry.handlers)

    def install(
        game: Literal[1, 2], patch: tuple[int, ...] | None = None
    ) -> dict[str, translations.TranslationQuantifier]:
        spec = Specification(game)
        spec.poe2_patch = patch
        reader = RelationalReader(specification=spec, path_or_file_system=str(tmp_path))
        installed: dict[str, translations.TranslationQuantifier] = {}
        with (
            translations.use_translation_quantifiers(installed),
            patch_object.object(
                registry, "install_quantifier", wraps=registry.install_quantifier
            ) as register,
        ):
            translation_quantifiers.install_data_dependant_quantifiers(reader)
        assert register.call_count == len(installed)
        assert not reader.open_files
        return installed

    first = install(1)
    second = install(2, (1, 0, 0, 0))
    released = install(2, (1, 0, 0, 1))
    assert len(first) == _BASE_QUANTIFIER_COUNT
    assert len(second) == _POE2_QUANTIFIER_COUNT
    assert (
        list(first)[:6]
        == list(second)[:6]
        == [
            "reminderstring",
            "custom_client_string",
            "mod_value_to_item_class",
            "tempest_mod_text",
            "tree_expansion_jewel_passive",
            "passive_hash",
        ]
    )
    assert [name for name in defaults if name in first or name in second] == list(first | second)
    assert list(released) == [
        *list(second)[:6],
        "soul_entrapment_soul_name",
        "headhunter_indexable_monster_mod_name",
        "lesser_affinity",
        "medium_affinity",
        "greater_affinity",
        "conquerors_reforge_currency_hash_index",
        *list(second)[6:],
    ]
    assert first["passive_hash"] is not second["passive_hash"]
    assert registry.handlers == defaults
    if native is not None:
        for game_id, patch, handlers in (
            (1, None, first),
            (2, "1.0.0.0", second),
            (2, "1.0.0.1", released),
        ):
            assert native("csd.registry", game_id, patch) == [list(handlers), []]


@pytest.mark.shared_native
def test_client_lookup_uses_unsigned_wager_hash_and_soul_index(native: Native | None) -> None:
    class Reader(UserDict[str, object]):
        specification: Specification = Specification(2)

    def indexed(column: str, rows: object) -> SimpleNamespace:
        return SimpleNamespace(index={column: rows}, ensure_index=_noop_index)

    reader = Reader()
    reader.specification.poe2_patch = (1, 0, 0, 1)
    reader["UltimatumWagerTypes.dat64"] = indexed(
        "HASH16",
        {
            54496: [{"DisplayText": "20 Regal Orbs"}],
            123: [],
            234: [{"DisplayText": "A"}, {"DisplayText": "B"}],
        },
    )
    reader["UniqueSoulEntrapment.dat64"] = indexed("Unknown0", {1: [{"Id": "Steel"}]})
    reader["SkillGemsForUniqueStat.dat64"] = indexed("Index", {0: []})
    with translations.use_translation_quantifiers({}):
        translation_quantifiers.install_data_dependant_quantifiers(
            cast("RelationalReader", cast("object", reader))
        )
        file = translations.TranslationFile()
        file.read(
            (
                'description\n 1 a\n 1\n # "Sacrifice {0}" ultimatum_wager_type_hash 1\n'
                'description\n 1 b\n 1\n # "Soulflame of {0}" soul_entrapment_soul_name 1\n'
                'description\n 2 c d\n 1\n # # "+{0} to all {1} Skills" specific_skill 2\n'
            ).encode("utf-16")
        )
        assert file.get_translation(["a", "b", "c", "d"], [-11040, 1, 2, 0]).lines == [
            "Sacrifice 20 Regal Orbs",
            "Soulflame of Steel",
            "+2 to all &lt;Skill Name&gt; Skills",
        ]
        with pytest.raises(ValueError, match="no UltimatumWagerTypes"):
            assert file.get_translation(["a"], [123]) is not None
        with pytest.raises(ValueError, match="ambiguous"):
            assert file.get_translation(["a"], [234]) is not None
    if native is not None:
        source = 'description\n 1 a\n 1\n # "Sacrifice {0}" ultimatum_wager_type_hash 1\ndescription\n 1 b\n 1\n # "Soulflame of {0}" soul_entrapment_soul_name 1\ndescription\n 2 c d\n 1\n # # "+{0} to all {1} Skills" specific_skill 2\n'.encode(
            "utf-16"
        ).decode("utf-16")
        tables = {k: v.index for k, v in reader.items() if isinstance(v, SimpleNamespace)}
        assert native("csd.lookup", source, tables, ["a", "b", "c", "d"], [-11040, 1, 2, 0]) == [
            "Sacrifice 20 Regal Orbs",
            "Soulflame of Steel",
            "+2 to all &lt;Skill Name&gt; Skills",
        ]
        for value, reason in ((123, "no UltimatumWagerTypes"), (234, "ambiguous")):
            assert reason in native.reject("csd.lookup", source, tables, ["a"], [value])


@pytest.mark.shared_native
def test_poe2_drop_choices_are_not_item_class_rows(native: Native | None) -> None:
    class Reader(UserDict[str, object]):
        specification: Specification = Specification(2)

    reader = Reader()
    reader.specification.poe2_patch = (1, 0, 0, 1)
    reader["ItemClasses.dat64"] = [{"Id": "LifeFlask", "Name": "Life Flasks"}]
    stat = {"Id": "unique_map_boss_class_of_rare_items_to_drop"}
    row = {"Stat2": stat, "Stat2Min": 0, "Stat2Max": 0}
    reader["Mods.dat64"] = [
        {**row, "Id": "DarkshrineDrop5RareAmulets_"},
        {**row, "Id": "DarkshrineDrop5RareRings", "Stat2Max": 23},
        {**row, "Id": "DarkshrineDrop5RareWands", "Stat2": None},
    ]
    with translations.use_translation_quantifiers({}):
        translation_quantifiers.install_data_dependant_quantifiers(
            cast("RelationalReader", cast("object", reader))
        )
        file = translations.TranslationFile()
        file.read(
            'description\n 2 a b\n 1\n # # "{0} Rare {1}" mod_value_to_item_class 2\n'.encode(
                "utf-16"
            )
        )
        assert file.get_translation(["a", "b"], [5, 0]).lines == ["5 Rare Amulets"]
        assert file.get_translation(["a", "b"], [5, 1]).lines == ["5 Rare &lt;item class 1&gt;"]
    if native is not None:
        source = 'description\n 2 a b\n 1\n # # "{0} Rare {1}" mod_value_to_item_class 2\n'.encode(
            "utf-16"
        ).decode("utf-16")
        for value, name in ((0, "Amulets"), (1, "&lt;item class 1&gt;")):
            assert native("csd.lookup", source, dict(reader), ["a", "b"], [5, value]) == [
                "5 Rare " + name
            ]


@pytest.mark.shared_native
def test_mod_choices_use_independent_affinity_indices_and_real_monster_rows(
    native: Native | None,
) -> None:
    class Reader(UserDict[str, object]):
        specification: Specification = Specification(2)

    reader = Reader()
    reader.specification.poe2_patch = (1, 0, 0, 1)
    reader["Affinities.dat64"] = [
        {"AffinityTier": {"Id": key}, "Unknown0": index, "Id": f"{label} {name} Affinity"}
        for key, label in [("Lesser", "Lesser"), ("Medium", "Moderate"), ("Greater", "Greater")]
        for index, name in [(2, "Glacial"), (1, "Molten")]
    ]
    reader["IndexableMonsterMods.dat64"] = [{"Index": 2, "ModsRow": 0}, {"Index": 1, "ModsRow": 1}]
    reader["Mods.dat64"] = SimpleNamespace(table_data=[{"Name": "Shrouded"}, {"Name": "Hungering"}])

    with translations.use_translation_quantifiers({}):
        translation_quantifiers.install_data_dependant_quantifiers(
            cast("RelationalReader", cast("object", reader))
        )
        file = translations.TranslationFile()
        file.read(
            (
                'description\n 1 a\n 1\n # "Grants {0}" medium_affinity 1\n'
                'description\n 1 b\n 1\n # "Steal {0}" headhunter_indexable_monster_mod_name 1\n'
            ).encode("utf-16")
        )
        assert file.get_translation(["a", "b"], [1, 2]).lines == [
            "Grants Moderate Molten Affinity",
            "Steal Shrouded",
        ]
        ranges = dict.fromkeys(["a", "b"], translations.StatRange(1, 2))
        assert file.get_translation(["a", "b"], ranges).lines == [
            "Grants a Moderate Affinity",
            "Steal a specific Monster Modifier",
        ]
        with pytest.raises(ValueError, match="unknown choice"):
            assert file.get_translation(["a"], [3]) is not None
    if native is not None:
        source = 'description\n 1 a\n 1\n # "Grants {0}" medium_affinity 1\ndescription\n 1 b\n 1\n # "Steal {0}" headhunter_indexable_monster_mod_name 1\n'.encode(
            "utf-16"
        ).decode("utf-16")
        tables = {
            k: v.table_data if isinstance(v, SimpleNamespace) else v for k, v in reader.items()
        }
        assert native("csd.lookup", source, tables, ["a", "b"], [1, 2]) == [
            "Grants Moderate Molten Affinity",
            "Steal Shrouded",
        ]
        assert native("csd.lookup", source, tables, ["a", "b"], ranges) == [
            "Grants a Moderate Affinity",
            "Steal a specific Monster Modifier",
        ]
        assert "unknown choice" in native.reject("csd.lookup", source, tables, ["a"], [3])


@pytest.mark.shared_native
def test_reader_quantifier_resolves_a_real_item_class_only_when_used(native: Native | None) -> None:
    root = Path(__file__).resolve().parents[3] / "fixtures" / "minimal_data"
    reader = RelationalReader(path_or_file_system=str(root), relation_columns={})
    with translations.use_translation_quantifiers({}):
        translation_quantifiers.install_data_dependant_quantifiers(reader)
        file = translations.TranslationFile()
        file.read(
            'description\n 1 mystat\n 1\n # "Class: {0}" mod_value_to_item_class 1\n'.encode(
                "utf-16"
            )
        )
        assert not reader.open_files
        assert file.get_translation(["mystat"], [5]).lines == ["Class: Rings"]
        assert list(reader.open_files) == ["Data/ItemClasses.datc64"]
    if native is not None:
        source = 'description\n 1 mystat\n 1\n # "Class: {0}" mod_value_to_item_class 1\n'.encode(
            "utf-16"
        ).decode("utf-16")
        assert native("csd.resolve", source, str(root), ["mystat"], [5]) == [
            [],
            ["Class: Rings"],
            ["Data/ItemClasses.datc64"],
        ]


@pytest.mark.obsolete("Injects a Python module missing an enum into the dynamic handler registry")
def test_missing_tempest_enum_stops_registration_at_the_same_lookup(tmp_path: Path) -> None:
    spec = Specification(1)
    spec.constants = ModuleType("incomplete")
    reader = RelationalReader(specification=spec, path_or_file_system=str(tmp_path))
    installed: dict[str, translations.TranslationQuantifier] = {}
    with (
        translations.use_translation_quantifiers(installed),
        pytest.raises(TypeError, match="Constants namespace is missing MOD_GENERATION_TYPE"),
    ):
        translation_quantifiers.install_data_dependant_quantifiers(reader)
    assert list(installed) == ["reminderstring", "custom_client_string", "mod_value_to_item_class"]
    assert not reader.open_files


@pytest.mark.obsolete(
    "Mutates Python callback registries and tests Python callback types. Native marker rendering is checked separately"
)
def test_marker_and_text_quantifiers_are_handled_differently() -> None:
    # The default keeps the result constructor compatible for existing callers.
    assert translations.TranslationStringFormatResult("x", [], [], {}, []).markers == frozenset()

    handler = translations.TranslationQuantifierHandler()
    types = translations.TranslationQuantifier.QuantifierTypes
    marker = translations.TranslationQuantifier(id="test_marker_quantifier", type=types.MARKER)
    text = translations.TranslationQuantifier(
        id="test_text_quantifier", type=types.STRING, handler=lambda: "text"
    )
    bad = translations.TranslationQuantifier(
        id="test_bad_text_quantifier", type=types.STRING, handler=lambda: True
    )
    try:
        handler.marker_handlers[translations.MarkerKind(marker.id)] = []
        handler.string_handlers[text.id] = []
        _quantified, strings, markers, _formats = handler.handle([], [])
        assert markers == {marker.id}
        assert strings == OrderedDict(((text.id, "text"),))

        handler.string_handlers[bad.id] = []
        with pytest.raises(TypeError, match="did not return text"):
            assert handler.handle([], []) is not None
    finally:
        for name in (marker.id, text.id, bad.id):
            if name in translations.TranslationQuantifierHandler.handlers:
                del translations.TranslationQuantifierHandler.handlers[name]


@pytest.mark.parametrize("share_includes", [False, True])
@pytest.mark.shared_native
def test_include_overrides_and_removes_translations_without_reordering(
    native: Native | None,
    tmp_path: Path,
    *,
    share_includes: bool,
) -> None:
    source = tmp_path / "Data" / "StatDescriptions"
    source.mkdir(parents=True)
    _write_csd(
        source / "base.csd",
        'description\n 1 damage\n 1\n # "Old damage {0}"\n',
        'description\n 1 obsolete\n 1\n # "Obsolete {0}"\n',
        'description\n 1 life\n 1\n # "Life {0}"\n',
    )
    _write_csd(
        source / "skill.csd",
        'include "Data/StatDescriptions/base.csd"\n',
        "no_description obsolete\n",
        'description\n 1 damage\n 1\n # "New damage {0}"\n',
    )
    cache = translations.TranslationFileCache(
        path_or_file_system=str(tmp_path), sequel=2, share_includes=share_includes
    )
    assert (source / "nested.csd").write_text(
        'include "Data/StatDescriptions/skill.csd"\n', encoding="utf-16"
    ) is not None
    nested = cache["nested.csd"]
    assert nested.get_translation(["damage", "life", "obsolete"], [10, 5, 1]).lines == [
        "New damage 10",
        "Life 5",
    ]
    tf = cache["skill.csd"]
    assert [entry.ids for entry in tf.translations] == [["life"], ["damage"]]
    assert tf.get_translation(["damage", "life", "obsolete"], [10, 5, 1]).lines == [
        "New damage 10",
        "Life 5",
    ]
    assert cache["base.csd"].get_translation(["damage"], [10]).lines == ["Old damage 10"]
    if native is not None:
        assert native(
            "csd.includes",
            str(source),
            ["nested.csd", "skill.csd", "base.csd"],
            ["damage", "life", "obsolete"],
            [10, 5, 1],
            share_includes,
        ) == [[["New damage 10", "Life 5"], [["life"], ["damage"]]]] * 2 + [
            [["Old damage 10", "Life 5", "Obsolete 1"], [["damage"], ["obsolete"], ["life"]]]
        ]


@pytest.mark.parametrize("share_includes", [False, True])
@pytest.mark.shared_native
def test_quality_only_description_preserves_shared_normal_text(
    native: Native | None,
    tmp_path: Path,
    *,
    share_includes: bool,
) -> None:
    directory = tmp_path / "Data" / "StatDescriptions"
    directory.mkdir(parents=True)
    assert (directory / "base.csd").write_text(
        'description\n 1 radius\n 1\n # "Radius {0}"\n', encoding="utf-16"
    ) is not None
    _write_csd(
        directory / "child.csd",
        'include "Data/StatDescriptions/base.csd"\n',
        'description\n 1 radius\n 1\n # gem_quality "Extra {0}"\n',
        'description\n 1 charge\n 2\n # "Charges {0}"\n # gem_quality "More {0}"\n',
    )
    cache = translations.TranslationFileCache(
        path_or_file_system=str(tmp_path), sequel=2, share_includes=share_includes
    )
    child = cache["child.csd"]
    for _ in range(2):
        tags = ["radius", "charge"]
        assert child.get_translation(tags, [2, 3]).lines == ["Radius 2", "Charges 3"]
        assert child.get_translation(tags, [2, 3], restriction="gem_quality").lines == [
            "Extra 2",
            "More 3",
        ]
        assert cache["base.csd"].get_translation(
            ["radius"], [2], restriction="gem_quality"
        ).lines == ["Radius 2"]
        # Materialize the include before looking up again.
        assert len(child.translations) == _INCLUDED_TRANSLATION_COUNT
    if native is not None:
        assert (
            native(
                "csd.quality",
                str(directory / "child.csd"),
                ["radius", "charge"],
                [2, 3],
                share_includes,
            )
            == [
                [
                    ["Radius 2", "Charges 3"],
                    ["Extra 2", "More 3"],
                    ["Radius 2"],
                    _INCLUDED_TRANSLATION_COUNT,
                ]
            ]
            * 2
        )


@pytest.mark.shared_native
def test_custom_overrides_keep_the_shared_dictionary_lazy(
    native: Native | None, tmp_path: Path
) -> None:
    source = tmp_path / "Data" / "StatDescriptions"
    source.mkdir(parents=True)
    assert (source / "base.csd").write_text(
        'description\n 1 life\n 1\n # "Life {0}"\n', encoding="utf-16"
    ) is not None
    assert (source / "child.csd").write_text(
        'include "Data/StatDescriptions/base.csd"\ndescription\n 1 mana\n 1\n # "Mana {0}"\n',
        encoding="utf-16",
    ) is not None
    custom = translations.TranslationFile()
    custom.read('description\n 1 mana\n 1\n # "Custom {0}"\n'.encode("utf-16"))
    cache = translations.TranslationFileCache(
        path_or_file_system=str(tmp_path),
        sequel=2,
        share_includes=True,
        merge_with_custom_file=custom,
    )
    child = cache["child.csd"]
    assert child.get_translation(["life", "mana"], [1, 2]).lines == ["Life 1", "Custom 2"]
    assert cast("object", vars(child)["_included"]) is cache["base.csd"]
    assert set(cast("set[str]", vars(child)["_hash"])) == {"mana"}
    assert [t.ids for t in child.translations] == [["life"], ["mana"]]
    assert custom.translations[0].tf_index == 0
    if native is not None:
        assert native(
            "csd.custom",
            str(source / "child.csd"),
            'description\n 1 mana\n 1\n # "Custom {0}"\n',
            ["life", "mana"],
            [1, 2],
        ) == [["Life 1", "Custom 2"], [["life"], ["mana"]], ["mana"], 0]


@pytest.mark.ported("translations.goose")
def test_per_second_rounds_damage_at_half_tenths() -> None:
    source = 'description\n 1 damage\n 1\n # "{0}" per_minute_to_per_second 1\n'
    file = translations.TranslationFile()
    file.read(source.encode("utf-16"))
    assert file.get_translation(["damage"], [117]).lines == ["2"]
    assert file.get_translation(["damage"], [12087]).lines == ["201.5"]


@pytest.mark.ported("translations.goose")
def test_millisecond_precision_uses_decimal_ties_and_preserves_fixed_zeroes() -> None:
    source = (
        'description\n 1 delay\n 1\n # "{0}" milliseconds_to_seconds_1dp 1\n'
        'description\n 1 interval\n 1\n # "{0}" milliseconds_to_seconds_2dp_if_required 1\n'
    )
    file = translations.TranslationFile()
    file.read(source.encode("utf-16"))
    assert file.get_translation(["delay", "interval"], [150, 725]).lines == ["0.2", "0.73"]
    assert file.get_translation(["delay", "interval"], [1000, 10000]).lines == ["1.0", "10"]


@pytest.mark.shared_native
def test_deferred_preview_matches_eager_translation_order_and_overrides(
    native: Native | None, tmp_path: Path
) -> None:
    source = tmp_path / "Data" / "StatDescriptions"
    source.mkdir(parents=True)
    base = (
        'description\n 1 life\n 1\n # "Life {0}"\n'
        'description\n 1 mana\n 1\n # "Mana {0}"\n'
        'description\n 1 unused\n 1\n # "Unused {0}"\n'
    )
    assert (source / "base.csd").write_text(base, encoding="utf-16") is not None
    _write_csd(
        source / "child.csd",
        'include "Data/StatDescriptions/base.csd"\n',
        'description\n 1 life\n 1\n # "Health {0}"\n',
        'description\n 1 repeat\n 1\n # "Discarded {0}"\n',
        'description\n 1 repeat\n 1\n # "Final {0}"\n',
        'description\n 2 low high\n 1\n # # "Range {0} to {1}"\n',
        'description\n 1 mana\n 1\n # gem_quality "Extra {0}"\n',
        'description\n 1 gone\n 1\n # "Gone {0}"\nno_description gone\n',
    )

    def load(*, defer: bool) -> translations.TranslationFile:
        cache = translations.TranslationFileCache(
            path_or_file_system=str(tmp_path),
            sequel=2,
            language="English",
            share_includes=True,
            read_options={"defer_descriptions": defer},
        )
        return cache["child.csd"]

    eager, lazy = load(defer=False), load(defer=True)
    for tags in (["mana"], ["low", "high"], ["life", "mana"], ["life"]):
        values: list[translations.StatInput] = list(range(1, len(tags) + 1))
        a, b = (tf.get_translation(tags, values) for tf in (eager, lazy))
        assert (a.lines, a.tf_indices) == (b.lines, b.tf_indices)
    for dictionary in (eager, lazy):
        assert dictionary.get_translation(["repeat"], [3]).lines == ["Final 3"]
    assert not lazy.describes("gone")
    assert lazy.suppresses("gone")
    assert not lazy.suppresses("missing")
    included = cast("translations.TranslationFile | None", vars(lazy)["_included"])
    assert included is not None
    assert "unused" in cast("set[str]", vars(included)["_pending"])
    assert lazy == eager
    assert [t.tf_index for t in lazy.translations] == [t.tf_index for t in eager.translations]
    if native is not None:
        for keys in (["mana"], ["low", "high"], ["life", "mana"], ["life"], ["repeat"]):
            nums = list(range(1, len(keys) + 1))
            result = eager.get_translation(keys, nums)
            assert native("csd.describe", str(source / "child.csd"), keys, nums, True) == [
                result.lines,
                result.tf_indices,
                ["gone"],
                [t.ids for t in eager.translations],
            ]


@pytest.mark.shared_native
def test_description_can_replace_suppression_and_reread_resets_it(native: Native | None) -> None:
    tf = translations.TranslationFile()
    tf.read(
        'no_description old\nno_description back\ndescription\n 1 back\n 1\n # "Back"\n'.encode(
            "utf-16"
        )
    )
    assert tf.suppresses("old")
    assert not tf.suppresses("back")
    tf.read("no_description other\n".encode("utf-16"))
    assert not tf.suppresses("old")
    assert tf.suppresses("other")
    if native is not None:
        assert native(
            "csd.reset",
            'no_description old\nno_description back\ndescription\n 1 back\n 1\n # "Back"\n',
            "no_description other\n",
        ) == [["old"], ["other"]]


@pytest.mark.parametrize("defer", [False, True])
@pytest.mark.ported("translations.goose")
def test_client_crlf_suppresses_inherited_stat_with_punctuation(
    tmp_path: Path,
    *,
    defer: bool,
) -> None:
    root = tmp_path / "Data" / "StatDescriptions"
    root.mkdir(parents=True)
    assert (root / "base.csd").write_bytes(
        'description\r\n 1 action_speed_-%\r\n 1\r\n # "Speed {0}"\r\n'.encode("utf-16")
    ) is not None
    assert (root / "child.csd").write_bytes(
        (
            'include "Data/StatDescriptions/base.csd"\r\n'
            "no_description action_speed_-%\r\n"
            "no_description map_summon_exploding_buff_storms\r\n"
            'description\r\n 1 life\r\n 1\r\n # "Life {0}"\r\n'
        ).encode("utf-16")
    ) is not None
    cache = translations.TranslationFileCache(
        path_or_file_system=str(tmp_path),
        sequel=2,
        share_includes=True,
        read_options={"defer_descriptions": defer},
    )
    child = cache["child.csd"]
    assert child.suppresses("action_speed_-%")
    assert child.suppresses("map_summon_exploding_buff_storms")
    assert child.get_translation(["action_speed_-%", "life"], [1, 2]).lines == ["Life 2"]
    assert cache["base.csd"].get_translation(["action_speed_-%"], [1]).lines == ["Speed 1"]


@pytest.mark.shared_native
def test_no_matching_branch_keeps_input_and_does_not_shift_markers(native: Native | None) -> None:
    tf = translations.TranslationFile()
    source = (
        'description\n 1 first\n 1\n 1 "Only one"\n'
        'description\n 1 second\n 1\n # "Other {0}" custom_hidden\n'
    )
    tf.read(source.encode("utf-16"))
    result = tf.get_translation(["first", "second", "unknown"], [2, 4, 9])
    skipped, shown = result.matches
    assert skipped.inputs == [2]
    assert skipped.output is None
    assert shown.output
    assert shown.output.markers == {"custom_hidden"}
    assert result.lines == ["Other 4"]
    assert result.missing == [("unknown", 9)]
    if native is not None:
        assert native("csd.matches", source, ["first", "second", "unknown"], [2, 4, 9]) == [
            [[2], [], None, [], {}],
            [[4], [], "Other 4", ["custom_hidden"], {}],
        ]
        assert native("csd.missing", source, ["first", "second", "unknown"], [2, 4, 9]) == [
            ["unknown", 9]
        ]


@pytest.mark.ported("translations.goose")
def test_negated_bounds_and_implicit_slots_keep_client_order() -> None:
    source = """description
    2 a b
    3
    !1|3 # "outside {0:+d} {}"
    1|3 !#|0 "inside {1} {0} {}"
    # # "fallback"
    """
    file = translations.TranslationFile(source.encode("utf-16"))
    assert file.get_translation(["a", "b"], [4, 5]).lines == ["outside +4 5"]
    assert file.get_translation(["a", "b"], [3, 5]).lines == ["inside 5 3 5"]
    assert file.get_translation(["a", "b"], [1, -1]).lines == ["fallback"]


@pytest.mark.ported("translations.goose")
def test_negated_wildcard_never_matches() -> None:
    file = translations.TranslationFile(
        _csd_bytes('description\n 1 damage\n 2\n !# "never"\n # "fallback"\n')
    )
    assert file.get_translation(["damage"], [5]).lines == ["fallback"]


@pytest.mark.shared_native
def test_one_based_quantifier_never_wraps_missing_ids_to_the_last_row(
    native: Native | None,
) -> None:
    root = Path(__file__).resolve().parents[3] / "fixtures" / "minimal_data"
    reader = RelationalReader(path_or_file_system=str(root), relation_columns={})
    with translations.use_translation_quantifiers({}):
        lookup = translations.TQRelationalData(
            "class_name", reader, "ItemClasses.dat64", index_start=1, placeholder="unknown"
        )
        assert lookup.handle(6) == "Rings"
        assert lookup.handle(0) == "unknown"
        assert lookup.handle(lookup.table.table_rows + 1) == "unknown"
        required = translations.TQRelationalData("required", reader, "ItemClasses.dat64")
        with pytest.raises(ValueError, match=r"no ItemClasses\.dat64 entry for -1"):
            assert required.handle(-1) is not None
    if native is not None:
        assert native(
            "csd.relation",
            str(root),
            "ItemClasses.dat64",
            1,
            [6, 0, lookup.table.table_rows + 1],
            "unknown",
        ) == ["Rings", "unknown", "unknown"]
        assert "no ItemClasses.dat64 entry for -1" in native.reject(
            "csd.relation", str(root), "ItemClasses.dat64", 0, [-1], None
        )


@pytest.mark.shared_native
def test_keystone_uses_original_tree_and_revision_not_just_stat_value(
    native: Native | None,
) -> None:
    class Reader(UserDict[str, object]):
        specification: Specification = Specification(1)

    rows = [
        {
            "Version": SimpleNamespace(rowid=tree),
            "StatValue": 2,
            "InternalVersion": revision,
            "Conqueror": name,
        }
        for tree, revision, name in [(1, 0, "Zerphi"), (1, 1, "Mazcotl"), (2, 0, "Rakiata")]
    ]
    reader = Reader({"AlternateTreeVersionKeystones.dat64": rows})
    file = translations.TranslationFile()
    file.read(
        (
            'description\n 4 tree seed key revision\n 1\n # # # # "{0}: {2}" '
            "double 1 alternate_tree_version_keystone 3 1 4\n"
        ).encode("utf-16")
    )

    def render(tree: int, key: translations.StatInput, revision: int) -> list[str]:
        return file.get_translation(
            ["tree", "seed", "key", "revision"], [tree, 5, key, revision]
        ).lines

    with translations.use_translation_quantifiers({}):
        translation_quantifiers.install_data_dependant_quantifiers(
            cast("RelationalReader", cast("object", reader))
        )
        assert render(1, 2, 0) == ["2: Zerphi"]
        assert render(1, 2, 1) == ["2: Mazcotl"]
        assert render(2, 2, 0) == ["4: Rakiata"]
        assert render(1, translations.StatRange(1, 3), 0) == ["2: &lt;random Historical Figure&gt;"]
        assert render(1, 2, 9) == ["2: &lt;random Historical Figure&gt;"]
        rows.append(rows[0])
        with pytest.raises(ValueError, match="ambiguous"):
            assert render(1, 2, 0) is not None
    if native is not None:
        source = 'description\n 4 tree seed key revision\n 1\n # # # # "{0}: {2}" double 1 alternate_tree_version_keystone 3 1 4\n'.encode(
            "utf-16"
        ).decode("utf-16")
        data = [
            {**entry, "Version": entry["Version"].rowid}
            for entry in rows
            if isinstance(entry["Version"], SimpleNamespace)
        ]
        key_name = "AlternateTreeVersionKeystones.dat64"
        tags = ["tree", "seed", "key", "revision"]
        for tree, key, rev, wanted in (
            (1, 2, 0, "2: Zerphi"),
            (1, 2, 1, "2: Mazcotl"),
            (2, 2, 0, "4: Rakiata"),
            (1, translations.StatRange(1, 3), 0, "2: &lt;random Historical Figure&gt;"),
            (1, 2, 9, "2: &lt;random Historical Figure&gt;"),
        ):
            assert native(
                "csd.lookup", source, {key_name: data[:-1]}, tags, [tree, 5, key, rev]
            ) == [wanted]
        assert "ambiguous" in native.reject(
            "csd.lookup", source, {key_name: data}, tags, [1, 5, 2, 0]
        )


@pytest.mark.ported("translations.goose")
def test_per_minute_precision_variants_use_decimal_ties() -> None:
    source = 'description\n 1 damage\n 1\n # "{0}" per_minute_to_per_second_1dp 1\n'
    file = translations.TranslationFile()
    file.read(source.encode("utf-16"))
    assert file.get_translation(["damage"], [9]).lines == ["0.2"]
    assert file.get_translation(["damage"], [15]).lines == ["0.3"]


@pytest.mark.shared_native
def test_custom_client_string_formats_scalar_quantifier_values(native: Native | None) -> None:
    def client_text(name: str) -> str:
        return "{0}" if name == "plain" else "Signed {0:+d}"

    overrides: dict[str, translations.TranslationQuantifier] = {}
    with translations.use_translation_quantifiers(overrides):
        assert (
            translations.TranslationQuantifier(
                "custom_client_string",
                type=translations.TranslationQuantifier.QuantifierTypes.STRING,
                handler=client_text,
            )
            is not None
        )
        file = translations.TranslationFile()
        file.read(
            (
                'description\n 1 damage\n 1\n # "{0}" custom_client_string plain '
                "per_minute_to_per_second_1dp 1\n"
                'description\n 1 heal\n 1\n # "{0:+d}" custom_client_string signed '
                "per_minute_to_per_second_1dp 1\n"
            ).encode("utf-16")
        )
        assert file.get_translation(["damage"], [9]).lines == ["0.2"]
        assert file.get_translation(["heal"], [9]).lines == ["Signed +0.2"]
    if native is not None:
        source = 'description\n 1 damage\n 1\n # "{0}" custom_client_string plain per_minute_to_per_second_1dp 1\ndescription\n 1 heal\n 1\n # "{0:+d}" custom_client_string signed per_minute_to_per_second_1dp 1\n'.encode(
            "utf-16"
        ).decode("utf-16")
        table = {"ClientStrings.dat64": {key: client_text(key) for key in ("plain", "signed")}}
        for tag, text in (("damage", "0.2"), ("heal", "Signed +0.2")):
            assert native("csd.lookup", source, table, [tag], [9]) == [text]


@pytest.mark.parametrize("position", [0, 2])
@pytest.mark.shared_native
def test_single_quantifier_rejects_out_of_range_stat_positions(
    native: Native | None, position: int
) -> None:
    file = translations.TranslationFile()
    file.read(f'description\n 1 damage\n 1\n # "{{0}}" negate {position}\n'.encode("utf-16"))
    with pytest.raises(ValueError, match=rf"Invalid stat positions for negate: \[{position}\]"):
        assert file.get_translation(["damage"], [5]) is not None
    if native is not None:
        source = f'description\n 1 damage\n 1\n # "{{0}}" negate {position}\n'.encode(
            "utf-16"
        ).decode("utf-16")
        assert f"Invalid stat positions for negate: [{position}]" in native.reject(
            "csd.inline", source, ["damage"], [5]
        )


@pytest.mark.shared_native
def test_reforge_placeholder_is_escaped(native: Native | None) -> None:
    class Reader(UserDict[str, object]):
        specification: Specification = Specification(2)

    reader = Reader()
    reader.specification.poe2_patch = (1, 0, 0, 1)
    reader["ConquerorsCurrencyTypes.dat64"] = SimpleNamespace(table_rows=0)
    with translations.use_translation_quantifiers({}):
        translation_quantifiers.install_data_dependant_quantifiers(
            cast("RelationalReader", cast("object", reader))
        )
        file = translations.TranslationFile()
        file.read(
            _csd_bytes(
                'description\n 1 reforge\n 1\n # "Using {0}" ',
                "conquerors_reforge_currency_hash_index 1\n",
            )
        )
        assert file.get_translation(["reforge"], [1]).lines == ["Using &lt;Reforge Currency&gt;"]
    if native is not None:
        source = _csd_bytes(
            'description\n 1 reforge\n 1\n # "Using {0}" ',
            "conquerors_reforge_currency_hash_index 1\n",
        ).decode("utf-16")
        assert native(
            "csd.lookup", source, {"ConquerorsCurrencyTypes.dat64": []}, ["reforge"], [1]
        ) == ["Using &lt;Reforge Currency&gt;"]


@pytest.mark.parametrize("defer", [False, True])
@pytest.mark.parametrize("share_includes", [False, True])
@pytest.mark.shared_native
def test_no_description_before_include_suppresses_included_stat(
    native: Native | None,
    tmp_path: Path,
    *,
    share_includes: bool,
    defer: bool,
) -> None:
    source = tmp_path / "Data" / "StatDescriptions"
    source.mkdir(parents=True)
    _write_csd(
        source / "base.csd",
        'description\n 1 hidden\n 1\n # "Hidden {0}"\n',
        'description\n 1 visible\n 1\n # "Visible {0}"\n',
    )
    assert (source / "child.csd").write_text(
        'no_description hidden\ninclude "Data/StatDescriptions/base.csd"\n', encoding="utf-16"
    ) is not None
    cache = translations.TranslationFileCache(
        path_or_file_system=str(tmp_path),
        sequel=2,
        share_includes=share_includes,
        read_options={"defer_descriptions": defer},
    )
    tf = cache["child.csd"]
    assert tf.suppresses("hidden")
    assert not tf.describes("hidden")
    assert tf.get_translation(["hidden", "visible"], [1, 2]).lines == ["Visible 2"]
    assert [entry.ids for entry in tf.translations] == [["visible"]]
    if native is not None:
        assert native(
            "csd.describe",
            str(source / "child.csd"),
            ["hidden", "visible"],
            [1, 2],
            share_includes,
            defer,
        ) == [["Visible 2"], [1], ["hidden"], [["visible"]]]


@pytest.mark.parametrize("share_includes", [False, True])
@pytest.mark.shared_native
def test_cyclic_translation_include_is_rejected_without_caching(
    native: Native | None, tmp_path: Path, *, share_includes: bool
) -> None:
    source = tmp_path / "Data" / "StatDescriptions"
    source.mkdir(parents=True)
    _write_csd(source / "a.csd", 'include "Data/StatDescriptions/b.csd"\n')
    _write_csd(source / "b.csd", 'include "Data/StatDescriptions/a.csd"\n')
    cache = translations.TranslationFileCache(
        path_or_file_system=str(tmp_path), sequel=2, share_includes=share_includes
    )
    with pytest.raises(ParserError, match="Cyclic file reference") as exc:
        cache["a.csd"]
    assert "Data/StatDescriptions/a.csd" in str(exc.value)
    assert "Data/StatDescriptions/b.csd" in str(exc.value)
    assert not cache.open_files
    if native is not None:
        for _ in range(2):
            reason = native.reject(
                "csd.lines", str(source / "a.csd"), [], [], False, share_includes
            )
            assert "Cyclic file reference" in reason
            assert "Data/StatDescriptions/a.csd" in reason
            assert "Data/StatDescriptions/b.csd" in reason


@pytest.mark.shared_native
def test_number_formatting_is_locale_independent(native: Native | None) -> None:
    handlers = translations.TranslationQuantifierHandler.handlers
    assert handlers["divide_by_three"].format(1234567) == "1234567"
    assert handlers["divide_by_three"].format(10 / 3) == "3.33333"
    assert handlers["divide_by_two_0dp"].format(2.6) == "2"
    if native is not None:
        assert native(
            "csd.numbers",
            [["divide_by_three", 1234567], ["divide_by_three", 10 / 3], ["divide_by_two_0dp", 2.6]],
        ) == ["1234567", "3.33333", "2"]


@pytest.mark.ported("translations.goose")
def test_negative_modifier_roll_orders_display_magnitudes_not_progression() -> None:
    tf = translations.TranslationFile(
        'description\n 1 penalty\n 1\n # "{0}% reduced" negate 1\n'.encode("utf-16")
    )
    inputs = {"penalty": translations.StatRange(-15, -10)}
    result = tf.get_translation(["penalty"], inputs, standalone=True)
    assert result.lines == ["(10-15)% reduced"]
    assert result.matches[0].inputs == [(-15, -10)]
    assert tf.get_translation(["penalty"], inputs).lines == ["(10-15)% reduced"]
    progression = {"penalty": translations.StatProgression(-15, -10)}
    assert tf.get_translation(["penalty"], progression).lines == ["(15-10)% reduced"]

    multi = translations.TranslationFile(
        'description\n 2 a b\n 1\n # # "{0}% and {1}% reduced" negate 1 negate 2\n'.encode("utf-16")
    )
    ranges = {
        "a": translations.StatRange(-15, -10),
        "b": translations.StatRange(-20, -5),
    }
    assert multi.get_translation(["a", "b"], ranges).lines == ["(15-10)% and (20-5)% reduced"]
