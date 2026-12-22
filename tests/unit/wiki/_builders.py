"""Feed the same resolved rows, indexes, and original translation bytes to both exporters."""

from collections.abc import Iterator, Mapping
from dataclasses import fields, is_dataclass
from enum import Enum
from functools import wraps
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

from pypoe.export.result import ExporterResult
from pypoe.game.formats.dat import DatRecord, Table
from pypoe.game.formats.translations import TranslationFile
from tests._native import _transport

if TYPE_CHECKING:
    from collections.abc import Callable

    import pytest

    from tests._native import Native


def _pages(result: ExporterResult) -> list[object]:
    return [
        [
            [
                page.game,
                page.topic,
                page.out_file,
                page.titles,
                page.text,
                page.identity,
                page.files,
                page.related,
            ]
            for page in result
        ],
        result.skipped,
        result.failures,
    ]


def _copy(value: object, sources: dict[int, list[bytes]]) -> object:
    def snapshot(v: object) -> object:
        return _copy(v, sources)

    if isinstance(value, TranslationFile):
        return {"csd": sources[id(value)]}
    if isinstance(value, ExporterResult):
        return _pages(value)
    if isinstance(value, DatRecord):
        return {
            "_rowid": value.rowid,
            **{k: snapshot(value[k]) for k in value.parent.table_columns if value[k] is not None},
        }
    if isinstance(value, Table):
        return snapshot(value.table_data)
    if isinstance(value, Mapping):
        pairs = cast("Mapping[object,object]", value)
        if any(not isinstance(key, (str, int)) for key in pairs):
            return {"_entries": [[snapshot(k), snapshot(v)] for k, v in pairs.items()]}
        data = {str(k): snapshot(v) for k, v in pairs.items()}
        if hasattr(value, "rowid"):
            data["_rowid"] = value.rowid
        return data
    if isinstance(value, SimpleNamespace):
        if callable(only := vars(value).get("only")):
            return snapshot(only())
        return snapshot({k: v for k, v in vars(value).items() if not callable(v)})
    if isinstance(value, (list, tuple)):
        return [snapshot(v) for v in cast("list[object]", value)]
    if isinstance(value, (set, frozenset)):
        return [snapshot(v) for v in sorted(cast("set[object]", value), key=str)]
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return {f.name: snapshot(getattr(value, f.name)) for f in fields(value)}
    if hasattr(value, "get_translation"):
        return {"csd": []}
    if isinstance(getattr(value, "index", None), dict):
        return {"index": snapshot(value.index)}
    return value


def _compare(
    driver: Native,
    original: Callable[..., object],
    name: str,
    calls: list[str],
    sources: dict[int, list[bytes]],
) -> Callable[..., object]:
    @wraps(original)
    def compare(builder: object, *args: object, **kwargs: object) -> object:
        def snapshot(v: object) -> object:
            return _transport(_copy(v, sources))

        # Iterators must stay single-use for the reference call.
        values = tuple(
            list(cast("Iterator[object]", v)) if isinstance(v, Iterator) else v for v in args
        )
        inputs = snapshot([values, kwargs])
        state = vars(builder)
        config = snapshot(
            {key: state[key] for key in ("lang", "rr", "tc", "page_issues") if key in state}
        )
        game = 1 if any("poe1" in base.__module__ for base in type(builder).__mro__) else 2
        indexes: list[object] = []
        lookup = state.get("_index_for")

        def index(table: str, column: str) -> object:
            result = cast("Callable[...,object]", lookup)(table, column)
            if isinstance(result, SimpleNamespace) and callable(get := vars(result).get("get")):
                indexes.append([table, column, snapshot(get(None))])
            else:
                indexes.append([table, column, snapshot(result)])
            return result

        if lookup is not None:
            state["_index_for"] = index
        calls.append(name)
        try:
            expected = original(
                builder,
                *(
                    iter(v) if isinstance(arg, Iterator) else v
                    for arg, v in zip(args, values, strict=True)
                ),
                **kwargs,
            )
        except (ValueError, TypeError, KeyError, IndexError) as error:
            assert driver.reject("builder." + name, game, config, inputs, indexes) == str(error)
            raise
        finally:
            if lookup is not None:
                state["_index_for"] = lookup
        actual = driver("builder." + name, game, config, inputs, indexes)
        changed = snapshot([values, kwargs])
        assert actual == [
            snapshot(expected),
            changed if inputs != changed else None,
            snapshot(state.get("page_issues")),
        ]
        return expected

    return compare


def compare_builders(
    driver: Native, patch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> Iterator[None]:
    sources: dict[int, list[bytes]] = {}
    read = TranslationFile.read

    def capture(file: TranslationFile, data: bytes, *args: object, **kwargs: object) -> object:
        sources.setdefault(id(file), []).append(data)
        return cast("Callable[...,object]", read)(file, data, *args, **kwargs)

    patch.setattr(TranslationFile, "read", capture)
    calls: list[str] = []
    mark = request.node.get_closest_marker("shared_native")
    assert mark
    assert mark.args
    for target in mark.args:
        assert isinstance(target, str)
        owner = request.module
        *parents, method = target.split(".")
        for parent in parents:
            owner = getattr(owner, parent)
        name = parents[-1].removeprefix("_Test") + "." + method
        original = cast("Callable[...,object]", getattr(owner, method))
        patch.setattr(owner, method, _compare(driver, original, name, calls, sources))
    yield
    assert calls, "No exporter invocation"
