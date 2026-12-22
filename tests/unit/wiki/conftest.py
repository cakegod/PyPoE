"""Small schema-backed clients for the offline wiki builder tests."""

from collections import UserDict
lazy from collections.abc import Iterator, Mapping
lazy from pathlib import Path

import pytest

from pypoe.game.formats.dat import DatCell, DatRecord, Table
lazy from pypoe.game.schemas.fields import Specification
lazy from tests._exchange import Command
lazy from tests._native import Native


class _Tables(UserDict[str, Table]):
    specification: Specification

    def __init__(self, specification: Specification) -> None:
        super().__init__()
        self.specification = specification

    def add(self, name: str, *rows: Mapping[str, DatCell]) -> Table:
        """Supply resolved cells, leaving physical order, aliases and indexes to the real schema.

        Returns:
            The newly added table.
        """
        table = Table(name, specification=self.specification, x64=True, use_dat_value=False)
        for index, values in enumerate(rows):
            assert values.keys() <= table.specification.fields.keys(), name
            row = DatRecord(table, index)
            row.extend(values.get(column) for column in table.specification.fields)
            table.table_data.append(row)
        table.table_rows = len(rows)
        table.build_index()
        self[name] = table
        return table


@pytest.fixture
def dat_tables() -> type[_Tables]:
    return _Tables


@pytest.fixture
def wiki_backend(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    wiki: object,
    native: Native | None,
) -> Iterator[None]:
    from ._live import backend

    if native is None:
        yield
    else:
        yield from backend(
            native,
            monkeypatch,
            request.module,
            wiki,
            tmp_path,
            1 if "poe1" in request.path.parts else 2,
        )


@pytest.fixture
def client_commands(
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    native: Native | None,
    command_io: Command,
) -> Iterator[None]:
    """Send fake clients directly to the native builder without coercing invalid cells."""
    if native is None:
        yield
        return
    import sys

    from pypoe.export import context
    from pypoe.game.formats.identity import Language

    from ._projection import client

    calls: list[object] = []
    driver = native

    def prepare() -> None:
        current = context.DataContext(str(tmp_path), Language("English"))
        calls.append(current)
        command_io.options["client"] = client(current)

    def reject(name: str, args: list[object], kwargs: dict[str, object]) -> object:
        del args, kwargs
        raise AssertionError(f"Unexpected builder request: {name}")

    def main(args: list[str]) -> int:
        prepare()
        status, out, err = command_io.run(driver, args)
        _ = sys.stdout.write(out)
        _ = sys.stderr.write(err)
        return status

    command_io.prepare = prepare
    command_io.service = reject
    if hasattr(request.module, "main_cli"):
        monkeypatch.setattr(request.module, "main_cli", main)
    yield
    assert calls, "No client builder invocation"


@pytest.fixture
def compare_builders(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, native: Native | None
) -> Iterator[None]:
    if native is None:
        yield
    else:
        from ._builders import compare_builders as compare

        yield from compare(native, monkeypatch, request)


@pytest.fixture
def catalog_backend(native: Native | None, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    if native is None:
        yield
    else:
        from .poe2._catalog import check_catalogs

        yield from check_catalogs(native, monkeypatch)


@pytest.fixture
def art_backend(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, native: Native | None
) -> Iterator[None]:
    if native is None:
        yield
    else:
        from ._art import install

        yield from install(native, monkeypatch, request.module)


@pytest.fixture
def audit_cli(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, native: Native | None
) -> Iterator[None]:
    if native is None:
        yield
    else:
        from ._snapshot import install_cli

        yield from install_cli(native, monkeypatch, request.module)


@pytest.fixture
def snapshot_backend(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, native: Native | None
) -> Iterator[None]:
    if native is None:
        yield
    else:
        from ._snapshot import install

        yield from install(native, monkeypatch, request.module)


@pytest.fixture
def release_index(native: Native | None, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    if native is None:
        yield
    else:
        from .poe2._release import check_index

        yield from check_index(native, monkeypatch)


@pytest.fixture
def writer_backend(native: Native | None, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    if native is None:
        yield
    else:
        from .poe2._release import check_writer

        yield from check_writer(native, monkeypatch)
