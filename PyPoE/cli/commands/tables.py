"""Adapt table commands to a shared export plan and a format writer."""

from __future__ import annotations

import sys
from argparse import Namespace
from pathlib import Path
from shutil import copyfileobj
from tempfile import SpooledTemporaryFile

from PyPoE.game import schemas
from PyPoE.game.formats.identity import Language
from PyPoE.game.schemas.fields import Specification
from PyPoE.game.source.builds import DEFAULT_BUILD
from PyPoE.game.source.discovery import resolve_data_root
from PyPoE.support.atomic import atomic_output
from PyPoE.support.diagnostics import console
from PyPoE.support.names import matching_names
from PyPoE.support.settings import config
from PyPoE.table_export.plan import DatExportError, ExportPlan, iter_dat_files


def _search_schema(args: Namespace) -> Specification:
    if args.game == 2:
        return schemas.load_for_poe2_patch(args.patch or DEFAULT_BUILD)
    return schemas.load()


def list_tables(args: Namespace) -> int:
    if args.patch and args.game != 2:
        raise DatExportError("Table names vary by patch only for PoE 2.")
    specification = _search_schema(args)
    print("\n".join(matching_names(specification, args.query, "table")))
    return 0


def _plan(args: Namespace) -> tuple[ExportPlan, Path]:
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
        )
    except FileNotFoundError:
        # Give a spelling correction before asking for a potentially large download.
        if names:
            ExportPlan.select(_search_schema(args), names, Language(language))
        raise
    if args.game == 2:
        from PyPoE.game.source.manifest import poe2_build

        patch = poe2_build(root, args.patch)
        spec = schemas.load_for_poe2_patch(patch)
        layout = patch.value if patch else "base layout, use --patch BUILD to specify a version"
        console(f"DAT schema: PoE 2 {layout} ({language})")
    else:
        spec = schemas.load()
        console(f"DAT schema: PoE 1 ({language})")
    return ExportPlan.select(spec, names, Language(language)), root


def export_json(args: Namespace) -> int:
    from PyPoE.table_export.json import JsonOptions, write_tables

    plan, root = _plan(args)
    options = JsonOptions(
        compact=args.compact,
        ascii=args.ascii,
        objects=args.objects,
        virtual_fields=args.virtual_fields,
        record_length=args.record_length,
    )
    tables = iter_dat_files(plan, root)
    if args.target is None:
        # A missing later table must not leave a partial document on stdout.
        if len(plan.tables) == 1:
            write_tables(sys.stdout.write, tables, options)
        else:
            with SpooledTemporaryFile(mode="w+", encoding="utf-8", max_size=2**20) as buffer:
                write_tables(buffer.write, tables, options)
                buffer.seek(0)
                copyfileobj(buffer, sys.stdout)
        print()
    else:
        target: Path = args.target.expanduser()
        target.parent.mkdir(parents=True, exist_ok=True)
        with atomic_output(target) as temporary, temporary.open("w", encoding="utf-8") as file:
            count = write_tables(file.write, tables, options)
        console(f'Wrote {count} table(s) to "{target}"')
    return 0


def export_parquet(args: Namespace) -> int:
    try:
        import pyarrow.parquet  # noqa: F401 - Check the optional dependency before loading data.
    except ModuleNotFoundError as exc:
        if exc.name != "pyarrow":
            raise
        raise DatExportError(
            'Parquet needs PyArrow. Install PyPoE with the "parquet" extra '
            "(from a checkout: uv sync --locked --extra parquet)."
        ) from exc

    from PyPoE.table_export.parquet import write_table

    plan, root = _plan(args)
    target_dir: Path = args.target.expanduser()
    count = 0
    for table in iter_dat_files(plan, root):
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / Path(table.request.key).with_suffix(".parquet").name
        write_table(target, table.reader)
        count += 1
    print(f'Wrote {count} Parquet file(s) to "{target_dir}"')
    return 0
