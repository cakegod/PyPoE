"""Cross-check catalog construction while preserving lazy row decoding in the reference."""

from typing import TYPE_CHECKING

from pypoe.wiki.poe2.catalog import Catalog, CatalogRelease
from tests._native import _transport

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping, Sequence

    import pytest

    from pypoe.game.schemas.fields import TableSpec
    from pypoe.wiki.poe2.catalog import Dataset
    from tests._native import Native


def check_catalogs(native: Native, patch: pytest.MonkeyPatch) -> Iterator[None]:
    add = Catalog.add_rows
    manifest = Catalog.manifest
    release = CatalogRelease.__init__
    record = Catalog.record
    calls: list[str] = []

    def config(source: Catalog) -> dict[str, object]:
        return {
            "build": source.build,
            "bytes": source.page_bytes,
            "expected": sorted(source.expected),
            "layout": source.layout_digest,
            "outcomes": dict(source.outcomes),
        }

    def rows(
        source: Catalog,
        name: str,
        spec: TableSpec,
        records: Iterable[Sequence[object]],
        *,
        expected: int | None = None,
    ) -> Dataset:
        calls.append(name)
        before = set(source.shards)
        cells: list[object] = []
        flushed: list[int] = []

        def inputs() -> Iterator[Sequence[object]]:
            for values in records:
                if len(cells) and len(cells) % 2048 == 0:
                    flushed.append(len(source.shards.keys() - before))
                cells.append(_transport(values))
                yield values

        params = [
            config(source),
            name,
            list(spec.fields),
            list(spec.columns_unique),
            cells,
            expected,
        ]
        try:
            result = add(source, name, spec, inputs(), expected=expected)
        except ValueError as exc:
            assert native.reject("catalog.add", *params) == str(exc)
            raise
        shards = {
            k: p.read_text(encoding="utf-8") for k, p in source.shards.items() if k not in before
        }
        assert native("catalog.add", *params) == _transport(
            [result, source.unindexed.get(name, {}), shards, flushed]
        )
        return result

    def outcome(source: Catalog, name: str, value: object) -> None:
        calls.append(name)
        params = [config(source), name, value, list(source.shards)]
        try:
            record(source, name, value)
        except (ValueError, TypeError) as exc:
            assert native.reject("catalog.record", *params) == str(exc)
            raise
        assert native("catalog.record", *params) == _transport(dict(source.outcomes))

    def text(source: Catalog, previous: Mapping[str, Dataset] | None = None) -> str:
        calls.append("manifest")
        result = manifest(source, previous)
        assert native("catalog.manifest", config(source), dict(previous or {})) == result
        return result

    def activate(
        target: CatalogRelease,
        draft: Catalog,
        previous: Mapping[str, Dataset],
        build: str,
        index_digest: str,
    ) -> None:
        calls.append("release")
        params = [
            config(draft),
            {k: str(v) for k, v in draft.shards.items()},
            dict(previous),
            build,
            index_digest,
        ]
        try:
            release(target, draft, previous, build, index_digest)
        except (OSError, ValueError) as exc:
            assert native.reject("catalog.release", *params) == str(exc)
            raise
        assert native("catalog.release", *params) == _transport(
            [target.text, dict(target.retained), sorted(target.shards)]
        )

    patch.setattr(Catalog, "add_rows", rows)
    patch.setattr(Catalog, "record", outcome)
    patch.setattr(Catalog, "manifest", text)
    patch.setattr(CatalogRelease, "__init__", activate)
    yield
    assert calls
