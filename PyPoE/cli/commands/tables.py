"""Adapt table commands to a shared export plan and a format writer."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from shutil import copyfileobj
from tempfile import SpooledTemporaryFile, TemporaryDirectory
from typing import TYPE_CHECKING, Protocol

from PyPoE.cli.arguments import UsageError, json_needs_ascii
from PyPoE.cli.destinations import Destination
from PyPoE.game import schemas
from PyPoE.game.formats.identity import Language
from PyPoE.game.formats.table_paths import table_candidates
from PyPoE.game.source.discovery import resolve_data_root
from PyPoE.support.atomic import atomic_output
from PyPoE.support.diagnostics import console
from PyPoE.support.names import matching_names
from PyPoE.support.settings import config
from PyPoE.table_export.plan import (
    DatExportError,
    ExportPlan,
    iter_dat_files,
    search_schema,
    table_language,
)

if TYPE_CHECKING:
    from PyPoE.game.source.builds import PatchVersion


class TablesArgs(Protocol):
    """Typed values produced by argparse for table commands."""

    ascii: bool
    compact: bool
    data_dir: str | None
    files: list[str] | None
    game: int
    language: Language | None
    objects: bool
    patch: PatchVersion | None
    query: str
    record_length: bool
    target: Path | None
    virtual_fields: bool


_POE2 = 2


def list_tables(args: TablesArgs) -> int:
    if args.patch and args.game != _POE2:
        msg = "Table names vary by patch only for PoE 2."
        raise UsageError(msg)
    specification = search_schema(args.game, args.patch)
    print("\n".join(matching_names(specification, args.query, "table")))
    return 0


def _plan(args: TablesArgs) -> tuple[ExportPlan, Path]:
    language = config.get("language") if args.language is None else args.language
    names = args.files
    if not language:
        msg = "Invalid language"
        raise DatExportError(msg)
    # Older configurations stored PoE 2 installations under ggpk_path.
    legacy_value = None if args.data_dir else config.option.get("ggpk_path")
    legacy_path = legacy_value if isinstance(legacy_value, str) else None
    try:
        root = resolve_data_root(
            poe2=args.game == _POE2,
            base_path=legacy_path,
            data_dir=args.data_dir,
            patch=args.patch,
        )
    except FileNotFoundError:
        # Give a spelling correction before asking for a potentially large download.
        if names:
            plan = ExportPlan.select(
                search_schema(args.game, args.patch), names, Language(language)
            )
            del plan
        raise
    language = table_language(root, args.game, language)
    if args.game == _POE2:
        from PyPoE.game.source.manifest import poe2_build

        patch = poe2_build(root, args.patch)
        spec = schemas.load_for_poe2_patch(patch)
        layout = patch.value if patch else "base layout, use --patch BUILD to specify a version"
        console(f"DAT schema: PoE 2 {layout} ({language})")
    else:
        spec = schemas.load()
        console(f"DAT schema: PoE 1 ({language})")
    return ExportPlan.select(spec, names, Language(language)), root


def _check_shadow_destination(
    target: Path, plan: ExportPlan, root: Path, *, directory: bool
) -> None:
    from PyPoE.game.storage.bundle import Index

    # A fresh JSON file can still change what the next lookup reads: for
    # example a missing French table currently falling back to English.
    resolved = target.resolve()

    def protect(name: str) -> None:
        source = (root / name).resolve()
        if resolved.is_relative_to(source) or (not directory and source.is_relative_to(resolved)):
            msg = f"Output would shadow game data at {name}. Choose a separate destination."
            raise DatExportError(msg)

    for name in ("manifest.json", "Content.ggpk", Index.PATH):
        protect(name)
    for table in plan.tables:
        for name in table_candidates(
            table.requested,
            sequel=plan.specification.sequel,
            language=plan.language,
            prefer_x64=True,
        ):
            protect(name)


def export_json(args: TablesArgs) -> int:
    from PyPoE.table_export.json import JsonOptions, can_stream_directly, write_tables

    target: Path | None = args.target.expanduser() if args.target is not None else None
    destination = Destination(target, kind="file", error=DatExportError)
    with destination.after_validation():
        plan, root = _plan(args)
    options = JsonOptions(
        compact=args.compact,
        ascii=args.ascii or json_needs_ascii(args.target),
        objects=args.objects,
        virtual_fields=args.virtual_fields,
        record_length=args.record_length,
    )
    tables = iter_dat_files(plan, root)
    if target is None:
        if can_stream_directly(plan):
            written = write_tables(sys.stdout.write, tables, options)
            if written < 0:
                msg = "Negated table count"
                raise ValueError(msg)
        else:
            with SpooledTemporaryFile(mode="w+", encoding="utf-8", max_size=2**20) as buffer:
                written = write_tables(buffer.write, tables, options)
                if written < 0:
                    msg = "Negated table count"
                    raise ValueError(msg)
                if buffer.seek(0) != 0:
                    msg = "Could not rewind spooled output"
                    raise OSError(msg)
                copyfileobj(buffer, sys.stdout)
        print()
    else:
        _check_shadow_destination(target, plan, root, directory=False)
        target.parent.mkdir(parents=True, exist_ok=True)
        with (
            atomic_output(target, overwrite=False) as temporary,
            temporary.open("w", encoding="utf-8") as file,
        ):
            count = write_tables(file.write, tables, options)
            if file.write("\n") != 1:
                msg = "Could not finish the output file"
                raise OSError(msg)
        console(f'Wrote {count} table(s) to "{target}"')
    return 0


def export_parquet(args: TablesArgs) -> int:
    try:
        module = importlib.import_module("pyarrow.parquet")
        if module.__name__ != "pyarrow.parquet":
            msg = "Unexpected parquet module"
            raise ImportError(msg)
    except ModuleNotFoundError as exc:
        if exc.name != "pyarrow":
            raise
        msg = (
            "Parquet needs PyArrow. From the PyPoE project folder, choose your install method:\n"
            '  uv tool: uv tool install --force ".[parquet]"\n'
            '  pip (active virtual environment): python -m pip install ".[parquet]"\n'
            "  From source: replace pypoe with uv run --locked --no-dev --extra parquet pypoe"
        )
        raise DatExportError(msg) from exc

    from PyPoE.table_export.parquet import write_table

    if args.target is None:
        msg = "Parquet needs a new directory: --output-dir DIR"
        raise DatExportError(msg)
    target_dir: Path = args.target.expanduser()
    destination = Destination(target_dir, kind="directory", error=DatExportError)
    with destination.after_validation():
        plan, root = _plan(args)
    # Stream to the destination filesystem, but don't publish early tables if a later
    # table is missing, malformed or fails to write.
    _check_shadow_destination(target_dir, plan, root, directory=True)
    parent = target_dir.parent
    parent.mkdir(parents=True, exist_ok=True)
    targets: list[Path] = []
    with TemporaryDirectory(prefix=".pypoe-", dir=parent) as temp:
        staged = Path(temp) / "tables"
        staged.mkdir()
        for table in iter_dat_files(plan, root):
            target = target_dir / Path(table.request.key).with_suffix(".parquet").name
            if (staged / target.name).exists():
                msg = f"Multiple tables would write {target.name}"
                raise DatExportError(msg)
            write_table(staged / target.name, table.reader)
            # Rows point back to their table. Drop them before decoding the next one.
            table.reader.release_rows()
            targets.append(target)

        renamed = staged.rename(target_dir)
        if renamed != target_dir:
            msg = "Could not publish parquet files"
            raise OSError(msg)
    console(f'Wrote {len(targets)} Parquet file(s) to "{target_dir}"')
    return 0
