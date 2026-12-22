"""Public keyword-option validation contracts."""

from pathlib import Path
from typing import TYPE_CHECKING, TypedDict, cast

import pytest

from pypoe.cli.arguments import CommandParser
from pypoe.export.batch import Batch
from pypoe.game.formats.translations import TQNumberFormat, TranslationFile
from pypoe.game.schemas.fields import VirtualField
from pypoe.game.simulation.poe1_formulas import gem_stat_requirement
from pypoe.support import options
from pypoe.support.progress import report_progress
from pypoe.wiki.artwork import stage_assets
from pypoe.wiki.contract import bulk_export, release_preview
from pypoe.wiki.inventory import build_inventory
from pypoe.wiki.items import equipment
from pypoe.wiki.lua_modules import LuaModules
from pypoe.wiki.parser_base import WikiParser
from pypoe.wiki.poe2.skill_properties import effect_properties
from pypoe.wiki.release.compare import compare_wiki
from pypoe.wiki.release.log import ReleaseLog
from pypoe.wiki.release.writer import ReleaseWriter
from pypoe.wiki.skill_progression import skill_progression
lazy from tests._native import Native

if TYPE_CHECKING:
    from collections.abc import Callable


def _type_error(fn: object, *args: object, **kwargs: object) -> str:
    callable_fn = cast("Callable[..., object]", fn)
    with pytest.raises(TypeError) as caught:
        _ = callable_fn(*args, **kwargs)
    return str(caught.value)


def _ignore_missing(_name: str) -> None:
    return None


@pytest.mark.obsolete(
    "Goose statically checks function signatures and has no Python **kwargs binding."
)
def test_valid_keywords_skip_annotation_inspection(monkeypatch: pytest.MonkeyPatch) -> None:
    class Required(TypedDict):
        name: str

    class Schema(Required, total=False):
        count: int

    def unexpected(*_args: object, **_kwargs: object) -> None:
        pytest.fail("A valid call only needs the schema's keyword sets")

    monkeypatch.setattr(options, "get_annotations", unexpected)
    options.validate_options("build", {"name": "a"}, Schema)
    options.validate_options("build", {"count": 1, "name": "a"}, Schema)
    with pytest.raises(TypeError, match="unexpected keyword argument 'first'"):
        options.validate_options("build", {"first": 1, "second": 2}, Schema)


@pytest.mark.obsolete(
    "Python argument binding errors for duplicate keyword and positional arguments. The native API has statically typed parameters"
)
def test_translation_call_binds_arguments_once() -> None:
    tf = TranslationFile()
    tf.read('description\n 1 damage\n 1\n # "Damage {0}"\n'.encode("utf-16"))
    assert tf.get_translation(["damage"], [5], "English", None, str, standalone=True).lines == [
        "Damage 0"
    ]
    assert "multiple values for argument 'lang'" in _type_error(
        tf.get_translation, [], [], "English", lang="German"
    )
    assert "unexpected keyword argument 'standlone'" in _type_error(
        tf.get_translation, [], [], standlone=True
    )


@pytest.mark.obsolete(
    "Goose statically checks function signatures and has no Python **kwargs binding."
)
def test_shared_validator_rejects_unknown_keywords() -> None:
    assert "unexpected keyword argument 'bogus'" in _type_error(
        report_progress, "phase", bogus=True
    )
    assert "unexpected keyword argument 'bogus'" in _type_error(TQNumberFormat, "x", bogus=True)
    assert "unexpected keyword argument 'bogus'" in _type_error(
        VirtualField, "x", ("a",), bogus=True
    )
    assert "unexpected keyword argument 'bogus'" in _type_error(
        effect_properties, None, None, None, None, bogus=True
    )


@pytest.mark.shared_native
def test_invalid_gem_type_raises_exact_value_error(native: Native | None) -> None:
    with pytest.raises(ValueError, match="Invalid gtype") as caught:
        _ = gem_stat_requirement(1, 5, 100)
    assert type(caught.value) is ValueError
    if native is not None:
        assert "Invalid gtype" in native.reject("gem.requirement", 1, 5, 100)


@pytest.mark.obsolete(
    "Goose statically checks function signatures and has no Python **kwargs binding."
)
def test_compare_wiki_validates_keywords() -> None:
    assert _type_error(compare_wiki, None, None, [], set[str]()) == (
        "compare_wiki() missing 1 required keyword-only argument: 'create'"
    )
    assert "unexpected keyword argument 'bogus'" in _type_error(
        compare_wiki, None, None, [], set[str](), create=True, bogus=True
    )


@pytest.mark.obsolete(
    "Goose statically checks function signatures and has no Python **kwargs binding."
)
def test_lua_module_rejects_unknown_keyword() -> None:
    lua = LuaModules(2, "'", multiline_lists=True)
    assert "unexpected keyword argument 'bogus'" in _type_error(
        lua.module, "x", "X", {"a": 1}, bogus=True
    )


@pytest.mark.obsolete(
    "Goose statically checks function signatures and has no Python **kwargs binding."
)
def test_parser_get_stats_rejects_typo() -> None:
    assert "unexpected keyword argument 'standlone'" in _type_error(
        WikiParser.get_stats, None, standlone=True
    )


@pytest.mark.obsolete(
    "Goose statically checks function signatures and has no Python **kwargs binding."
)
def test_release_log_requires_publish(tmp_path: Path) -> None:
    assert _type_error(ReleaseLog, tmp_path, "1.0.0") == (
        "ReleaseLog.__init__() missing 1 required keyword-only argument: 'publish'"
    )
    assert "unexpected keyword argument 'bogus'" in _type_error(
        ReleaseLog, tmp_path, "1.0.0", publish=False, bogus=True
    )


@pytest.mark.obsolete(
    "Goose statically checks function signatures and has no Python **kwargs binding."
)
def test_writer_and_parser_validate_unknown_keywords() -> None:
    assert "unexpected keyword argument 'bogus'" in _type_error(
        ReleaseWriter, None, None, None, bogus=True
    )
    assert "unexpected keyword argument 'bogus'" in _type_error(CommandParser, bogus=True)


@pytest.mark.obsolete(
    "Goose statically checks function signatures and has no Python **kwargs binding."
)
def test_skill_progression_requires_ordered_keywords() -> None:
    message = _type_error(skill_progression, None, None, None, "English")
    assert message == (
        "skill_progression() missing 5 required keyword-only arguments: "
        "'effect_fields', 'stat_fields', 'first', 'last', 'warn_missing_range'"
    )
    assert "unexpected keyword argument 'bogus'" in _type_error(
        skill_progression,
        None,
        None,
        None,
        "English",
        effect_fields=(),
        stat_fields=(),
        first=0,
        last=0,
        warn_missing_range=_ignore_missing,
        bogus=True,
    )


@pytest.mark.obsolete(
    "Goose statically checks function signatures and has no Python **kwargs binding."
)
def test_inventory_and_batch_validate_unknown_keywords() -> None:
    assert "unexpected keyword argument 'bogus'" in _type_error(
        build_inventory, None, set[str](), Path(), "d", bogus=True
    )
    assert "unexpected keyword argument 'bogus'" in _type_error(Batch([]).run, bogus=True)


@pytest.mark.obsolete(
    "Goose statically checks function signatures and has no Python **kwargs binding."
)
def test_items_and_assets_validate_keywords() -> None:
    assert "missing 7 required keyword-only arguments" in _type_error(equipment, None)
    assert "unexpected keyword argument 'bogus'" in _type_error(equipment, None, bogus=True)
    assert "unexpected keyword argument 'bogus'" in _type_error(
        stage_assets, None, None, None, None, None, bogus=True
    )


@pytest.mark.obsolete(
    "Goose statically checks function signatures and has no Python **kwargs binding."
)
def test_contract_wrappers_validate_keywords() -> None:
    assert _type_error(bulk_export, "item") == (
        "bulk_export() missing 5 required keyword-only arguments: "
        "'game', 'patch', 'data_dir', 'output_dir', 'language'"
    )
    assert "unexpected keyword argument 'bogus'" in _type_error(
        bulk_export,
        "item",
        game=2,
        patch=None,
        data_dir=None,
        output_dir=Path(),
        language="English",
        bogus=True,
    )
    assert "unexpected keyword argument 'bogus'" in _type_error(
        release_preview,
        "item",
        patch="1.0.0",
        data_dir=Path(),
        state_dir=Path(),
        bogus=True,
    )
