"""Portable inputs for builder tests which use already-resolved game rows."""

from collections.abc import Mapping, Sequence
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

from pypoe.game.formats.dat import DatRecord
from tests._native import _transport

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator

    import pytest

    from pypoe.export.context import DataContext
    from pypoe.export.options import BuilderOptions
    from pypoe.export.result import ExporterResult
    from pypoe.wiki.poe2.items import ItemsParser
    from tests._native import Native


def cell(value: object) -> object:
    if isinstance(value, DatRecord):
        return {"_rowid": value.rowid, **{k: cell(value[k]) for k in value.parent.table_columns}}
    if isinstance(value, Mapping):
        record = {str(k): cell(v) for k, v in cast("Mapping[object,object]", value).items()}
        if hasattr(value, "rowid"):
            record["_rowid"] = value.rowid
        return record
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return [cell(v) for v in cast("Sequence[object]", value)]
    if isinstance(value, SimpleNamespace):
        return cell(vars(value))
    return value


def tables(reader: object) -> dict[str, object]:
    result: dict[str, object] = {}
    for path, rows in cast("Mapping[str,Iterable[object]]", reader).items():
        name = path.partition(".")[0]
        if name not in result:
            result[name] = [cell(row) for row in rows]
    return result


def client(context: DataContext) -> dict[str, object]:
    return {
        "game": int(context.game),
        "patch": context.patch.value if context.patch else None,
        "language": str(context.language),
        "root": context.base_path,
        "tables": tables(context.rr),
    }


def items(native: Native, patch: pytest.MonkeyPatch) -> Iterator[None]:
    from pypoe.wiki.poe2.items import ItemsParser

    original = ItemsParser.export
    calls: list[int] = []

    def compare(
        source: ItemsParser, options: BuilderOptions, rows: Sequence[object]
    ) -> ExporterResult:
        calls.append(len(rows))
        inputs = client(source.data_context)
        inputs["language"] = str(source.lang)
        if "english_reader" in vars(source):
            inputs["english"] = tables(vars(source)["english_reader"])
        args = _transport([inputs, options, cell(rows)])
        pages = cast("Callable[...,ExporterResult]", original)(source, options, rows)
        assert native("client.items", args) == _transport(
            [pages.data, pages.skipped, pages.failures]
        )
        return pages

    patch.setattr(ItemsParser, "export", compare)
    yield
    assert calls, "No item projection"
