"""Select tables and stream client records independently of the output format."""

import struct
from dataclasses import dataclass
from itertools import batched
from pathlib import Path
from typing import TYPE_CHECKING

from pypoe.game import schemas
from pypoe.game.formats.table_paths import find_table, table_is_64bit, table_key
from pypoe.game.source.builds import DEFAULT_BUILD, PatchVersion
from pypoe.support import diagnostics
from pypoe.support.diagnostics import Msg, console
from pypoe.support.names import suggestion
from pypoe.support.settings import LANGUAGES, validate

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from pypoe.game.formats.dat import DatCell, Table
    from pypoe.game.formats.identity import Language
    from pypoe.game.schemas.fields import Specification
    from pypoe.game.storage.filesystem import FileSystem

_POE2_GAME = 2


def search_schema(game: int, patch: PatchVersion | str | None) -> Specification:
    """Bundled names never need a local game installation.

    Returns:
        The computed value.
    """
    if game == _POE2_GAME:
        return schemas.load_for_poe2_patch(patch or DEFAULT_BUILD)
    return schemas.load()


def _loose_language(root: Path, game: int, name: str) -> bool:
    """Preserve exact local folder names, including custom translations.

    Returns:
        The computed value.
    """
    if name == ".." or Path(name).name != name:
        return False
    data = root / "Data"
    return (data / name).is_dir() or (game == _POE2_GAME and (data / "Balance" / name).is_dir())


def table_language(root: Path, game: int, name: str) -> str:
    """Resolve the same language for direct exports and explicit terminal previews.

    Returns:
        The computed value.
    """
    if name in LANGUAGES or _loose_language(root, game, name):
        return name
    return validate("language", name)


class DatExportError(ValueError):
    """A requested .dat table cannot be exported."""


@dataclass(frozen=True, slots=True)
class TableRequest:
    key: str
    requested: str


@dataclass(frozen=True, slots=True)
class ExportPlan:
    specification: Specification
    tables: tuple[TableRequest, ...]
    language: Language
    require_all_tables: bool

    @classmethod
    def select(
        cls, specification: Specification, names: Sequence[str] | None, language: Language
    ) -> ExportPlan:
        if names is None:
            tables = tuple(TableRequest(name, name) for name in specification)
        else:
            selections: dict[str, TableRequest] = {}
            unknown: list[str] = []
            canonical = {key.casefold(): key for key in specification}
            for raw in names:
                name = raw.replace("\\", "/")
                key = canonical.get(table_key(name).casefold())
                if key is None:
                    unknown.append(name)
                elif "/" in name:
                    # Both formats identify output by schema key, not client path.
                    previous = selections.get(key)
                    if previous and "/" in previous.requested and previous.requested != name:
                        msg = (
                            f"Conflicting paths for {key}: {previous.requested!r} and {name!r}. "
                            "Export them separately to different files or directories."
                        )
                        raise DatExportError(msg)
                    selections[key] = TableRequest(key, name)
                elif key not in selections:
                    requested = key.removesuffix(".dat") + Path(name).suffix
                    selections[key] = TableRequest(key, requested)
            if unknown:
                hint = suggestion(table_key(unknown[0]), specification)
                flag = " --game 1" if specification.sequel == 1 else ""
                msg = (
                    f"Table(s) not in the specification: {', '.join(unknown)}.{hint} "
                    f"Run 'pypoe table find{flag}' to see available names."
                )
                raise DatExportError(msg)
            tables = tuple(selections[key] for key in sorted(selections))
        if not tables:
            raise DatExportError("No tables selected.")
        return cls(specification, tables, language, require_all_tables=names is not None)


@dataclass(frozen=True, slots=True)
class LoadedTable:
    request: TableRequest
    reader: Table


def row_batches(reader: Table, size: int) -> Iterator[tuple[int, tuple[list[DatCell], ...]]]:
    try:
        for i, rows in enumerate(batched(reader.iter_values(), size, strict=False)):
            yield i * size, rows
    except struct.error as exc:
        raise DatExportError(f"Cannot decode {reader.file_name}: {exc}") from exc


def iter_dat_files(
    plan: ExportPlan,
    data_root: Path,
    *,
    file_system: FileSystem | None = None,
    defer_cells: bool = False,
) -> Iterator[LoadedTable]:
    from tqdm import tqdm

    from pypoe.game.formats.dat import DatFile
    from pypoe.game.storage.filesystem import FileSystem, MissingBundleError

    console(f"Reading DAT tables from {data_root}")
    sequel = plan.specification.sequel
    if file_system is None:
        file_system = FileSystem(root_path=str(data_root), sparse_lookup=plan.require_all_tables)
    found = False
    skipped = 0
    for table in tqdm(
        plan.tables, desc="Tables", unit="table", disable=bool(diagnostics.quiet) or None
    ):
        try:
            file_path, data = find_table(
                table.requested,
                file_system.get_file,
                sequel=sequel,
                language=plan.language,
                prefer_x64=True,
            )
        except FileNotFoundError as exc:
            _raise_missing_table(exc, plan, file_system)
            skipped += 1
            continue
        except MissingBundleError as exc:
            _raise_missing_bundle(exc, plan, file_system, data_root)
            skipped += 1
            continue
        try:
            reader = DatFile(table.key, plan.specification).read(
                data, use_dat_value=False, x64=table_is_64bit(file_path), defer_cells=defer_cells
            )
        except struct.error as exc:
            raise DatExportError(f"Cannot decode {file_path}: {exc}") from exc
        found = True
        yield LoadedTable(table, reader)
    if not found:
        raise DatExportError(
            f"No tables found in {file_system.root_path}. Check the selected game and data directory."
        )
    if skipped:
        console(
            f"Skipped {skipped} schema table(s) not present in the selected data.",
            msg=Msg.warning,
        )


def _raise_missing_table(exc: FileNotFoundError, plan: ExportPlan, file_system: FileSystem) -> None:
    if plan.require_all_tables:
        raise DatExportError(f"{exc} (root: {file_system.root_path})") from exc


def _raise_missing_bundle(
    exc: Exception, plan: ExportPlan, file_system: FileSystem, data_root: Path
) -> None:
    if plan.require_all_tables:
        raise exc
    hint = (
        "--all requires the bundles for every indexed table in the schema. "
        "For a partial cache, export the downloaded tables by name."
    )
    # A full cache check covers default tables, not localized data or a GGPK.
    if plan.language == "English" and file_system.ggpk is None:
        import shlex

        from pypoe.game.source.manifest import load_manifest
        from pypoe.game.storage.bundle import Index

        manifest = load_manifest(data_root / "manifest.json")
        if manifest and manifest.patch.value == data_root.name and Index.PATH in manifest.files:
            argv = ["pypoe", "build", "verify", "--patch", data_root.name]
            if plan.specification.sequel == 1:
                argv.extend(("--game", "1"))
            argv.extend(("--cache-dir", str(data_root.parent)))
            hint += f"\nCheck this cache offline:\n  {shlex.join(argv)}"
    raise DatExportError(f"{exc}. {hint}") from exc
