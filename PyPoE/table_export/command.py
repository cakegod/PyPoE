"""Resolve DAT export requests before passing them to a format writer."""

from argparse import ArgumentParser, Namespace
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from tqdm import tqdm

from PyPoE.cli.console import Msg, console
from PyPoE.cli.export_config import config
from PyPoE.cli.export_paths import get_content_path
from PyPoE.game import constants, schemas
from PyPoE.game.formats.dat import DatFile, DatReader
from PyPoE.game.formats.table_paths import find_table, table_is_64bit, table_key
from PyPoE.game.schemas.fields import Specification
from PyPoE.game.storage.filesystem import FileSystem

__all__ = ["DatExportError"]


class DatExportError(Exception):
    """A requested .dat table cannot be exported."""


@dataclass(frozen=True, slots=True)
class TableRequest:
    key: str
    requested: str


@dataclass(frozen=True, slots=True)
class ExportPlan:
    specification: Specification
    tables: tuple[TableRequest, ...]
    language: str
    require_all_tables: bool

    @classmethod
    def select(
        cls, specification: Specification, names: Sequence[str] | None, language: str
    ) -> "ExportPlan":
        if names is None:
            tables = tuple(TableRequest(name, name) for name in specification)
        else:
            selections: dict[str, TableRequest] = {}
            unknown: list[str] = []
            for name in names:
                key = table_key(name)
                if key not in specification:
                    unknown.append(name)
                elif key not in selections or "/" in name:
                    selections[key] = TableRequest(key, name)
            if unknown:
                raise DatExportError(
                    f"Table(s) not in the specification: {', '.join(sorted(unknown))}"
                )
            tables = tuple(selections[key] for key in sorted(selections))
        if not tables:
            raise DatExportError("No tables selected.")
        return cls(specification, tables, language, require_all_tables=names is not None)


@dataclass(frozen=True, slots=True)
class LoadedTable:
    request: TableRequest
    reader: DatReader


class DatExportHandler:
    def add_default_arguments(self, parser: ArgumentParser) -> None:
        parser.set_defaults(func=self.handle)
        parser.add_argument("--files", "--file", help=".dat files to export", nargs="*")
        parser.add_argument("-lang", "--language", help="Language subdirectory to use")

    def handle(self, args: Namespace) -> int:
        raise NotImplementedError

    def _plan(self, args: Namespace) -> ExportPlan:
        version: object = config.get_option("version")
        language: object = args.language or config.get_option("language")
        names: object = args.files
        if not isinstance(version, constants.VERSION) or not isinstance(language, str):
            raise DatExportError("Invalid game version or language")
        if names is not None and (
            not isinstance(names, list) or not all(isinstance(n, str) for n in names)
        ):
            raise DatExportError("Expected a list of DAT table names")
        console(f"Loading specification for {version}")
        return ExportPlan.select(schemas.load(version=version), names, language)

    def _iter_dat_files(self, plan: ExportPlan) -> Iterator[LoadedTable]:
        console("Loading file system...")
        sequel = plan.specification.sequel
        file_system = FileSystem(root_path=get_content_path(sequel))
        console("Reading .dat files")
        found = False
        for table in tqdm(plan.tables):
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
                console(
                    f'Skipping table "{table.key}": not in {file_system.root_path}', msg=Msg.warning
                )
                continue
            reader = DatFile(table.key, plan.specification).read(
                data, use_dat_value=False, x64=table_is_64bit(file_path)
            )
            found = True
            yield LoadedTable(table, reader)
        if not found:
            names = ", ".join(table.key for table in plan.tables)
            raise DatExportError(f"No tables found under {file_system.root_path} for: {names}")
