"""Resolve DAT export requests before passing them to a format writer."""

from __future__ import annotations

from argparse import Namespace
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from PyPoE.cli import console as core
from PyPoE.cli.console import Msg, console
from PyPoE.cli.data_paths import DEFAULT_BUILD, resolve_data_root
from PyPoE.cli.settings import SETTINGS, config
from PyPoE.game import constants, schemas
from PyPoE.game.formats.identity import Language
from PyPoE.game.formats.table_paths import find_table, table_is_64bit, table_key
from PyPoE.game.schemas.fields import Specification
from PyPoE.support.names import matching_names, suggestion

if TYPE_CHECKING:
    from PyPoE.game.formats.dat import Table

__all__ = ["DatExportError"]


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
            for name in names:
                key = canonical.get(table_key(name).casefold())
                if key is None:
                    unknown.append(name)
                elif key not in selections or "/" in name:
                    requested = (
                        name if "/" in name else key.removesuffix(".dat") + Path(name).suffix
                    )
                    selections[key] = TableRequest(key, requested)
            if unknown:
                hint = suggestion(table_key(unknown[0]), specification)
                flag = " --game 1" if specification.sequel == 1 else ""
                raise DatExportError(
                    f"Table(s) not in the specification: {', '.join(unknown)}.{hint} "
                    f"Run 'pypoe data tables{flag}' to see available names."
                )
            tables = tuple(selections[key] for key in sorted(selections))
        if not tables:
            raise DatExportError("No tables selected.")
        return cls(specification, tables, language, require_all_tables=names is not None)


@dataclass(frozen=True, slots=True)
class LoadedTable:
    request: TableRequest
    reader: Table


def schema_version(game: int, override: str | None) -> constants.VERSION:
    if override:
        version = constants.VERSION[override.upper()]
        if (version == constants.VERSION.POE2) != (game == 2):
            raise DatExportError(f"Schema {override} does not match --game {game}")
        return version
    if game == 2:
        return constants.VERSION.POE2
    saved = constants.VERSION[config.get("version")]
    return (
        constants.VERSION[SETTINGS["version"].default] if saved == constants.VERSION.POE2 else saved
    )


def _search_schema(args: Namespace, version: constants.VERSION) -> Specification:
    if args.game == 2 and not args.schema:
        return schemas.load_for_poe2_patch(args.patch or DEFAULT_BUILD)
    return schemas.load(version=version)


def list_tables(args: Namespace) -> int:
    version = schema_version(args.game, args.schema)
    if args.patch and (args.game != 2 or args.schema):
        raise DatExportError("Use --patch with the automatic PoE 2 schema only.")
    specification = _search_schema(args, version)
    print("\n".join(matching_names(specification, args.query, "table")))
    return 0


class DatExportHandler:
    def handle(self, args: Namespace) -> int:
        raise NotImplementedError

    def _plan(self, args: Namespace) -> tuple[ExportPlan, Path]:
        version = schema_version(args.game, args.schema)
        language: object = args.language or config.get("language")
        names: object = args.files
        if not isinstance(language, str) or not language:
            raise DatExportError("Invalid language")
        if names is not None and (
            not isinstance(names, list) or not all(isinstance(n, str) for n in names)
        ):
            raise DatExportError("Expected a list of DAT table names")
        # Older configurations stored PoE 2 installations under ggpk_path.
        legacy_path: object = config.option.get("ggpk_path")
        try:
            root = resolve_data_root(
                poe2=args.game == 2,
                base_path=legacy_path if isinstance(legacy_path, str) else None,
                data_dir=args.data_dir,
                patch=args.patch,
                version=version,
            )
        except FileNotFoundError:
            # Give a spelling correction before asking for a potentially large download.
            if names:
                ExportPlan.select(_search_schema(args, version), names, Language(language))
            raise
        if args.game == 2 and not args.schema:
            from PyPoE.cli.fetch import poe2_build

            patch = poe2_build(root, args.patch)
            spec = schemas.load_for_poe2_patch(patch)
            layout = patch.value if patch else "base layout, use --patch BUILD to specify a version"
            console(f"DAT schema: PoE 2 {layout} ({language})")
        else:
            spec = schemas.load(version=version)
            console(f"DAT schema: {version.name} ({language})")
        return ExportPlan.select(spec, names, Language(language)), root

    def _iter_dat_files(self, plan: ExportPlan, data_root: Path) -> Iterator[LoadedTable]:
        from tqdm import tqdm

        from PyPoE.game.formats.dat import DatFile
        from PyPoE.game.storage.filesystem import FileSystem

        console(f"Reading DAT tables from {data_root}")
        sequel = plan.specification.sequel
        file_system = FileSystem(root_path=str(data_root), sparse_lookup=plan.require_all_tables)
        found = False
        skipped = 0
        for table in tqdm(plan.tables, desc="Tables", unit="table", disable=core.quiet or None):
            try:
                file_path, data = find_table(
                    table.requested,
                    file_system.get_file,
                    sequel=sequel,
                    language=plan.language,
                    prefer_x64=True,
                )
            except FileNotFoundError as exc:
                if plan.require_all_tables:
                    raise DatExportError(f"{exc} (root: {file_system.root_path})") from exc
                skipped += 1
                continue
            reader = DatFile(table.key, plan.specification).read(
                data, use_dat_value=False, x64=table_is_64bit(file_path)
            )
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
